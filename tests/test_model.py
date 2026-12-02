import pytest

from ussd_codes.model import Code, Operator, ValidationError, validate, validate_all

OPERATOR = Operator(
    id="yas",
    name="Yas",
    money="MVola",
    former_names=["Telma"],
    mcc_mnc=["64604"],
    prefixes=["034", "038"],
    official_sites=["yas.mg", "mvola.mg", "x.com/yas_Madagascar"],
)

OFFICIAL = {"url": "https://services.yas.mg/services/transfert-credit", "type": "official", "seen": "2026-12-02"}
COMMUNITY = {"url": "https://www.madacamp.com/Telma", "type": "community", "seen": "2026-12-02"}


def entry(**overrides) -> dict:
    data = {
        "id": "yas-test",
        "category": "balance",
        "title": {"fr": "Solde", "mg": "Fahana", "en": "Balance"},
        "code": "#359#",
        "kind": "check",
        "sources": [OFFICIAL],
    }
    data.update(overrides)
    return data


def code(**overrides) -> Code:
    return Code.from_source(entry(**overrides), "yas")


def test_a_plain_check_is_valid():
    item = code()
    validate(item, OPERATOR)
    assert item.dial == "ussd"
    assert item.status == "official"
    assert item.confirm is False
    assert item.fields == []


def test_standard_fields_are_filled_in_from_the_code():
    item = code(
        id="yas-transfert-credit",
        category="recharge",
        code="#311*{montant}*{numero}*{pin}#",
        kind="action",
    )
    validate(item, OPERATOR)
    assert [(f.name, f.type) for f in item.fields] == [
        ("montant", "amount"),
        ("numero", "phone"),
        ("pin", "pin"),
    ]
    assert item.fields[2].label["fr"] == "Code secret"
    assert item.confirm is True


def test_a_field_used_twice_is_asked_once():
    item = code(code="#111*{pin}*{pin}#")
    assert [f.name for f in item.fields] == ["pin"]


def test_an_unknown_field_must_be_declared():
    with pytest.raises(ValidationError, match="neither standard nor declared"):
        code(code="#111*{reference}#")
    item = code(
        code="#111*{reference}#",
        kind="action",
        category="money-payment",
        fields=[{"name": "reference", "type": "number",
                 "label": {"fr": "Référence", "mg": "Laharana", "en": "Reference"}}],
    )
    validate(item, OPERATOR)


def test_a_secret_must_be_masked():
    item = code(
        code="#111*{pin}#",
        fields=[{"name": "pin", "type": "number", "label": {"fr": "PIN", "mg": "PIN", "en": "PIN"}}],
    )
    with pytest.raises(ValidationError, match="must be of type pin"):
        validate(item, OPERATOR)


@pytest.mark.parametrize(
    "value",
    ["#111*1*a#", "#111*1* 2#", "#111*1*????#", "#111*1*{montant#", "111#", "#111*1"],
)
def test_codes_a_phone_cannot_dial_are_rejected(value):
    with pytest.raises(ValidationError):
        validate(code(code=value, kind="menu"), OPERATOR)


def test_a_phone_number_inside_a_code_is_rejected():
    with pytest.raises(ValidationError, match="use a field"):
        validate(code(code="#111*1*1*5*0341234567#", kind="action", category="recharge"), OPERATOR)


def test_a_short_number_is_dialled_as_a_call():
    item = code(code="109*2*1000", kind="action", category="internet",
                offer={"price": 1000, "includes": ["1 Go"], "validity": "24h"})
    validate(item, OPERATOR)
    assert item.dial == "call"
    with pytest.raises(ValidationError, match="cannot be read"):
        validate(code(code="109*2*1000"), OPERATOR)


def test_sending_or_spending_is_never_a_check():
    with pytest.raises(ValidationError, match="is an action"):
        validate(code(code="#311*{montant}*{numero}*{pin}#"), OPERATOR)
    with pytest.raises(ValidationError, match="must be an action"):
        validate(code(code="#111*1*2#", category="money-transfer", kind="menu"), OPERATOR)
    with pytest.raises(ValidationError, match="must be an action"):
        validate(code(code="#322*64#", category="internet", kind="menu",
                      offer={"price": 1000, "includes": ["1 Go"], "validity": "24h"}), OPERATOR)


def test_official_means_the_operator_s_own_site():
    with pytest.raises(ValidationError, match="not one of Yas's sites"):
        validate(code(sources=[COMMUNITY | {"type": "official"}]), OPERATOR)
    with pytest.raises(ValidationError, match="own site: official"):
        validate(code(sources=[OFFICIAL | {"type": "community"}]), OPERATOR)
    item = code(sources=[COMMUNITY])
    validate(item, OPERATOR)
    assert item.status == "unverified"
    # An operator's own account on a social network counts, not anybody's.
    validate(code(sources=[{"url": "https://x.com/yas_Madagascar/status/600280143211458560",
                            "type": "official", "seen": "2026-12-02"}]), OPERATOR)
    with pytest.raises(ValidationError):
        validate(code(sources=[{"url": "https://x.com/someone/status/1",
                                "type": "official", "seen": "2026-12-02"}]), OPERATOR)


def test_a_tested_code_needs_no_link_but_a_date():
    item = code(sources=[{"type": "tested", "seen": "2026-12-01"}])
    validate(item, OPERATOR)
    assert item.status == "tested"
    with pytest.raises(ValidationError):
        validate(code(sources=[{"type": "tested", "seen": "hier"}]), OPERATOR)


def test_every_language_is_required():
    with pytest.raises(ValidationError, match="no 'mg' text"):
        validate(code(title={"fr": "Solde", "en": "Balance"}), OPERATOR)


def test_ids_and_codes_are_unique():
    first = code()
    with pytest.raises(ValidationError, match="duplicate id"):
        validate_all([OPERATOR], [first, code(code="#357#")])
    with pytest.raises(ValidationError, match="already in the catalogue"):
        validate_all([OPERATOR], [first, code(id="yas-other")])


def test_the_id_names_its_operator():
    with pytest.raises(ValidationError, match="start with 'yas-'"):
        validate(code(id="orange-solde"), OPERATOR)


def test_a_code_only_other_sites_give_never_spends_by_itself():
    with pytest.raises(ValidationError, match="needs an official or tested source"):
        validate(code(code="#322*64#", category="internet", kind="action", sources=[COMMUNITY],
                      offer={"price": 1000, "includes": ["1 Go"], "validity": "24h"}), OPERATOR)
    with pytest.raises(ValidationError, match="needs an official or tested source"):
        validate(code(code="#311*{montant}*{numero}*{pin}#", category="recharge", kind="action",
                      sources=[COMMUNITY]), OPERATOR)
    # Opening a transfer menu is fine: nothing moves until the user answers it.
    validate(code(code="#111*1*2#", category="money-transfer", kind="action", sources=[COMMUNITY]), OPERATOR)


def test_status_prefers_the_operator_then_a_phone():
    tested = {"type": "tested", "seen": "2026-12-01"}
    assert code(sources=[COMMUNITY, tested]).status == "tested"
    assert code(sources=[COMMUNITY, tested, OFFICIAL]).status == "official"
