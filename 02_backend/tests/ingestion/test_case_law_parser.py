# Tests for app/ingestion/case_law/courtlistener.py: fetching, parsing, and skipping.
#
# Parsing tests use the two fixtures, which are trimmed copies of real API responses:
# - courtlistener_opinions_sample.json: Livingston v. State (Ind. 2018, HTML with a reporter
#   citation) and Aegean v. Taggart (Ind. Ct. App. 2025, PDF text, no reporter citation)
# - courtlistener_malformed_sample.json: an opinion with no text, a case with no name, and a
#   case with no opinion attached
# No test touches the network: request_json is replaced in every test (see no_network below).

import email.message
import io
import json
import logging
import urllib.error
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from app.ingestion.case_law import courtlistener as cl
from app.ingestion.case_law.records import DUPLICATE, MALFORMED, NO_CITATION, NO_TEXT

FIXTURES = Path(__file__).parent / "fixtures"
LIVINGSTON_ID = "4355132"
AEGEAN_ID = "11062224"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


GOOD = load("courtlistener_opinions_sample.json")
BAD = load("courtlistener_malformed_sample.json")


# Makes every test network-free and instant: any real request fails the test, sleeps are
# recorded instead of slept, and the rate limiter starts fresh.
@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(url):
        raise AssertionError(f"test tried to use the network: {url}")

    sleeps = []
    monkeypatch.setattr(cl, "request_json", refuse)
    monkeypatch.setattr(cl.time, "sleep", sleeps.append)
    monkeypatch.setattr(cl, "_last_request_time", None)
    return sleeps


# Parses the one search result in `fixture` whose case has this opinion id.
def parse_fixture(fixture: dict, opinion_id: str, skipped: Counter | None = None):
    result = next(
        r for r in fixture["search_page"]["results"] if str(r["opinions"][0]["id"]) == opinion_id
    )
    return cl.parse_opinion(result, fixture["opinions"][opinion_id], skipped or Counter())


# Points iter_opinions at fixture data instead of the API.
# results_by_court: {"ind": [search results...]}; opinions: {"id": opinion data}
def fake_api(monkeypatch, results_by_court: dict, opinions: dict):
    monkeypatch.setattr(
        cl, "iter_search_results", lambda court, limit, filed_after: iter(results_by_court[court])
    )
    monkeypatch.setattr(
        cl, "fetch_opinion", lambda opinion_id, cache_dir: opinions[str(opinion_id)]
    )


def http_error(code: int, retry_after: str | None = None) -> urllib.error.HTTPError:
    headers = email.message.Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError("https://example.test", code, "error", headers, io.BytesIO())


# Returns a fake request_json that gives back (or raises) each item in turn.
def responses(*items):
    remaining = list(items)

    def fake(url):
        item = remaining.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return fake


# ---- Parsing a full opinion --------------------------------------------------------------


def test_html_opinion_metadata():
    opinion = parse_fixture(GOOD, LIVINGSTON_ID)

    assert opinion.external_id == LIVINGSTON_ID
    assert opinion.case_name == "Lisa Livingston v. State of Indiana"
    assert opinion.citation == "113 N.E.3d 611"
    assert opinion.docket_number == "18S-CR-623"
    assert opinion.decision_date == date(2018, 12, 28)
    assert opinion.court.name == "Indiana Supreme Court"
    assert opinion.court.jurisdiction == "US-IN"  # the API contract's code
    assert opinion.source_url == (
        "https://www.courtlistener.com/opinion/4577879/lisa-livingston-v-state-of-indiana/"
    )


def test_html_opinion_paragraphs_are_clean_text_in_order():
    paragraphs = parse_fixture(GOOD, LIVINGSTON_ID).paragraphs

    assert len(paragraphs) == 18
    assert paragraphs[0].startswith("Without a plea agreement, Lisa Livingston pled guilty")
    assert paragraphs[1].startswith("In August 2013, police officers")
    for paragraph in paragraphs:
        assert "<" not in paragraph and "\n" not in paragraph and "  " not in paragraph


