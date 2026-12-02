"""Yas plans, read every day from the operator's two sites.

yas.mg lists its plans on the "forfaits mobiles" pages. services.yas.mg, the older
Telma site, lists them by family. Both are read: a plan on either is a plan. Where
both describe one, the main plans page of yas.mg is read first and its description
wins; the other pages only fill in what it lacks, and every page is cited.

Every plan is bought with a code like #322*64#, so every plan is an action, and is
confirmed before it is dialled.
"""

from __future__ import annotations

import re
from urllib.parse import urljoin

from .model import ScrapeError
from .text import amount, clean, plan_item, slug, soup, title_case, validity

NAME = "Yas plans"
OPERATOR = "yas"

YAS_PAGES = (
    "https://www.yas.mg/particulier/forfaits-mobiles/",
    "https://www.yas.mg/particulier/forfaits-mobiles/internet/",
    "https://www.yas.mg/particulier/forfaits-mobiles/forfait-mixte/",
    "https://www.yas.mg/particulier/forfaits-mobiles/roaming/",
)
SERVICES_INDEX = "https://services.yas.mg/mobile/offres"

# Plan families whose name goes before a plan's own: "M'Ora" + "International".
BRANDS = ("Ye'low", "M'Ora", "First")

# The family pages of services.yas.mg, and the name their plans are sold under.
FAMILIES = {"ye-low": "Ye'low", "m-ora": "M'Ora", "first": "First", "roaming": "", "telma-net": ""}

_CODE = re.compile(r"#322\*\d+#")
# The balance code, which yas.mg also prints under some "Net" plans by mistake.
_NOT_A_PLAN = {"#357#"}

# Below this, a site was not read properly: keep yesterday's plans rather than lose them.
MIN_PLANS = 15


def collect(fetcher, today: str) -> list[dict]:
    plans: dict[str, dict] = {}
    for url in YAS_PAGES:
        for plan in parse_yas_page(fetcher.get(url).text, url, today):
            _merge(plans, plan)
    for url in family_pages(fetcher):
        for plan in parse_services_page(fetcher.get(url).text, url, today):
            _merge(plans, plan)
    if len(plans) < MIN_PLANS:
        raise ScrapeError(f"only {len(plans)} Yas plans found")
    return sorted(plans.values(), key=lambda p: p["id"])


def family_pages(fetcher) -> list[str]:
    """The family pages services.yas.mg links to, or the known ones if it links to none."""
    try:
        page = soup(fetcher.get(SERVICES_INDEX).text)
        found = []
        for link in page.find_all("a", href=True):
            url = urljoin(SERVICES_INDEX + "/", link["href"].strip()).split("?")[0].rstrip("/")
            match = re.fullmatch(r"https://services\.yas\.mg/mobile/offres/([a-z0-9-]+)", url)
            if match and url not in found:
                found.append(url)
        if found:
            return found
    except Exception:  # noqa: BLE001 - the known families are enough to go on
        pass
    return [f"{SERVICES_INDEX}/{family}" for family in FAMILIES]


def parse_yas_page(html: str, url: str, today: str) -> list[dict]:
    """The plan cards of yas.mg: name, price, contents, validity, "Tape #322*…# pour activer"."""
    plans = []
    for card in soup(html).select("div.card"):
        items = [clean(li.get_text(" ")) for li in card.select(".card-footer li")]
        code = next((m.group(0) for i in items if (m := _CODE.search(i)) and "Tape" in i), None)
        name_tag = card.select_one(".card-btn")
        if not code or code in _NOT_A_PLAN or name_tag is None:
            continue
        price_tag = card.select_one(".card-subtitle")
        notes, includes, valid = [], [], None
        for item in items:
            lowered = item.lower()
            if lowered.startswith("tape "):
                continue
            if lowered.startswith("valide"):
                valid = validity(item)
            elif "renouvellement automatique" in lowered:
                notes.append("Renouvellement automatique.")
            elif lowered.startswith("destination"):
                notes.append(clean(item.split(":", 1)[-1]).rstrip(".") + ".")
            elif lowered.startswith("limité"):
                notes.append(item.rstrip(".") + ".")
            elif item:
                # Cleaned first: "5 min d'appels locaux et/ou vers Madagascar" is one thing,
                # "20 Mo et/ou 20 SMS" two.
                includes += [part for part in re.split(r"\s+et/ou\s+", plan_item(item)) if part]
        name = clean(name_tag.get_text())
        family_tag = card.select_one(".card-title")
        family = clean(family_tag.get_text()) if family_tag else ""
        if family in BRANDS and not name.lower().startswith(family.lower()):
            name = f"{family} {name}"
        price = amount(price_tag.get_text(" ")) if price_tag else None
        plans.append(_plan(name, code, price, includes, valid, notes, url, today))
    return plans


