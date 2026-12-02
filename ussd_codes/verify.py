"""Looks for each hand-written code on the official pages that give it.

For every official source a robot can read (not a social network, not a PDF), the
page is downloaded and every code citing it is looked for. Codes the page shows
that neither the catalogue nor excluded.json has are listed, for a person to look at.

A page that suddenly shows less than half of the codes it used to is treated as a
page that was reworked, not as codes that were withdrawn: its codes are left as
they were, and the run says so.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field

from . import build
from .model import Code, Source
from .text import soup

# What a USSD code looks like in a page's text.
_CODE_IN_TEXT = re.compile(r"[#*]\d{2,4}(?:[*#]\d{1,6})*#")

# Below this share of its codes, a page is taken to have been reworked.
CHANGED_PAGE_SHARE = 0.5
CHANGED_PAGE_MIN_CODES = 3


def page_text(html: str) -> str:
    return soup(html).get_text(" ")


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
    found: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))  # id -> urls
    missing: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))  # id -> urls
    unreachable: list[str] = field(default_factory=list)  # "url: error"
    changed_pages: list[str] = field(default_factory=list)  # pages that lost most of their codes
    new: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))  # url -> codes
    checked_pages: int = 0
    checked_codes: int = 0

    def status(self, code_id: str) -> str | None:
        """'found' on at least one page, 'missing' from every page read, None if unknown."""
        if self.found.get(code_id):
            return "found"
        if self.missing.get(code_id):
            return "missing"
        return None

    @property
    def problems(self) -> list[str]:
        return [f"Could not read {u}" for u in self.unreachable] + [
            f"Most codes vanished from {u}: page reworked? Its codes were left as they were."
            for u in self.changed_pages
        ]


def excluded_codes(path=build.ROOT / "excluded.json") -> set[str]:
    """Codes left out on purpose: not new, however often a page shows them."""
    if not path.exists():
        return set()
    document = json.loads(path.read_text(encoding="utf-8"))
    return {compact(entry["code"]) for entry in document["codes"]}


def verify(codes: list[Code], fetcher, excluded: set[str] = frozenset(), known: set[str] = frozenset()) -> Report:
    """Reads every official page the codes cite, once."""
    report = Report()
    by_url: dict[str, list[tuple[Code, Source]]] = defaultdict(list)
    for code in codes:
        for source in code.sources:
            if source.type == "official" and source.is_checkable:
                by_url[source.url].append((code, source))
    everything = {compact(c.code) for c in codes} | set(excluded) | {compact(k) for k in known}

    for url, cited in sorted(by_url.items()):
        try:
            text = compact(page_text(fetcher.get(url).text))
        except Exception as error:  # noqa: BLE001 - every failure is reported
            report.unreachable.append(f"{url}: {error}")
            continue
        report.checked_pages += 1
        absent = [code for code, source in cited if needle(code, source) not in text]
        if len(cited) >= CHANGED_PAGE_MIN_CODES and len(absent) > len(cited) * CHANGED_PAGE_SHARE:
            report.changed_pages.append(url)
            continue
        for code, source in cited:
            report.checked_codes += 1
            (report.missing if code in absent else report.found)[code.id].add(url)
        for shown in _CODE_IN_TEXT.findall(text):
            if shown not in everything:
                report.new[url].add(shown)
    return report


def summary(report: Report) -> str:
    lines = [f"{report.checked_codes} official citations checked on {report.checked_pages} pages."]
    gone = sorted(i for i in report.missing if not report.found.get(i))
    if gone:
        lines += ["", "Codes no longer on any of their official pages:"] + [
            f"- {i}: {', '.join(sorted(report.missing[i]))}" for i in gone
        ]
    if report.problems:
        lines += ["", "Problems:"] + [f"- {p}" for p in report.problems]
    if report.new:
        lines += ["", "Codes on official pages that are not in the catalogue (to look at):"]
        for url, shown in sorted(report.new.items()):
            lines.append(f"- {url}: {', '.join(sorted(shown))}")
    return "\n".join(lines)