def test_html_footnotes_are_kept_and_labeled():
    paragraphs = parse_fixture(GOOD, LIVINGSTON_ID).paragraphs

    assert paragraphs[-1].startswith("Footnote 1: Although the Court of Appeals decision")


def test_pdf_opinion_without_reporter_citation_gets_docket_citation():
    opinion = parse_fixture(GOOD, AEGEAN_ID)

    assert opinion.docket_number == "24A-PL-2270"
    assert opinion.citation == (
        "Aegean LLC d/b/a Public Agency Training Council v. Taggart Insurance Center Inc., "
        "No. 24A-PL-2270 (Ind. Ct. App. May 30, 2025)"
    )
    assert opinion.court.name == "Indiana Court of Appeals"


def test_pdf_opinion_drops_cover_page_and_page_footers():
    paragraphs = parse_fixture(GOOD, AEGEAN_ID).paragraphs
    text = " ".join(paragraphs)

    assert paragraphs[0] == "Weissmann, Judge."
    assert "Appellant-Plaintiff" not in text  # from the cover page
    assert "Page 1 of 18" not in text and "Page 2 of 18" not in text


def test_pdf_opinion_splits_on_numbered_paragraphs_and_joins_lines():
    paragraphs = parse_fixture(GOOD, AEGEAN_ID).paragraphs

    assert paragraphs[1].startswith("[1] Aegean, LLC is in the business of training firefighters")
    assert paragraphs[2].startswith("[2] Aegean appeals")
    # [1] is wrapped over several double-spaced lines in the PDF
    assert "throughout the United States. After discovering" in paragraphs[1]
    for paragraph in paragraphs:
        assert "\n" not in paragraph and "  " not in paragraph


# ---- Skipping bad opinions ---------------------------------------------------------------


def test_malformed_cases_are_skipped_and_counted(monkeypatch):
    fake_api(monkeypatch, {"ind": BAD["search_page"]["results"]}, BAD["opinions"])
    skipped = Counter()

    opinions = list(cl.iter_opinions(["ind"], skipped))

    assert opinions == []
    # no text, no case name, no opinion attached
    assert skipped == Counter({NO_TEXT: 1, MALFORMED: 2})


def test_a_bad_case_does_not_stop_the_run(monkeypatch):
    results = [BAD["search_page"]["results"][0], *GOOD["search_page"]["results"]]
    fake_api(monkeypatch, {"ind": results}, {**GOOD["opinions"], **BAD["opinions"]})
    skipped = Counter()

    opinions = list(cl.iter_opinions(["ind"], skipped))

    assert [o.external_id for o in opinions] == [LIVINGSTON_ID, AEGEAN_ID]
    assert skipped == Counter({NO_TEXT: 1})


def test_same_opinion_twice_is_skipped_as_duplicate(monkeypatch):
    livingston = GOOD["search_page"]["results"][0]
    fake_api(monkeypatch, {"ind": [livingston], "indctapp": [livingston]}, GOOD["opinions"])
    skipped = Counter()

    opinions = list(cl.iter_opinions(["ind", "indctapp"], skipped))

    assert len(opinions) == 1
    assert skipped == Counter({DUPLICATE: 1})


def test_case_with_no_citation_and_no_docket_is_skipped():
    result = dict(GOOD["search_page"]["results"][1], docketNumber="")
    skipped = Counter()

    assert cl.parse_opinion(result, GOOD["opinions"][AEGEAN_ID], skipped) is None
    assert skipped == Counter({NO_CITATION: 1})


def test_skipped_case_is_logged_with_its_reason(caplog):
    result = dict(GOOD["search_page"]["results"][0], caseName="")

    with caplog.at_level(logging.WARNING):
        cl.parse_opinion(result, GOOD["opinions"][LIVINGSTON_ID], Counter())

    assert "lisa-livingston-v-state-of-indiana" in caplog.text
    assert "malformed" in caplog.text


