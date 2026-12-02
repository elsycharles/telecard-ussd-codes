"""Orange: its plans and its "codes utiles", read every day from orange.mg.

Plans. Orange sells most of them through a short number dialled as a call, printed
under each plan: "composez directement le code 109*2*1000". The plan pages are
found from Orange's own offer pages, so a new plan page is picked up without anybody
listing it here.

Codes utiles. The page that lists Orange's useful codes, label by label. A code that
appears there is added with the page's own label as its name, until somebody gives
it a better one in sources/orange.json.
"""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

from .model import ScrapeError
from .text import amount, clean, duration, grouped, plan_item, slug, soup, validity

NAME = "Orange plans"
CODES_NAME = "Orange useful codes"
OPERATOR = "orange"

SITE = "https://www.orange.mg"
# Where Orange lists its offers; the plan pages are found from these.
INDEX_PAGES = (
    f"{SITE}/fr/offres-mobiles.html",
    f"{SITE}/fr/mobiles-nos-offres-sans-abonnement.html",
    f"{SITE}/fr/mobiles-nos-offres-linternational.html",
)
# Plan pages known on 2026-12-02, read even if the index pages stop linking them.
PLAN_PAGES = tuple(
    f"{SITE}/fr/{page}.html"
    for page in (
        "allo",
        "akama",
        "akama-et-be-connect",
        "be",
        "mix-kopoze-forfait-combinant-appels-internet-et-sms",
        "hello-monde",
        "hello-horizon",
    )
)
CODES_PAGE = f"{SITE}/fr/codes-utiles.html"

_CALL_CODE = re.compile(r"\bcode\s+(\d{3}(?:\*\d+)+)\b", re.I)
_USSD = re.compile(r"[#*][\d*#]*#")
MIN_PLANS = 10
MIN_CODES = 8


# --------------------------------------------------------------------------- plans

def collect(fetcher, today: str) -> list[dict]:
    plans: dict[str, dict] = {}
    for url in plan_pages(fetcher):
        try:
            html = fetcher.get(url).text
        except Exception:  # noqa: BLE001 - a page that is gone has no plan to give
            if url in PLAN_PAGES:
                raise
            continue
        for plan in parse_plan_page(html, url, today):
            plans.setdefault(plan["code"], plan)
    if len(plans) < MIN_PLANS:
        raise ScrapeError(f"only {len(plans)} Orange plans found")
    return sorted(plans.values(), key=lambda p: p["id"])


def plan_pages(fetcher) -> list[str]:
    """The known plan pages, then every other French page the offer index pages link to."""
    pages = list(PLAN_PAGES)
    for index in INDEX_PAGES:
        try:
            page = soup(fetcher.get(index).text)
        except Exception:  # noqa: BLE001 - the known pages are enough to go on
            continue
        for link in page.find_all("a", href=True):
            url = urljoin(index, link["href"].strip()).split("#")[0].split("?")[0]
            parts = urlparse(url)
            if parts.netloc.endswith("orange.mg") and parts.path.startswith("/fr/") \
                    and parts.path.endswith(".html") and url not in pages and url not in INDEX_PAGES:
                pages.append(url)
    return pages


def parse_plan_page(html: str, url: str, today: str) -> list[dict]:
    plans = []
    for wrapper in soup(html).select("div.OmgOffersDetail-detailsWrapper"):
        code_text = next(
            (clean(p.get_text(" ")) for p in wrapper.find_all("p") if _CALL_CODE.search(p.get_text(" "))),
            None,
        )
        name_tag = wrapper.find("h3")
        if code_text is None or name_tag is None:
            continue
        code = _CALL_CODE.search(code_text).group(1)
        name = clean(name_tag.get_text())

        includes, valid, notes, credit = [], None, [], None
        for item in wrapper.select(".OmgOffersDetail-iconLabel"):
            label_tag = item.select_one(".OmgOffersDetail-icon p")
            value_tag = next((p for p in item.find_all("p", recursive=False)), None)
            if label_tag is None or value_tag is None:
                continue
            label, value = clean(label_tag.get_text()), clean(value_tag.get_text())
            lowered = label.lower()
            if lowered.startswith("validit"):
                valid = validity(value)
            elif lowered == "internet":
                includes.append(plan_item(value))
            elif lowered.startswith("internet nuit"):
                includes.append(f"{plan_item(value)} la nuit")
                notes.append("Internet de nuit : de 22 h à 6 h.")
            elif "international" in lowered:
                includes.append(f"{duration(value)} international")
            elif lowered.startswith("appel vers tout"):
                includes.append(f"{duration(value)} tous opérateurs")
            elif lowered.startswith("appel"):
                includes.append(duration(value))
            elif lowered.startswith("sms vers orange"):
                includes.append(f"{value} SMS vers Orange")
            elif lowered.startswith("sms"):
                includes.append(f"{value} SMS")
            elif lowered.startswith("crédit"):
                credit = amount(value)
                includes.append(f"{grouped(credit)} Ar de crédit" if credit else value)
            elif value:
                includes.append(value)

        # "vers Australie, Canada… Composez directement le code 224*8*1": where the minutes go.
        where = re.match(r"vers (.+?)\.?\s*Composez", code_text, re.I)
        if where:
            notes.append(clean(where.group(1)).rstrip(".") + ".")

        plans.append({
            "id": f"{OPERATOR}-{slug(name)}",
            "category": _plan_category(name, includes),
            "title": {"fr": name, "mg": name, "en": name},
            "code": code,
            "kind": "action",
            "offer": {"price": _price(name, code, credit), "includes": includes, "validity": valid},
            "sources": [{"url": url, "type": "official", "seen": today}],
            **({"note": " ".join(dict.fromkeys(notes))} if notes else {}),
        })
    return plans