def parse_services_page(html: str, url: str, today: str) -> list[dict]:
    """The plan cards of services.yas.mg: a short name, then contents, validity, price, code."""
    family = FAMILIES.get(url.rstrip("/").rsplit("/", 1)[-1], "")
    plans = []
    for part in soup(html).select("div.talnet-part"):
        suffix_tag = part.select_one(".talnet-part_a1 h4")
        items = [clean(li.get_text(" ")) for li in part.select(".talnet-part_a2 li")]
        code = next((i for i in items if _CODE.fullmatch(i)), None)
        if suffix_tag is None or not code:
            continue
        price = next((amount(i) for i in items if "Ar" in i), None)
        valid = next((validity(i) for i in items if re.fullmatch(r"\d+\s*(h|H|j|jours?)", i)), None)
        includes = []
        for item in items:
            if item == code or "Ar" in item or re.fullmatch(r"\d+\s*(h|H|j|jours?)", item):
                continue
            includes += [plan_item(part_) for part_ in item.split(" - ") if part_.strip()]
        name = _services_name(family, clean(suffix_tag.get_text()))
        plans.append(_plan(name, code, price, includes, valid, [], url, today))
    return plans


def _services_name(family: str, suffix: str) -> str:
    """'PREMIUM' in the First family -> 'First Premium'; 'NET Month . 200 000' -> 'Net Month 200000'."""
    suffix = re.sub(r"\s*\.\s*", " ", suffix)
    suffix = re.sub(r"(?<=\d) (?=\d{3}\b)", "", suffix)
    suffix = " ".join(title_case(word) for word in suffix.split())
    if suffix.lower().startswith(("roaming", "net ")) or not family:
        return suffix
    return f"{family} {suffix}"


def _category(name: str, includes: list[str]) -> str:
    lowered = name.lower()
    if "roaming" in lowered or "international" in lowered:
        return "international"
    if lowered.startswith(("m'ora", "first")):
        return "mixed"
    if includes and not any(re.search(r"\b(Go|Mo)\b", item) for item in includes):
        return "calls"
    return "internet"


def _plan(name, code, price, includes, valid, notes, url, today) -> dict:
    entry = {
        "id": f"{OPERATOR}-{slug(name)}",
        "category": _category(name, includes),
        "title": {"fr": name, "mg": name, "en": name},
        "code": code,
        "kind": "action",
        "offer": {"price": price, "includes": [i for i in includes if i], "validity": valid},
        "sources": [{"url": url, "type": "official", "seen": today}],
    }
    if notes:
        entry["note"] = " ".join(dict.fromkeys(notes))
    return entry


def _merge(plans: dict[str, dict], plan: dict) -> None:
    """The first description of a plan wins; later pages only fill what it lacks."""
    current = plans.get(plan["code"])
    if current is None:
        plans[plan["code"]] = plan
        return
    urls = {s["url"] for s in current["sources"]}
    current["sources"] += [s for s in plan["sources"] if s["url"] not in urls]
    for key, value in plan["offer"].items():
        if not current["offer"].get(key) and value:
            current["offer"][key] = value
    if plan.get("note") and not current.get("note"):
        current["note"] = plan["note"]
