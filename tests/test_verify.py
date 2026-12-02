from pathlib import Path

from ussd_codes.model import Code
from ussd_codes.verify import compact, page_text, summary, verify

FIXTURES = Path(__file__).parent / "fixtures"
ORANGE = "https://www.orange.mg/fr/codes-utiles.html"
YAS = "https://services.yas.mg/services/transfert-credit"


class Page:
    def __init__(self, text: str):
        self.text = text


class FakeFetcher:
    def __init__(self, pages: dict[str, str]):
        self.pages = pages
        self.asked: list[str] = []

    def get(self, url: str) -> Page:
        self.asked.append(url)
        if url not in self.pages:
            raise ConnectionError("HTTP 403")
        return Page(self.pages[url])


def make(code_id: str, operator: str, value: str, url: str, kind: str = "menu", **source) -> Code:
    return Code.from_source(
        {
            "id": code_id,
            "category": "menus",
            "title": {"fr": "x", "mg": "x", "en": "x"},
            "code": value,
            "kind": kind,
            "sources": [{"url": url, "type": "official", "seen": "2026-12-02", **source}],
        },
        operator,
    )


def pages() -> dict[str, str]:
    return {
        ORANGE: (FIXTURES / "orange_codes_utiles.html").read_text(encoding="utf-8"),
        YAS: (FIXTURES / "yas_transfert_credit.html").read_text(encoding="utf-8"),
    }


def test_codes_still_on_their_page_pass():
    codes = [
        make("orange-allowa", "orange", "#108#", ORANGE),
        make("orange-money-transfert", "orange", "#144#1#", ORANGE),
        make("orange-money-code-secret", "orange", "#144#5*1#", ORANGE, kind="action"),
        # A field: the page writes it in words, so only what comes before it is looked for.
        make("orange-phone-moi", "orange", "225*{numero}", ORANGE, kind="action"),
        make("yas-numero", "yas", "#120#", YAS, kind="check"),
        # Written over several lines with words for its fields: told with "match".
        make("yas-transfert-credit", "yas", "#311*{montant}*{numero}*{pin}#", YAS,
             kind="action", match="#311*Montant"),
    ]
    report = verify(codes, FakeFetcher(pages()))
    assert not report.problems, summary(report)
    assert all(report.status(c.id) == "found" for c in codes), summary(report)
    assert report.checked_pages == 2
    assert report.checked_codes == 6


def test_a_code_gone_from_its_page_is_reported():
    codes = [
        make("orange-allowa", "orange", "#108#", ORANGE),
        make("orange-money", "orange", "#144#", ORANGE),
        make("orange-old", "orange", "#145#", ORANGE),
    ]
    report = verify(codes, FakeFetcher(pages()))
    assert report.status("orange-old") == "missing"
    assert report.status("orange-allowa") == "found"
    assert not report.problems


def test_a_page_that_lost_most_of_its_codes_is_reworked_not_emptied():
    codes = [make(f"orange-gone-{n}", "orange", f"#14{n}*9#", ORANGE) for n in range(3)]
    codes.append(make("orange-allowa", "orange", "#108#", ORANGE))
    report = verify(codes, FakeFetcher(pages()))
    assert report.changed_pages == [ORANGE]
    assert all(report.status(c.id) is None for c in codes), "nothing is decided from that page"
    assert report.problems


def test_a_page_that_cannot_be_read_is_reported():
    url = "https://www.orange.mg/fr/disparue.html"
    report = verify([make("orange-x", "orange", "#145#", url)], FakeFetcher(pages()))
    assert report.unreachable == [f"{url}: HTTP 403"]
    assert report.status("orange-x") is None


def test_codes_on_official_pages_missing_from_the_catalogue_are_listed():
    report = verify([make("orange-allowa", "orange", "#108#", ORANGE)], FakeFetcher(pages()))
    assert {"#144#", "#144#1#", "#144#8#", "#321#", "#888#"} <= report.new[ORANGE]
    assert "#108#" not in report.new[ORANGE]


def test_codes_left_out_on_purpose_are_not_new():
    report = verify([make("orange-allowa", "orange", "#108#", ORANGE)], FakeFetcher(pages()),
                    excluded={"#144#8#"}, known={"#321#"})
    assert "#144#8#" not in report.new[ORANGE]
    assert "#321#" not in report.new[ORANGE]
    assert "#144#1#" in report.new[ORANGE]


def test_every_exclusion_says_why_and_is_not_published():
    import json
    from ussd_codes import build
    from ussd_codes.verify import excluded_codes

    document = json.loads((build.ROOT / "excluded.json").read_text(encoding="utf-8"))
    published = {compact(c["code"]) for c in json.loads(build.OUTPUT.read_text(encoding="utf-8"))["codes"]}
    for entry in document["codes"]:
        assert entry["reason"].strip() and entry["sources"], entry
        assert entry["operator"] in ("yas", "orange", "airtel"), entry
    assert not excluded_codes() & published


def test_pages_nobody_can_read_automatically_are_skipped():
    fetcher = FakeFetcher({})
    codes = [
        make("yas-old", "yas", "#357#", "https://x.com/yas_Madagascar/status/600280143211458560", kind="check"),
        make("yas-pdf", "yas", "#436#",
             "https://cdn.example.com/conditions.pdf"),
    ]
    report = verify(codes, fetcher)
    assert not report.problems
    assert fetcher.asked == []


def test_compact_reads_codes_however_they_are_spaced_or_escaped():
    assert compact("#144# 1 #") == "#144#1#"
    assert compact("\\*148\\*00#") == "*148*00#"
    assert "#311*Montantàtransférer*" in compact(page_text("<p>#311*Montant à<br>transférer*</p>"))
