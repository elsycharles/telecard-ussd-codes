"""Builds codes.json from sources/*.json.

    python -m ussd_codes.build            # write codes.json
    python -m ussd_codes.build --check    # validate, and fail if codes.json is stale

sources/ holds one file per operator, written by hand: its details and its codes.
codes.json is generated from them, sorted, with every field spelled out, for
apps to read.

updatedAt is the date the codes last changed; checkedAt the date the official
pages were last read and still showed every official code (see verify.py).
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
OUTPUT = ROOT / "codes.json"
SCHEMA = 1

# The catalogue is open data: reuse it with this attribution and under the same
# license (the code that builds it is GPL-3.0, see LICENSE).
LICENSE = "CC-BY-SA-4.0"
ATTRIBUTION = "TeleCard USSD codes, https://github.com/elsycharles/telecard-ussd-codes"

# Operators in display order; any other file comes after them, by name.
ORDER = ("yas", "orange", "airtel")


def read_sources(directory: Path = SOURCES) -> tuple[list[Operator], list[Code]]:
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
        position = {category: index for index, category in enumerate(CATEGORIES)}
        entries = [Code.from_source(entry, operator.id) for entry in document["codes"]]
        # By section, keeping the order each section is written in.
        entries.sort(key=lambda c: position.get(c.category, len(position)))
        codes.extend(entries)
    validate_all(operators, codes)
    return operators, codes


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
) -> int:
    operators, codes = read_sources(sources)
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


def check(sources: Path = SOURCES, output: Path = OUTPUT) -> int:
    try:
        operators, codes = read_sources(sources)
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
