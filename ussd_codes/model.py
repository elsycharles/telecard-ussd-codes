"""The catalogue's model, and every rule a code must pass before it is published."""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

LANGUAGES = ("fr", "mg", "en")

# What dialling the code does. It decides how an app should run it.
KINDS = (
    "check",  # reads something: a balance, a number, what is left of a plan
    "menu",  # opens the operator's menu, answered on screen by the user
    "action",  # does something: buys, sends, withdraws, pays, changes a setting
)

SOURCE_TYPES = (
    "official",  # a page or post of the operator itself
    "community",  # any other site
    "tested",  # dialled on a phone by a contributor; no link, a date
)

# Sections, in display order. A "money" section belongs to the operator's mobile
# money service: an app shows it under that service's name (MVola, Orange Money,
# Airtel Money), followed by the section title when there is one.
CATEGORIES: dict[str, dict] = {
    "menus": {"fr": "Menus", "mg": "Menu", "en": "Menus"},
    "balance": {"fr": "Solde et suivi", "mg": "Fahana sy fanaraha-maso", "en": "Balance and usage"},
    "recharge": {"fr": "Recharge et crédit", "mg": "Famenoana sy fahana", "en": "Top-up and credit"},
    "internet": {"fr": "Forfaits internet", "mg": "Tolotra internet", "en": "Data plans"},
    "calls": {"fr": "Appels et SMS", "mg": "Antso sy SMS", "en": "Calls and SMS"},
    "mixed": {"fr": "Forfaits mixtes", "mg": "Tolotra mifangaro", "en": "Combined plans"},
    "international": {"fr": "International et roaming", "mg": "Iraisam-pirenena sy roaming", "en": "International and roaming"},
    "line": {"fr": "Ma ligne", "mg": "Ny laharako", "en": "My line"},
    "money": {"fr": "", "mg": "", "en": ""},
    "money-transfer": {"fr": "Envoyer de l'argent", "mg": "Mandefa vola", "en": "Send money"},
    "money-withdrawal": {"fr": "Retrait", "mg": "Fisintomana", "en": "Cash out"},
    "money-payment": {"fr": "Paiements et achats", "mg": "Fandoavana sy fividianana", "en": "Payments and purchases"},
    "money-savings": {"fr": "Épargne et prêts", "mg": "Tahiry sy fampindramam-bola", "en": "Savings and loans"},
    "money-bank": {"fr": "Banque et carte", "mg": "Banky sy karatra", "en": "Bank and card"},
    "money-account": {"fr": "Compte et code secret", "mg": "Kaonty sy kaody miafina", "en": "Account and PIN"},
}

# Sections whose codes move money or buy something: always actions, so always
# confirmed before they are dialled.
SPENDING_CATEGORIES = ("money-transfer", "money-withdrawal", "money-payment")

FIELD_TYPES = (
    "pin",  # a secret: never shown, never stored by default
    "phone",  # a phone number
    "amount",  # an amount in Ariary
    "number",  # any other number: a card code, a count, a reference
)

# Fields every source may use without declaring them: the name in the code,
# its type and its label.
STANDARD_FIELDS: dict[str, tuple[str, dict]] = {
    "pin": ("pin", {"fr": "Code secret", "mg": "Kaody miafina", "en": "PIN"}),
    "numero": ("phone", {"fr": "Numéro", "mg": "Laharana", "en": "Phone number"}),
    "montant": ("amount", {"fr": "Montant", "mg": "Vola", "en": "Amount"}),
    "recharge": ("number", {"fr": "Code de la carte", "mg": "Kaodin'ny karatra", "en": "Card code"}),
    "sms": ("number", {"fr": "Nombre de SMS", "mg": "Isan'ny SMS", "en": "Number of SMS"}),
}

# Social networks: an operator's own account there is an official source, but
# its pages cannot be read by a robot, so they are not checked automatically.
SOCIAL_HOSTS = ("facebook.com", "x.com", "twitter.com", "linkedin.com")

_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_FIELD = re.compile(r"\{([A-Za-z][A-Za-z0-9_]*)\}")
_DIALLABLE = re.compile(r"^[0-9*#+]*$")
_VALIDITY = re.compile(r"^\d+(?:h|d)$")
# Nine digits or more in a row is a phone number or an account: personal data,
# or an example that must be a field instead.
_LONG_NUMBER = re.compile(r"\d{9,}")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ValidationError(ValueError):
    """A code is inconsistent and must not be published."""