def _price(name: str, code: str, credit: int | None) -> int | None:
    """What the page says only through its codes and names.

    109*2*1000 is 1 000 Ar: Orange's 109 codes end with the price. A "Be 2000" holds
    2 000 Ar of credit and costs that much. Anything else has no price on the page.
    """
    call = re.fullmatch(r"109\*\d+\*(\d+)", code)
    if call:
        return int(call.group(1))
    named = re.fullmatch(r"Be (\d+)", name)
    if named and credit == int(named.group(1)):
        return credit
    return None


def _plan_category(name: str, includes: list[str]) -> str:
    lowered = name.lower()
    if lowered.startswith("hello") or (
        any("international" in i for i in includes) and not lowered.startswith("be ")
    ):
        return "international"
    if lowered.startswith(("allo", "sms")):
        return "calls"
    if lowered.startswith(("mix", "be ")):
        return "mixed"
    return "internet"


# --------------------------------------------------------------------- codes utiles

def collect_codes(fetcher, today: str) -> list[dict]:
    entries = parse_codes_page(fetcher.get(CODES_PAGE).text, today)
    if len(entries) < MIN_CODES:
        raise ScrapeError(f"only {len(entries)} useful codes found on {CODES_PAGE}")
    return entries


def parse_codes_page(html: str, today: str) -> list[dict]:
    """Each section of the page is a label and its code, or a list of "label : code"."""
    entries: dict[str, dict] = {}
    for item in soup(html).select(".accordion-item"):
        header = item.select_one(".accordion-button")
        heading = clean(header.get_text()) if header else ""
        for paragraph in item.select(".accordion-body p"):
            strong = paragraph.find("strong")
            raw = clean(strong.get_text() if strong else paragraph.get_text())
            if not raw:
                continue
            before = clean(paragraph.get_text(" ")).split(raw)[0].strip(" :")
            label = before or heading
            code = _code_from_page(raw)
            if code is None or not label or code in entries:
                continue
            entries[code] = _useful_code(label, code, today)
    return list(entries.values())


def _code_from_page(raw: str) -> str | None:
    """'#144#1#' as is; '225*numéro' -> '225*{numero}'; anything else is not a code."""
    raw = raw.replace(" ", "")
    raw = re.sub(r"num[ée]ro", "{numero}", raw, flags=re.I)
    if _USSD.fullmatch(raw) or re.fullmatch(r"\d{3}(\*(\d+|\{numero\}))+", raw):
        return raw
    return None


def _useful_code(label: str, code: str, today: str) -> dict:
    category, kind = _infer(label, code)
    return {
        "id": f"{OPERATOR}-{slug(label)}",
        "category": category,
        "title": {"fr": label, "mg": label, "en": label},
        "code": code,
        "kind": kind,
        "sources": [{"url": CODES_PAGE, "type": "official", "seen": today}],
    }


def _infer(label: str, code: str) -> tuple[str, str]:
    """A section and a kind for a code nobody has described yet; an action when unsure."""
    lowered = label.lower()
    if code.startswith("#144#"):
        if code == "#144#":
            return "money", "menu"
        for words, category in (
            (("transfert", "envoi"), "money-transfer"),
            (("retrait",), "money-withdrawal"),
            (("achat", "paiement", "payer"), "money-payment"),
            (("prêt", "épargne", "pret", "epargne"), "money-savings"),
            (("carte", "visa", "banque"), "money-bank"),
            (("code secret", "compte"), "money-account"),
        ):
            if any(w in lowered for w in words):
                return category, "action"
        return "money", "action"
    if "solde" in lowered:
        return "balance", "check"
    if "numéro d'appel" in lowered or "mon numéro" in lowered:
        return "line", "check"
    if "étranger" in lowered or "roaming" in lowered:
        return "international", "menu"
    if lowered.startswith("achat d'offres") or "offres" in lowered:
        return "menus", "menu"
    if "crédit" in lowered:
        return "recharge", "action"
    return "line", "action"
