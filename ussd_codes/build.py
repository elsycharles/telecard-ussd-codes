"""Builds codes.json from sources/*.json.

    python -m ussd_codes.build            # write codes.json
    python -m ussd_codes.build --check    # validate, and fail if codes.json is stale

sources/ holds one file per operator, written by hand: its details and its codes.
scraped/ holds what the robots read on the operators' sites every day: plans and
lists of codes (see update.py). codes.json is generated from both, sorted, with
every field spelled out, for apps to read.

A code in both keeps what is written by hand, and takes the robot's plan details
and sources. A hand-written code its official pages have stopped showing for
GRACE_DAYS days in a row (state.json) is left out, until it shows up again.

updatedAt is the date the codes last changed; checkedAt the date the operators'
sites were last read in full.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from .model import CATEGORIES, Code, Operator, ValidationError, validate_all

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "sources"
SCRAPED = ROOT / "scraped"
STATE = ROOT / "state.json"
OUTPUT = ROOT / "codes.json"

# How long a hand-written code may be missing from its official pages before it is
# left out: long enough for a page being reworked, short enough for a code withdrawn.
GRACE_DAYS = 3
SCHEMA = 1

# The catalogue is open data: reuse it with this attribution and under the same
# license (the code that builds it is GPL-3.0, see LICENSE).
LICENSE = "CC-BY-SA-4.0"
ATTRIBUTION = "TeleCard USSD codes, https://github.com/elsycharles/telecard-ussd-codes"

# Operators in display order; any other file comes after them, by name.
ORDER = ("yas", "orange", "airtel")


def read_sources(
    directory: Path = SOURCES,
    scraped: Path = SCRAPED,
    state: Path = STATE,
) -> tuple[list[Operator], list[Code]]:
    operators, curated = read_curated(directory)
    codes = merge(curated, read_scraped(scraped, operators))
    gone = gone_codes(load_state(state))
    codes = [c for c in codes if c.id not in gone]
    validate_all(operators, codes)
    return operators, codes


def read_curated(directory: Path = SOURCES) -> tuple[list[Operator], list[Code]]:
    files = sorted(
        directory.glob("*.json"),
        key=lambda p: (ORDER.index(p.stem) if p.stem in ORDER else len(ORDER), p.stem),
    )
    operators: list[Operator] = []
    codes: list[Code] = []
    for path in files:
        document = json.loads(path.read_text(encoding="utf-8"))
        operator = Operator.from_json(document["operator"])
        if operator.id != path.stem:
            raise ValidationError(f"{path.name}: describes operator {operator.id}")
        operators.append(operator)
        codes.extend(Code.from_source(entry, operator.id) for entry in document["codes"])
    return operators, codes


def read_scraped(directory: Path, operators: list[Operator]) -> list[Code]:
    known = {o.id for o in operators}
    codes: list[Code] = []
    for path in sorted(directory.glob("*.json")) if directory.exists() else []:
        document = json.loads(path.read_text(encoding="utf-8"))
        if document["operator"] not in known:
            raise ValidationError(f"{path.name}: unknown operator {document['operator']}")
        codes.extend(Code.from_source(entry, document["operator"]) for entry in document["codes"])
    return codes


def merge(curated: list[Code], scraped: list[Code]) -> list[Code]:
    """Hand-written codes first; a robot's code adds to one with the same code, or comes after."""
    by_code = {(c.operator, c.code): c for c in curated}
    ids = {c.id for c in curated}
    added: list[Code] = []
    for code in scraped:
        twin = by_code.get((code.operator, code.code))
        if twin is not None:
            if code.offer is not None:
                twin.offer = code.offer
            urls = {s.url for s in twin.sources}
            twin.sources = twin.sources + [s for s in code.sources if s.url not in urls]
            continue
        if (code.operator, code.code) in {(a.operator, a.code) for a in added}:
            continue
        while code.id in ids:
            code.id += "-2"
        ids.add(code.id)
        added.append(code)
    # Plans by price within their section, the cheapest first, as the operators list them.
    added.sort(key=lambda c: (c.offer is None, (c.offer.price or 0) if c.offer else 0, c.title["fr"]))
    position = {category: index for index, category in enumerate(CATEGORIES)}
    order = {name: index for index, name in enumerate(ORDER)}
    merged = curated + added
    # By operator, then by section, keeping the order within a section.
    merged.sort(key=lambda c: (order.get(c.operator, len(order)), position.get(c.category, len(position))))
    return merged


