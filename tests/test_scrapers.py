"""The robots, on real excerpts of the operators' pages (tests/fixtures)."""

from pathlib import Path

from ussd_codes import orange, yas

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = "2026-12-02"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def by_code(entries: list[dict]) -> dict[str, dict]:
    return {e["code"]: e for e in entries}


def test_yas_plans_from_yas_mg():
    plans = by_code(yas.parse_yas_page(fixture("yas_forfaits.html"), "https://www.yas.mg/x/", TODAY))
    net = plans["#322*70#"]
    assert net["title"]["fr"] == "Net Week 3000"
    assert net["offer"] == {"price": 3000, "includes": ["700 Mo"], "validity": "7d"}
    assert net["category"] == "internet"
    assert net["kind"] == "action"
    # A bare name in a brand family takes the family's name.
    assert plans["#322*52#"]["title"]["fr"] == "M'Ora International"
    assert plans["#322*52#"]["category"] == "international"
    first = plans["#322*91#"]
    assert first["offer"]["includes"] == ["10 000 Ar de crédit", "350 Mo", "100 SMS vers Yas"]
    assert first["note"] == "Renouvellement automatique."
    # The balance code the page prints under some plans by mistake is not a plan.
    assert "#357#" not in plans


def test_yas_plans_from_services_yas_mg():
    url = "https://services.yas.mg/mobile/offres/ye-low"
    plans = by_code(yas.parse_services_page(fixture("yas_services_ye_low.html"), url, TODAY))
    assert plans["#322*67#"]["title"]["fr"] == "Ye'low 100"
    assert plans["#322*67#"]["offer"] == {"price": 100, "includes": ["20 Mo", "20 SMS"], "validity": "24h"}
    assert plans["#322*62#"]["title"]["fr"] == "Ye'low SMS"
    assert plans["#322*62#"]["category"] == "calls"
    assert plans["#322*64#"]["offer"]["includes"] == ["1 Go"]


def test_the_first_description_of_a_plan_wins_and_both_pages_are_cited():
    plans = {}
    first = yas._plan("Ye'low One", "#322*64#", 1000, ["1 Go"], "24h", [], "https://a", TODAY)
    second = yas._plan("Ye'low ONE", "#322*64#", None, [], None, ["Renouvellement automatique."], "https://b", TODAY)
    yas._merge(plans, first)
    yas._merge(plans, second)
    plan = plans["#322*64#"]
    assert plan["title"]["fr"] == "Ye'low One"
    assert plan["offer"]["price"] == 1000
    assert [s["url"] for s in plan["sources"]] == ["https://a", "https://b"]
    assert plan["note"] == "Renouvellement automatique."


def test_orange_plans():
    plans = by_code(orange.parse_plan_page(fixture("orange_plans.html"), "https://www.orange.mg/fr/x.html", TODAY))
    akama = plans["109*2*1000"]
    assert akama["title"]["fr"] == "Akama+ 1 Go"
    assert akama["offer"] == {"price": 1000, "includes": ["1 Go"], "validity": "24h"}
    be = plans["224*7*1"]
    assert be["offer"]["price"] == 2000
    assert be["offer"]["includes"] == ["2 000 Ar de crédit", "100 Mo", "50 SMS vers Orange"]
    assert be["category"] == "mixed"
    night = plans["222*7"]
    assert night["offer"]["includes"] == ["500 Mo", "500 Mo la nuit"]
    assert night["offer"]["price"] is None
    assert "22 h à 6 h" in night["note"]
    hello = plans["224*8*1"]
    assert hello["category"] == "international"
    assert hello["note"].startswith("Australie, Canada")
    assert plans["109*1*5000"]["offer"]["includes"] == ["1 h 30 tous opérateurs"]


def test_orange_useful_codes():
    entries = by_code(orange.parse_codes_page(fixture("orange_codes_utiles.html"), TODAY))
    assert entries["#144#8#"]["title"]["fr"] == "Retrait d'argent"
    assert entries["#144#8#"]["category"] == "money-withdrawal"
    assert entries["#144#8#"]["kind"] == "action"
    assert entries["#321#"]["kind"] == "check"
    assert entries["#123#"]["kind"] == "menu"
    # The page writes the number to call back in words.
    assert "225*{numero}" in entries
    assert len(entries) == 17
