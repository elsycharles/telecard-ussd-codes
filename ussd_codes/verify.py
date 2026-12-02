"""Reads the operators' official pages again and checks they still give each code.

    python -m ussd_codes.verify

For every official source a robot can read (not a social network, not a PDF),
the page is downloaded and every code citing it must still be on it. Codes the
page shows that neither the catalogue nor excluded.json has are listed, for a
person to look at.

When every page still shows its codes, codes.json gets today's checkedAt.
Otherwise nothing is changed and the command fails, so the scheduled workflow
is reported as failed and GitHub sends an email: a code is never removed or
changed by a robot.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field

from bs4 import BeautifulSoup

from . import build
from .http import Fetcher
from .model import Code, Source

# What a USSD code looks like in a page's text.
_CODE_IN_TEXT = re.compile(r"[#*]\d{2,4}(?:[*#]\d{1,6})*#")


def page_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    return soup.get_text(" ")


def compact(text: str) -> str:
    """No spaces, no escaping: '#144# 1 #' and '\\*148\\*00#' read as written."""
    text = text.replace("\\", "").replace(" ", " ")
    text = text.replace("＊", "*").replace("＃", "#")
    return re.sub(r"\s+", "", text)


def needle(code: Code, source: Source) -> str:
    """What must be on the page: the code, or the part of it before its first field."""
    if source.match:
        return compact(source.match)
    return compact(code.code.split("{", 1)[0])


@dataclass
class Report:
    missing: list[str] = field(default_factory=list)  # "id: code not on url"
    unreachable: list[str] = field(default_factory=list)  # "url: error"
    new: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))  # url -> codes
    checked_pages: int = 0
    checked_codes: int = 0

    @property
    def ok(self) -> bool:
        return not self.missing and not self.unreachable


def excluded_codes(path=build.ROOT / "excluded.json") -> set[str]:
    """Codes left out on purpose: not new, however often a page shows them."""
    if not path.exists():
        return set()
    document = json.loads(path.read_text(encoding="utf-8"))
    return {compact(entry["code"]) for entry in document["codes"]}


def verify(codes: list[Code], fetcher: Fetcher, excluded: set[str] = frozenset()) -> Report:
    report = Report()
    by_url: dict[str, list[tuple[Code, Source]]] = defaultdict(list)
    for code in codes:
        for source in code.sources:
            if source.type == "official" and source.is_checkable:
                by_url[source.url].append((code, source))
    known = {compact(c.code) for c in codes} | set(excluded)

    for url, cited in sorted(by_url.items()):
        try:
            text = compact(page_text(fetcher.get(url).text))
        except Exception as error:  # noqa: BLE001 - every failure is reported
            report.unreachable.append(f"{url}: {error}")
            continue
        report.checked_pages += 1
        for code, source in cited:
            report.checked_codes += 1
            if needle(code, source) not in text:
                report.missing.append(f"{code.id}: {code.code} is no longer on {url}")
        for found in _CODE_IN_TEXT.findall(text):
            if found not in known:
                report.new[url].add(found)
    return report


def summary(report: Report) -> str:
    lines = [
        f"{report.checked_codes} official citations checked on {report.checked_pages} pages.",
    ]
    if report.missing:
        lines += ["", "Codes no longer on their official page:"] + [f"- {m}" for m in report.missing]
    if report.unreachable:
        lines += ["", "Pages that could not be read:"] + [f"- {u}" for u in report.unreachable]
    if report.new:
        lines += ["", "Codes on official pages that are not in the catalogue (to look at):"]
        for url, found in sorted(report.new.items()):
            lines.append(f"- {url}: {', '.join(sorted(found))}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    _, codes = build.read_sources()
    report = verify(codes, Fetcher(), excluded_codes())
    text = summary(report)
    print(text)
    step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if step_summary:
        with open(step_summary, "a", encoding="utf-8") as handle:
            handle.write("## Official pages\n\n" + text + "\n")
    if not report.ok:
        return 1
    return build.build(checked_at=dt.date.today().isoformat())


if __name__ == "__main__":
    sys.exit(main())