class ScrapeError(RuntimeError):
    """A page could not be read, or did not hold what it should."""


@dataclass(frozen=True)
class Operator:
    id: str
    name: str
    money: str  # its mobile money service
    former_names: list[str]
    mcc_mnc: list[str]  # network codes, e.g. "64602"
    prefixes: list[str]  # national number prefixes, e.g. "032"
    official_sites: list[str]  # hosts or URL prefixes whose pages are official

    def to_json(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "money": self.money,
            "formerNames": self.former_names,
            "mccMnc": self.mcc_mnc,
            "prefixes": self.prefixes,
        }

    @staticmethod
    def from_json(data: dict) -> "Operator":
        return Operator(
            id=data["id"],
            name=data["name"],
            money=data["money"],
            former_names=list(data.get("formerNames", [])),
            mcc_mnc=list(data.get("mccMnc", [])),
            prefixes=list(data.get("prefixes", [])),
            official_sites=list(data.get("officialSites", [])),
        )

    def is_official(self, url: str) -> bool:
        parts = urlparse(url)
        host = parts.netloc.lower().removeprefix("www.").removeprefix("m.")
        address = (host + parts.path.rstrip("/")).lower()
        for site in self.official_sites:
            site = site.lower().removeprefix("www.").rstrip("/")
            if "/" in site:
                if address == site or address.startswith(site + "/"):
                    return True
            elif host == site or host.endswith("." + site):
                return True
        return False


@dataclass(frozen=True)
class Source:
    url: str | None  # none for a code tested on a phone
    type: str  # see SOURCE_TYPES
    seen: str  # ISO date the code was read there, or tested
    # Text on the page that shows the code, when the page does not write the
    # code itself (e.g. "#321*" for "#321*{recharge}#").
    match: str | None = None
    # ISO date the page or post was published, when it says so.
    published: str | None = None
    # What the source adds, in French, e.g. a fee the answer mentions.
    note: str | None = None

    @property
    def is_checkable(self) -> bool:
        """Whether a robot can read the page to check the code is still there."""
        if not self.url:
            return False
        parts = urlparse(self.url)
        host = parts.netloc.lower().removeprefix("www.").removeprefix("m.")
        if any(host == s or host.endswith("." + s) for s in SOCIAL_HOSTS):
            return False
        return not parts.path.lower().endswith(".pdf")

    def to_json(self) -> dict:
        data = {"type": self.type, "seen": self.seen}
        if self.url:
            data["url"] = self.url
        if self.note:
            data["note"] = self.note
        if self.published:
            data["published"] = self.published
        return data

    @staticmethod
    def from_json(data: dict) -> "Source":
        return Source(
            url=data.get("url"),
            type=data["type"],
            seen=data["seen"],
            match=data.get("match"),
            published=data.get("published"),
            note=data.get("note"),
        )


@dataclass(frozen=True)
class Field:
    name: str
    type: str
    label: dict

    def to_json(self) -> dict:
        return {"name": self.name, "type": self.type, "label": self.label}


@dataclass(frozen=True)
class Offer:
    price: int | None  # Ariary, taxes included
    includes: list[str]  # as the operator words it: "1 Go", "40 SMS", "15 min"
    validity: str | None  # "24h", "7d", "30d"…

    def to_json(self) -> dict:
        return {"price": self.price, "includes": self.includes, "validity": self.validity}

    @staticmethod
    def from_json(data: dict | None) -> "Offer | None":
        if data is None:
            return None
        return Offer(
            price=data.get("price"),
            includes=list(data.get("includes", [])),
            validity=data.get("validity"),
        )


