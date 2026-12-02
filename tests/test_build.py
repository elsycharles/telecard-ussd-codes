import json
from pathlib import Path

import pytest

from ussd_codes import build
from ussd_codes.model import SPENDING_CATEGORIES, ValidationError

OPERATOR = {
    "id": "yas",
    "name": "Yas",
    "money": "MVola",
    "formerNames": ["Telma"],
    "mccMnc": ["64604"],
    "prefixes": ["034", "038"],
    "officialSites": ["yas.mg", "mvola.mg"],
}


def source(codes: list[dict]) -> dict:
    return {"operator": OPERATOR, "codes": codes}


def check_code(code_id: str = "yas-solde", value: str = "#359#", category: str = "balance") -> dict:
    return {
        "id": code_id,
        "category": category,
        "title": {"fr": "Solde", "mg": "Fahana", "en": "Balance"},
        "code": value,
        "kind": "check",
        "sources": [{"url": "https://services.yas.mg/mobile/roaming", "type": "official", "seen": "2026-12-02"}],
    }


def write(directory: Path, codes: list[dict]) -> None:
    directory.mkdir(exist_ok=True)
    (directory / "yas.json").write_text(json.dumps(source(codes)), encoding="utf-8")


def test_the_published_catalogue_is_valid_and_up_to_date():
    assert build.check() == 0


def test_every_published_code_that_spends_money_asks_first():
    document = json.loads(build.OUTPUT.read_text(encoding="utf-8"))
    for code in document["codes"]:
        if code["category"] in SPENDING_CATEGORIES or "offer" in code:
            assert code["confirm"] is True, code["id"]


def test_no_published_code_holds_a_secret_or_a_phone_number():
    document = json.loads(build.OUTPUT.read_text(encoding="utf-8"))
    for code in document["codes"]:
        literal = code["code"]
        for field in code["fields"]:
            literal = literal.replace("{" + field["name"] + "}", "")
        assert not any(len(part) >= 9 for part in literal.replace("#", "*").split("*")), code["id"]


def paths(tmp_path):
    """A catalogue of its own: sources, robots' files, state and output in a temporary folder."""
    return {
        "scraped": tmp_path / "scraped",
        "state": tmp_path / "state.json",
    }


def test_sections_come_in_display_order(tmp_path):
    sources = tmp_path / "sources"
    write(sources, [check_code("yas-numero", "#120#", "line"), check_code()])
    output = tmp_path / "codes.json"
    build.build(sources, output, today="2026-12-02", **paths(tmp_path))
    ids = [c["id"] for c in json.loads(output.read_text())["codes"]]
    assert ids == ["yas-solde", "yas-numero"]


def test_updated_at_moves_only_when_a_code_changes(tmp_path):
    sources = tmp_path / "sources"
    output = tmp_path / "codes.json"
    write(sources, [check_code()])
    build.build(sources, output, today="2026-12-01", **paths(tmp_path))
    build.build(sources, output, checked_at="2026-12-02", today="2026-12-02", **paths(tmp_path))
    document = json.loads(output.read_text())
    assert document["updatedAt"] == "2026-12-01"
    assert document["checkedAt"] == "2026-12-02"

    write(sources, [check_code(value="#357#")])
    build.build(sources, output, today="2026-12-03", **paths(tmp_path))
    document = json.loads(output.read_text())
    assert document["updatedAt"] == "2026-12-03"
    assert document["checkedAt"] == "2026-12-02"


def test_a_stale_catalogue_fails_the_check(tmp_path):
    sources = tmp_path / "sources"
    output = tmp_path / "codes.json"
    write(sources, [check_code()])
    build.build(sources, output, today="2026-12-01", **paths(tmp_path))
    assert build.check(sources, output, **paths(tmp_path)) == 0
    write(sources, [check_code(value="#357#")])
    assert build.check(sources, output, **paths(tmp_path)) == 1


def test_an_invalid_source_is_never_published(tmp_path):
    sources = tmp_path / "sources"
    output = tmp_path / "codes.json"
    write(sources, [check_code(value="#359")])
    with pytest.raises(ValidationError):
        build.build(sources, output, today="2026-12-01", **paths(tmp_path))
    assert not output.exists()