def test_dissents_and_concurrences_are_not_ingested():
    result = {
        "opinions": [
            {"id": 1, "type": "lead-opinion"},
            {"id": 2, "type": "dissent"},
            {"id": 3, "type": "concurrence"},
            {"id": 4, "type": "concurring-in-part-and-dissenting-in-part"},
            {"id": 5, "type": "combined-opinion"},
        ]
    }

    assert cl.main_opinion_ids(result) == [1, 5]


# ---- Citations and docket numbers --------------------------------------------------------


def test_reporter_citation_is_preferred_over_docket():
    citation = cl.format_citation(
        ["113 N.E.3d 611"], "A v. B", "18S-CR-623", "Ind.", date(2018, 12, 28)
    )

    assert citation == "113 N.E.3d 611"


@pytest.mark.parametrize(
    ("decided", "expected_date"),
    [
        (date(2026, 10, 2), "Oct. 2, 2026"),
        (date(2025, 5, 30), "May 30, 2025"),
        (date(2024, 9, 9), "Sept. 9, 2024"),
        (date(2024, 6, 1), "June 1, 2024"),
    ],
)
def test_docket_citation_uses_bluebook_month_abbreviations(decided, expected_date):
    citation = cl.format_citation([], "A v. B", "26S-OR-265", "Ind.", decided)

    assert citation == f"A v. B, No. 26S-OR-265 (Ind. {expected_date})"


def test_no_citation_without_reporter_or_docket():
    assert cl.format_citation([], "A v. B", "", "Ind.", date(2026, 1, 1)) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("24A-PL-02270", "24A-PL-2270"),
        ("Supreme Court Case 18S-CR-623", "18S-CR-623"),
        ("26A-PO-01428", "26A-PO-1428"),
        ("26S-OR-265", "26S-OR-265"),
        ("", ""),
    ],
)
def test_docket_numbers_are_cleaned(raw, expected):
    assert cl.clean_docket_number(raw) == expected


# ---- PDF text clean-up (small made-up examples) ------------------------------------------


def test_double_spaced_pdf_only_breaks_paragraphs_on_two_blank_lines():
    text = (
        "cover page\f"
        "first line of one paragraph\n\nsecond line of it\n\n\n"
        "a new paragraph\n\nstill the new one\n"
    )

    assert cl.pdf_paragraphs(text) == [
        "first line of one paragraph second line of it",
        "a new paragraph still the new one",
    ]


def test_single_spaced_pdf_breaks_paragraphs_on_one_blank_line():
    text = "cover\fline one\nline two\n\nnext paragraph\nmore of it\n"

    assert cl.pdf_paragraphs(text) == ["line one line two", "next paragraph more of it"]


def test_paragraph_continues_across_a_page_break():
    text = (
        "cover\f"
        "the sentence starts\nhere and\n\n"
        "Court of Appeals of Indiana | Opinion 1 | May 1, 2025   Page 2 of 3\n\f"
        "ends on the next page.\n"
    )

    assert cl.pdf_paragraphs(text) == ["the sentence starts here and ends on the next page."]


def test_word_split_with_a_dash_is_joined_without_a_space():
    text = "cover\fa sentence of twenty-\nthree years\n"

    assert cl.pdf_paragraphs(text) == ["a sentence of twenty-three years"]


# Laid out like the end of a real Supreme Court opinion (single-spaced).
def test_attorney_list_at_the_end_is_dropped():
    text = (
        "cover\f"
        "The judgment\nis affirmed.\n\n"
        "Rush, C.J., and\nMassa, J., concur.\n\n"
        "ATTORNEYS FOR APPELLANT\nJane Doe\nIndianapolis, Indiana\n\n"
        "ATTORNEY FOR APPELLEE\nJohn Roe\n"
    )

    assert cl.pdf_paragraphs(text) == [
        "The judgment is affirmed.",
        "Rush, C.J., and Massa, J., concur.",
    ]