@dataclass
class Code:
    id: str
    operator: str
    category: str
    title: dict
    code: str
    kind: str
    sources: list[Source]
    fields: list[Field] = field(default_factory=list)
    offer: Offer | None = None
    note: str | None = None

    @property
    def dial(self) -> str:
        """"ussd" for a code sent as USSD, "call" for a short number dialled as a call."""
        return "call" if self.code[:1].isdigit() else "ussd"

    @property
    def confirm(self) -> bool:
        """Whether running it must be confirmed first: anything that does something."""
        return self.kind == "action"

    @property
    def status(self) -> str:
        """"official" from the operator, "tested" on a phone, else "unverified"."""
        types = {s.type for s in self.sources}
        if "official" in types:
            return "official"
        return "tested" if "tested" in types else "unverified"

    def field_names(self) -> list[str]:
        names: list[str] = []
        for name in _FIELD.findall(self.code):
            if name not in names:
                names.append(name)
        return names

    def to_json(self) -> dict:
        data = {
            "id": self.id,
            "operator": self.operator,
            "category": self.category,
            "title": self.title,
            "code": self.code,
            "dial": self.dial,
            "kind": self.kind,
            "confirm": self.confirm,
            "fields": [f.to_json() for f in self.fields],
            "status": self.status,
            "sources": [s.to_json() for s in self.sources],
        }
        if self.offer is not None:
            data["offer"] = self.offer.to_json()
        if self.note:
            data["note"] = self.note
        return data

    @staticmethod
    def from_source(data: dict, operator: str) -> "Code":
        """A code as written in sources/*.json: standard fields need no declaration."""
        declared = {f["name"]: f for f in data.get("fields", [])}
        code = Code(
            id=data["id"],
            operator=operator,
            category=data["category"],
            title=data["title"],
            code=data["code"],
            kind=data["kind"],
            sources=[Source.from_json(s) for s in data["sources"]],
            offer=Offer.from_json(data.get("offer")),
            note=data.get("note"),
        )
        fields = []
        for name in code.field_names():
            if name in declared:
                entry = declared[name]
                fields.append(Field(name, entry["type"], entry["label"]))
            elif name in STANDARD_FIELDS:
                type_, label = STANDARD_FIELDS[name]
                fields.append(Field(name, type_, dict(label)))
            else:
                raise ValidationError(f"{code.id}: field {{{name}}} is neither standard nor declared")
        code.fields = fields
        return code

    @staticmethod
    def from_json(data: dict) -> "Code":
        """A code as published in codes.json."""
        return Code(
            id=data["id"],
            operator=data["operator"],
            category=data["category"],
            title=data["title"],
            code=data["code"],
            kind=data["kind"],
            sources=[Source.from_json(s) for s in data["sources"]],
            fields=[Field(f["name"], f["type"], f["label"]) for f in data.get("fields", [])],
            offer=Offer.from_json(data.get("offer")),
            note=data.get("note"),
        )


def _check_text(where: str, what: str, texts: dict, max_length: int) -> None:
    if not isinstance(texts, dict):
        raise ValidationError(f"{where}: {what} must give one text per language")
    for language in LANGUAGES:
        text = texts.get(language)
        if not isinstance(text, str) or not text.strip():
            raise ValidationError(f"{where}: {what} has no '{language}' text")
        if len(text) > max_length:
            raise ValidationError(f"{where}: {what} '{language}' is longer than {max_length}")
    extra = set(texts) - set(LANGUAGES)
    if extra:
        raise ValidationError(f"{where}: {what} has unknown languages {sorted(extra)}")


def _check_date(where: str, value: str | None) -> None:
    if value is None:
        return
    if not _DATE.match(value):
        raise ValidationError(f"{where}: '{value}' is not an ISO date")
    dt.date.fromisoformat(value)


def validate_operator(operator: Operator) -> None:
    where = f"operator {operator.id}"
    if not _ID.match(operator.id):
        raise ValidationError(f"{where}: invalid id")
    if not operator.name or not operator.money:
        raise ValidationError(f"{where}: name and money service are required")
    if not operator.official_sites:
        raise ValidationError(f"{where}: no official site")
    for network in operator.mcc_mnc:
        if not re.fullmatch(r"\d{5,6}", network):
            raise ValidationError(f"{where}: invalid network code {network}")


