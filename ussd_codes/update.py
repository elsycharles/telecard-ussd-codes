"""Reads the operators' sites and updates the catalogue on its own.

    python -m ussd_codes.update

1. The robots read the plans of Yas and Orange, and Orange's list of useful codes,
   into scraped/*.json. Plans that appear are added, plans whose price or contents
   change are updated, and plans that are withdrawn disappear. A robot that fails,
   or finds less than half of what it found the day before, keeps the day before:
   the catalogue never loses its plans to a page that did not load.
2. Every hand-written code is looked for on its official pages (verify.py). One
   that has gone from all of them for build.GRACE_DAYS days in a row is left out of
   the catalogue; it is back the day it reappears. state.json remembers since when.
3. codes.json is rebuilt.

Anything still going wrong the day after it started makes the command fail after
doing all it could, so the scheduled workflow is marked failed and GitHub sends an
email. Every run lists every problem in its summary, even on the first day. Codes found on an
official page that nobody has described yet are written to new-codes.md, which the
workflow turns into an issue.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import traceback
from pathlib import Path

from . import build, orange, yas
from .http import Fetcher
from .model import Code, Operator, ScrapeError, validate
from .verify import excluded_codes, summary, verify

# (file in scraped/, what it is, operator, robot)
SCRAPERS = (
    ("yas-plans", yas.NAME, yas.OPERATOR, yas.collect),
    ("orange-plans", orange.NAME, orange.OPERATOR, orange.collect),
    ("orange-codes", orange.CODES_NAME, orange.OPERATOR, orange.collect_codes),
)

NEW_CODES = build.ROOT / "new-codes.md"


def load(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def write_json(path: Path, document: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def keep_dates(previous: dict | None, entries: list[dict]) -> list[dict]:
    """An entry the robot reads exactly as before keeps the date it was first read.

    Otherwise every day would change every plan's date, and the catalogue would look
    new every morning to every phone that checks it.
    """
    before = {e["code"]: e for e in (previous or {}).get("codes", [])}

    def without_dates(entry: dict) -> dict:
        return {**entry, "sources": [{k: v for k, v in s.items() if k != "seen"} for s in entry["sources"]]}

    kept = []
    for entry in entries:
        old = before.get(entry["code"])
        if old is not None and without_dates(old) == without_dates(entry):
            entry = old
        kept.append(entry)
    return kept


def run_scrapers(
    fetcher, today: str, operators: dict[str, Operator], directory: Path = build.SCRAPED
) -> list[tuple[str, str]]:
    """Writes scraped/*.json; returns what failed, as (robot, what happened)."""
    failures = []
    for file_id, label, operator_id, collect in SCRAPERS:
        path = directory / f"{file_id}.json"
        previous = load(path)
        try:
            entries = collect(fetcher, today)
            had = len((previous or {}).get("codes", []))
            if had and len(entries) < had / 2:
                raise ScrapeError(f"found {len(entries)}, had {had}: page changed?")
            entries = keep_dates(previous, entries)
            # The robot's own output is held to the same rules as a hand-written code.
            for entry in entries:
                validate(Code.from_source(entry, operator_id), operators[operator_id])
            write_json(path, {"operator": operator_id, "name": label, "codes": entries})
            print(f"{label}: {len(entries)} codes")
        except Exception as error:  # noqa: BLE001 - every robot gets its chance
            traceback.print_exc()
            failures.append((label, f"{label}: {error} (yesterday's list kept)"))
    return failures


def check_official_pages(fetcher, today: str, state_path: Path = build.STATE):
    """Looks for every hand-written code on its pages; returns the report and what failed."""
    operators, curated = build.read_curated()
    scraped = build.read_scraped(build.SCRAPED, operators)
    report = verify(curated, fetcher, excluded_codes(), known={c.code for c in scraped})

    state = build.load_state(state_path)
    missing = state.setdefault("missing", {})
    for code in curated:
        status = report.status(code.id)
        if status == "found":
            missing.pop(code.id, None)
        elif status == "missing":
            missing.setdefault(code.id, today)
    state["missing"] = dict(sorted(missing.items()))
    return report, state


def remember_problems(state: dict, problems: list[tuple[str, str]], today: str) -> list[str]:
    """Remembers since when each problem has been there; returns the ones from before today.

    A problem that lasts into a second day fails the run, so GitHub sends an email. A
    slow site on a bad morning does not, and a problem that went away is forgotten.
    """
    failing = state.get("failing", {})
    state["failing"] = {key: failing.get(key, today) for key, _ in problems}
    return [message for key, message in problems if state["failing"][key] < today]


def changes(before: dict | None, after: dict) -> str:
    """'+3 −1 ~2': codes added, removed and changed between two catalogues."""
    old = {c["id"]: c for c in (before or {}).get("codes", [])}
    new = {c["id"]: c for c in after.get("codes", [])}
    added = len(new.keys() - old.keys())
    removed = len(old.keys() - new.keys())
    changed = sum(1 for i in new.keys() & old.keys() if new[i] != old[i])
    return f"+{added} −{removed} ~{changed}"


def main(argv: list[str] | None = None) -> int:
    today = dt.date.today().isoformat()
    fetcher = Fetcher()
    operators = {o.id: o for o in build.read_curated()[0]}
    before = build.load()

    problems = run_scrapers(fetcher, today, operators)
    report, state = check_official_pages(fetcher, today)
    problems += [(entry.split(": ", 1)[0], f"Could not read {entry}") for entry in report.unreachable]
    problems += [
        (url, f"Most codes vanished from {url}: page reworked? Its codes were left as they were.")
        for url in report.changed_pages
    ]
    lasting = remember_problems(state, problems, today)
    # The day is only "checked" when every site was read; a missing code is counted from it.
    state["checkedAt"] = today
    write_json(build.STATE, state)

    build.build(checked_at=today if not problems else before.get("checkedAt"))
    after = build.load()
    difference = changes(before, after)

    text = summary(report)
    gone = sorted(build.gone_codes(state))
    if gone:
        text += "\n\nLeft out, gone from their official pages for days: " + ", ".join(gone)
    if problems:
        text += "\n\nProblems (an email if they are still there tomorrow):\n" + "\n".join(
            f"- {message} (since {state['failing'][key]})" for key, message in problems
        )
    text = f"Catalogue: {difference}\n\n" + text
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as handle:
            handle.write("## USSD codes\n\n" + text + "\n")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as handle:
            handle.write(f"changes={difference}\n")

    if report.new:
        lines = [
            "Codes vus sur une page officielle, qui ne sont ni dans le catalogue ni dans "
            "`excluded.json`. Pour chacun : l'ajouter dans `sources/<opérateur>.json` "
            "(nom en trois langues, catégorie, type), ou l'écarter dans `excluded.json`.",
            "",
        ]
        for url, shown in sorted(report.new.items()):
            lines.append(f"- {url} : {', '.join(f'`{c}`' for c in sorted(shown))}")
        NEW_CODES.write_text("\n".join(lines) + "\n", encoding="utf-8")
    elif NEW_CODES.exists():
        NEW_CODES.unlink()

    return 1 if lasting else 0


if __name__ == "__main__":
    sys.exit(main())