def test_single_page_pdf_keeps_its_only_page():
    assert cl.pdf_paragraphs("just one page of text\n") == ["just one page of text"]


def test_opinion_with_no_text_has_no_paragraphs():
    assert cl.opinion_paragraphs({"plain_text": "", "html_with_citations": ""}) == []


# ---- Fetching ----------------------------------------------------------------------------


def test_rate_limited_request_waits_for_retry_after_then_retries(monkeypatch, no_network):
    monkeypatch.setattr(cl, "request_json", responses(http_error(429, "22"), {"ok": True}))

    assert cl.fetch_json("https://example.test") == {"ok": True}
    assert 23 in no_network  # Retry-After + 1


def test_rate_limited_request_without_retry_after_waits_the_default(monkeypatch, no_network):
    monkeypatch.setattr(cl, "request_json", responses(http_error(429), {"ok": True}))

    cl.fetch_json("https://example.test")

    assert cl.DEFAULT_RETRY_AFTER_SECONDS in no_network


def test_server_error_is_retried(monkeypatch):
    monkeypatch.setattr(cl, "request_json", responses(http_error(503), {"ok": True}))

    assert cl.fetch_json("https://example.test") == {"ok": True}


def test_bad_token_fails_right_away(monkeypatch):
    monkeypatch.setattr(cl, "request_json", responses(http_error(401)))

    with pytest.raises(cl.CourtListenerError, match="API token"):
        cl.fetch_json("https://example.test")


def test_gives_up_after_max_attempts(monkeypatch):
    attempts = []

    def always_times_out(url):
        attempts.append(url)
        raise TimeoutError("timed out")

    monkeypatch.setattr(cl, "request_json", always_times_out)

    with pytest.raises(cl.CourtListenerError, match="gave up"):
        cl.fetch_json("https://example.test")
    assert len(attempts) == cl.MAX_ATTEMPTS


def test_missing_token_fails_before_any_request(monkeypatch):
    monkeypatch.undo()  # put the real request_json back; it should stop before the network
    monkeypatch.setattr(cl.settings, "courtlistener_api_token", "")

    with pytest.raises(cl.CourtListenerError, match="COURTLISTENER_API_TOKEN"):
        cl.request_json("https://example.test")


def test_requests_are_spaced_out(monkeypatch, no_network):
    clock = iter([100.0, 103.0, 112.5])  # first request at 100, the next one asked for at 103
    monkeypatch.setattr(cl.time, "monotonic", lambda: next(clock))

    cl.wait_for_rate_limit()
    cl.wait_for_rate_limit()

    assert no_network == [cl.REQUEST_INTERVAL_SECONDS - 3]


def test_search_follows_next_links_and_stops_at_limit(monkeypatch):
    pages = {
        cl.search_url("ind"): {"results": [{"n": 1}, {"n": 2}], "next": "page-2"},
        "page-2": {"results": [{"n": 3}], "next": None},
    }
    monkeypatch.setattr(cl, "fetch_json", pages.__getitem__)

    assert [r["n"] for r in cl.iter_search_results("ind")] == [1, 2, 3]
    assert [r["n"] for r in cl.iter_search_results("ind", limit=2)] == [1, 2]


def test_opinion_is_cached_after_the_first_fetch(monkeypatch, tmp_path):
    requested = []
    monkeypatch.setattr(cl, "fetch_json", lambda url: requested.append(url) or {"id": 7})

    first = cl.fetch_opinion(7, tmp_path)
    second = cl.fetch_opinion("7", tmp_path)

    assert first == second == {"id": 7}
    assert len(requested) == 1
    assert (tmp_path / "opinions" / "7.json").exists()
    assert not list(tmp_path.rglob("*.part"))