def validate(code: Code, operator: Operator) -> None:
    """Rejects a code an app must never be handed."""
    where = code.id
    if not _ID.match(code.id) or not code.id.startswith(operator.id + "-"):
        raise ValidationError(f"{where}: id must be kebab-case and start with '{operator.id}-'")
    if code.operator != operator.id:
        raise ValidationError(f"{where}: belongs to {code.operator}, not {operator.id}")
    if code.category not in CATEGORIES:
        raise ValidationError(f"{where}: unknown category {code.category}")
    if code.kind not in KINDS:
        raise ValidationError(f"{where}: unknown kind {code.kind}")
    _check_text(where, "title", code.title, 48)

    # The code itself: what a phone dialler accepts, plus {fields}.
    literal = _FIELD.sub("", code.code)
    if not code.code or not _DIALLABLE.match(literal) or "{" in literal or "}" in literal:
        raise ValidationError(f"{where}: '{code.code}' has characters a phone cannot dial")
    if _LONG_NUMBER.search(literal):
        raise ValidationError(f"{where}: '{code.code}' holds a phone or account number; use a field")
    if code.dial == "ussd":
        if code.code[0] not in "*#" or not code.code.endswith("#"):
            raise ValidationError(f"{where}: a USSD code starts with * or # and ends with #")
    elif "#" in code.code or "*" not in code.code:
        raise ValidationError(f"{where}: a short number dialled as a call is digits and * only")
    if code.dial == "call" and code.kind == "check":
        raise ValidationError(f"{where}: a call cannot be read; it must be an action or a menu")

    # Fields: declared once, typed, labelled.
    names = code.field_names()
    if [f.name for f in code.fields] != names:
        raise ValidationError(f"{where}: fields do not match the code's {{fields}}")
    for item in code.fields:
        if item.type not in FIELD_TYPES:
            raise ValidationError(f"{where}: field {item.name} has unknown type {item.type}")
        if item.name.lower() in ("pin", "code_secret", "codesecret", "secret") and item.type != "pin":
            raise ValidationError(f"{where}: field {item.name} is a secret and must be of type pin")
        _check_text(where, f"field {item.name} label", item.label, 32)
    # Sending money or credit to somebody, or spending it, is never a mere check.
    if code.kind == "check" and any(f.type in ("phone", "amount") for f in code.fields):
        raise ValidationError(f"{where}: a code that takes a number or an amount is an action")
    # Whatever moves money or buys something is confirmed before it is dialled.
    if code.category in SPENDING_CATEGORIES and code.kind != "action":
        raise ValidationError(f"{where}: a code in {code.category} must be an action")

    # Sources: at least one, dated, and official only on the operator's own sites.
    if not code.sources:
        raise ValidationError(f"{where}: no source")
    for source in code.sources:
        if source.type not in SOURCE_TYPES:
            raise ValidationError(f"{where}: unknown source type {source.type}")
        _check_date(where, source.seen)
        if source.type == "tested":
            if source.url:
                raise ValidationError(f"{where}: a tested source has a date, not a link")
            continue
        if not source.url or urlparse(source.url).scheme != "https":
            raise ValidationError(f"{where}: source {source.url} is not an https link")
        _check_date(where, source.published)
        if source.type == "official" and not operator.is_official(source.url):
            raise ValidationError(f"{where}: {source.url} is not one of {operator.name}'s sites")
        if source.type == "community" and operator.is_official(source.url):
            raise ValidationError(f"{where}: {source.url} is {operator.name}'s own site: official")

    # A code only other sites give may read or open a menu, never buy or send by
    # itself: a wrong one would spend somebody's money on the wrong thing.
    if code.status == "unverified" and (
        code.offer is not None or any(f.type == "amount" for f in code.fields)
    ):
        raise ValidationError(f"{where}: buys or sends by itself: needs an official or tested source")

    if code.offer is not None:
        if code.offer.price is not None and (not isinstance(code.offer.price, int) or code.offer.price <= 0):
            raise ValidationError(f"{where}: invalid price {code.offer.price}")
        if code.offer.validity is not None and not _VALIDITY.match(code.offer.validity):
            raise ValidationError(f"{where}: invalid validity {code.offer.validity}")
        if not all(isinstance(i, str) and i.strip() for i in code.offer.includes):
            raise ValidationError(f"{where}: empty item in the offer")
        if code.kind != "action":
            raise ValidationError(f"{where}: an offer is bought: it must be an action")


def validate_all(operators: list[Operator], codes: list[Code]) -> None:
    by_id = {}
    for operator in operators:
        validate_operator(operator)
        if operator.id in by_id:
            raise ValidationError(f"duplicate operator {operator.id}")
        by_id[operator.id] = operator
    ids: set[str] = set()
    dialled: set[tuple[str, str]] = set()
    for code in codes:
        operator = by_id.get(code.operator)
        if operator is None:
            raise ValidationError(f"{code.id}: unknown operator {code.operator}")
        validate(code, operator)
        if code.id in ids:
            raise ValidationError(f"duplicate id {code.id}")
        ids.add(code.id)
        key = (code.operator, code.code)
        if key in dialled:
            raise ValidationError(f"{code.id}: {code.code} is already in the catalogue")
        dialled.add(key)