def load_state(path: Path = STATE) -> dict:
    if not path.exists():
        return {"checkedAt": None, "missing": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def gone_codes(state: dict) -> set[str]:
    """Codes missing from their official pages for GRACE_DAYS days or more, as of the last check."""
    checked = state.get("checkedAt")
    if not checked:
        return set()
    today = dt.date.fromisoformat(checked)
    return {
        code_id
        for code_id, since in state.get("missing", {}).items()
        if (today - dt.date.fromisoformat(since)).days >= GRACE_DAYS
    }


def body(operators: list[Operator], codes: list[Code]) -> dict:
    """Everything but the dates: what decides whether the catalogue changed."""
    return {
        "categories": [{"id": key, "title": title} for key, title in CATEGORIES.items()],
        "operators": [o.to_json() for o in operators],
        "codes": [c.to_json() for c in codes],
    }


def render(content: dict, updated_at: str | None, checked_at: str | None) -> str:
    document = {
        "schema": SCHEMA,
        "updatedAt": updated_at,
        "checkedAt": checked_at,
        "country": "MG",
        "note": (
            "USSD codes of the Madagascar operators. status is 'official' when an "
            "operator's own page or account gives the code, 'unverified' when only "
            "other sites do. confirm is true for every code that does something "
            "(buys, sends, withdraws, pays): ask before dialling it. Generated "
            "from sources/*.json; do not edit by hand."
        ),
        "license": LICENSE,
        "attribution": ATTRIBUTION,
        **content,
    }
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def load(path: Path = OUTPUT) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def published_body(document: dict) -> dict:
    return {key: document.get(key) for key in ("categories", "operators", "codes")}


def build(
    sources: Path = SOURCES,
    output: Path = OUTPUT,
    checked_at: str | None = None,
    today: str | None = None,
    scraped: Path = SCRAPED,
    state: Path = STATE,
) -> int:
    operators, codes = read_sources(sources, scraped, state)
    content = body(operators, codes)
    previous = load(output)
    unchanged = previous.get("schema") == SCHEMA and published_body(previous) == content
    today = today or dt.date.today().isoformat()
    updated_at = previous.get("updatedAt") if unchanged and previous.get("updatedAt") else today
    checked_at = checked_at or previous.get("checkedAt")
    output.write_text(render(content, updated_at, checked_at), encoding="utf-8")
    counts = {status: sum(1 for c in codes if c.status == status)
              for status in ("official", "tested", "unverified")}
    print(
        f"{len(codes)} codes ({counts['official']} official, {counts['tested']} tested, "
        f"{counts['unverified']} unverified), {'unchanged' if unchanged else 'updated'}"
    )
    return 0


def check(
    sources: Path = SOURCES,
    output: Path = OUTPUT,
    scraped: Path = SCRAPED,
    state: Path = STATE,
) -> int:
    try:
        operators, codes = read_sources(sources, scraped, state)
    except ValidationError as error:
        print(f"Invalid source: {error}", file=sys.stderr)
        return 1
    document = load(output)
    if document.get("schema") != SCHEMA:
        print(f"{output.name}: unexpected schema {document.get('schema')}", file=sys.stderr)
        return 1
    if published_body(document) != body(operators, codes):
        print(
            f"{output.name} is not up to date with sources/: run python -m ussd_codes.build",
            file=sys.stderr,
        )
        return 1
    # What is published must read back exactly as built.
    republished = [Code.from_json(c) for c in document["codes"]]
    validate_all([Operator.from_json(o | {"officialSites": op.official_sites})
                  for o, op in zip(document["operators"], operators)], republished)
    print(f"{output.name} OK ({len(codes)} codes)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="validate only")
    args = parser.parse_args(argv)
    try:
        return check() if args.check else build()
    except ValidationError as error:
        print(f"Invalid source: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
