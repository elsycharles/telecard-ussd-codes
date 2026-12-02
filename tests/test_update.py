"""The daily update: robots' files, hand-written codes, and what the catalogue does with both."""

import json

from ussd_codes import build, update
from ussd_codes.model import Code, Operator

YAS = Operator(id="yas", name="Yas", money="MVola", former_names=[], mcc_mnc=["64604"],
               prefixes=["034"], official_sites=["yas.mg", "mvola.mg"])
OFFICIAL = "https://www.yas.mg/particulier/forfaits-mobiles/"


def plan(code="#322*64#", name="Ye'low One", price=1000, seen="2026-12-01", includes=("1 Go",)):
    return {
        "id": "yas-" + name.lower().replace("'", "").replace(" ", "-"),
        "category": "internet",
        "title": {"fr": name, "mg": name, "en": name},
        "code": code,
        "kind": "action",
        "offer": {"price": price, "includes": list(includes), "validity": "24h"},
        "sources": [{"url": OFFICIAL, "type": "official", "seen": seen}],
    }


def curated(code="#359#", code_id="yas-solde", category="balance", kind="check"):
    return Code.from_source({
        "id": code_id, "category": category, "code": code, "kind": kind,
        "title": {"fr": "Solde", "mg": "Fahana", "en": "Balance"},
        "sources": [{"url": "https://services.yas.mg/mobile/roaming", "type": "official", "seen": "2026-12-02"}],
    }, "yas")


def test_a_robot_s_plan_is_added_and_a_hand_written_code_keeps_its_words():
    hand = curated(code="#322*64#", code_id="yas-mon-forfait", category="internet", kind="action")
    robot = Code.from_source(plan(price=1200), "yas")
    other = Code.from_source(plan(code="#322*65#", name="Ye'low 500", price=500), "yas")
    merged = build.merge([hand], [robot, other])
    by_code = {c.code: c for c in merged}
    assert by_code["#322*64#"].id == "yas-mon-forfait"
    assert by_code["#322*64#"].title["fr"] == "Solde"
    assert by_code["#322*64#"].offer.price == 1200, "the robot's plan details win"
    assert len(by_code["#322*64#"].sources) == 2
    assert by_code["#322*65#"].id == "yas-yelow-500"


def test_plans_come_cheapest_first():
    robots = [Code.from_source(plan(code=f"#322*{n}#", name=f"Net {n}", price=p), "yas")
              for n, p in ((1, 5000), (2, 100), (3, 1000))]
    assert [c.offer.price for c in build.merge([], robots)] == [100, 1000, 5000]


def test_a_code_gone_for_three_days_is_left_out_until_it_returns():
    state = {"checkedAt": "2026-12-05", "missing": {"yas-a": "2026-12-02", "yas-b": "2026-12-04"}}
    assert build.gone_codes(state) == {"yas-a"}
    assert build.gone_codes({"checkedAt": None, "missing": {"yas-a": "2026-01-01"}}) == set()


def test_a_plan_read_the_same_as_yesterday_keeps_yesterday_s_date():
    yesterday = {"codes": [plan(seen="2026-11-20")]}
    same = update.keep_dates(yesterday, [plan(seen="2026-12-02")])
    assert same[0]["sources"][0]["seen"] == "2026-11-20"
    changed = update.keep_dates(yesterday, [plan(price=1500, seen="2026-12-02")])
    assert changed[0]["sources"][0]["seen"] == "2026-12-02"


class Robots:
    """Stands in for update.SCRAPERS: one robot whose answer the test decides."""

    def __init__(self, monkeypatch, answer):
        def collect(fetcher, today):
            if isinstance(answer, Exception):
                raise answer
            return answer
        monkeypatch.setattr(update, "SCRAPERS", (("yas-plans", "Yas plans", "yas", collect),))


def test_a_robot_that_fails_keeps_yesterday_s_plans(tmp_path, monkeypatch):
    yesterday = {"operator": "yas", "name": "Yas plans", "codes": [plan()]}
    (tmp_path / "yas-plans.json").write_text(json.dumps(yesterday), encoding="utf-8")
    Robots(monkeypatch, ConnectionError("HTTP 503"))
    failures = update.run_scrapers(None, "2026-12-02", {"yas": YAS}, tmp_path)
    assert failures and "HTTP 503" in failures[0][1]
    assert json.loads((tmp_path / "yas-plans.json").read_text())["codes"] == [plan()]


def test_a_robot_that_suddenly_finds_half_as_much_is_not_believed(tmp_path, monkeypatch):
    many = [plan(code=f"#322*{n}#", name=f"Net {n}") for n in range(10)]
    (tmp_path / "yas-plans.json").write_text(
        json.dumps({"operator": "yas", "name": "Yas plans", "codes": many}), encoding="utf-8")
    Robots(monkeypatch, many[:3])
    failures = update.run_scrapers(None, "2026-12-02", {"yas": YAS}, tmp_path)
    assert failures and "found 3, had 10" in failures[0][1]
    assert len(json.loads((tmp_path / "yas-plans.json").read_text())["codes"]) == 10


def test_a_robot_is_held_to_the_same_rules(tmp_path, monkeypatch):
    bad = plan()
    bad["code"] = "#322*64"  # not a code a phone can dial
    Robots(monkeypatch, [bad])
    failures = update.run_scrapers(None, "2026-12-02", {"yas": YAS}, tmp_path)
    assert failures
    assert not (tmp_path / "yas-plans.json").exists()


def test_a_robot_s_new_list_is_written(tmp_path, monkeypatch):
    Robots(monkeypatch, [plan(), plan(code="#322*65#", name="Ye'low 500", price=500)])
    assert update.run_scrapers(None, "2026-12-02", {"yas": YAS}, tmp_path) == []
    written = json.loads((tmp_path / "yas-plans.json").read_text())
    assert [c["code"] for c in written["codes"]] == ["#322*64#", "#322*65#"]


def test_changes_are_counted():
    before = {"codes": [{"id": "a", "x": 1}, {"id": "b", "x": 1}]}
    after = {"codes": [{"id": "a", "x": 2}, {"id": "c", "x": 1}]}
    assert update.changes(before, after) == "+1 −1 ~1"


def test_a_problem_only_fails_the_run_when_it_lasts_into_a_second_day():
    state = {}
    first = update.remember_problems(state, [("https://www.yas.mg/a", "Could not read a")], "2026-12-02")
    assert first == [], "a slow morning sends no email"
    second = update.remember_problems(state, [("https://www.yas.mg/a", "Could not read a")], "2026-12-03")
    assert second == ["Could not read a"]
    assert state["failing"] == {"https://www.yas.mg/a": "2026-12-02"}
    update.remember_problems(state, [], "2026-12-04")
    assert state["failing"] == {}, "a problem that went away is forgotten"
