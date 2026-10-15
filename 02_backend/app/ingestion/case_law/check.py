# The ingestion check on /admin/case-law-status (US-01-D, acceptance criterion 2).
#
# Runs stored sample opinions (check_samples.json) through the same functions a real run uses,
# parse_opinion and chunk_opinion, and reports what a run would do with each: skip it, and why,
# or save it as these chunks. Nothing is fetched, embedded or saved, so it's instant and safe to
# click during a demo. A public court database can't be made to return a malformed document on
# demand; these samples can.

import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

from app.ai.embeddings import count_tokens
from app.ingestion.case_law.chunker import chunk_opinion, embedding_text
from app.ingestion.case_law.courtlistener import main_opinion_ids, parse_opinion
from app.ingestion.case_law.records import COURTS, MALFORMED, NO_CITATION, NO_TEXT
from app.schemas.case_law_status import (
    ChunkPreview,
    IngestionCheckAllResponse,
    IngestionCheckResult,
    IngestionCheckSample,
)

SAMPLES_FILE = Path(__file__).with_name("check_samples.json")
PREVIEW_CHARACTERS = 160

# What each skip reason means, worded as parse_opinion logs it.
REASON_DETAILS = {
    MALFORMED: "missing court, case name, or date",
    NO_TEXT: "opinion has no text",
    NO_CITATION: "no reporter citation or docket number",
}


# The stored samples, read once.
# Output: list of dicts with id, label, result (a search result), opinion (fetched opinion or None)
# Used in: sample_list, check_sample_id, check_all
@lru_cache(maxsize=1)
def load_samples() -> tuple[dict, ...]:
    return tuple(json.loads(SAMPLES_FILE.read_text(encoding="utf-8"))["samples"])


# The samples' ids and labels, for the page's dropdown.
# Used in: routers/case_law_status.py
def sample_list() -> list[IngestionCheckSample]:
    return [
        IngestionCheckSample(id=sample["id"], label=sample["label"]) for sample in load_samples()
    ]


# Checks the sample with this id.
# Input: sample_id
# Output: its result, or None for an unknown id
# Used in: routers/case_law_status.py
def check_sample_id(sample_id: str) -> IngestionCheckResult | None:
    sample = next((sample for sample in load_samples() if sample["id"] == sample_id), None)
    return check_sample(sample) if sample else None


# Checks every sample in order, the way a run goes through its opinions: a skipped one doesn't
# stop the rest.
# Output: every result, and the counts
# Used in: routers/case_law_status.py
def check_all() -> IngestionCheckAllResponse:
    results = [check_sample(sample) for sample in load_samples()]
    skipped = [result for result in results if result.status == "skipped"]
    return IngestionCheckAllResponse(
        results=results,
        checked=len(results),
        skipped=len(skipped),
        would_save=len(results) - len(skipped),
        skip_reasons=dict(Counter(result.reason for result in skipped)),
    )


# Names the fields parse_opinion requires that a search result lacks, so the page can say
# "no decision date" rather than the log's "missing court, case name, or date".
# Input: result (a search result)
# Output: e.g. "missing decision date", or None when none of them is missing
# Used in: check_sample
def missing_fields(result: dict) -> str | None:
    missing = [
        name
        for name, present in (
            ("court", result.get("court_id") in COURTS),
            ("case name", (result.get("caseName") or "").strip()),
            ("decision date", result.get("dateFiled")),
        )
        if not present
    ]
    return "missing " + ", ".join(missing) if missing else None


# What a real run would do with one sample.
# Input: sample (from load_samples)
# Output: "skipped" with the reason, or "would_save" with a preview of each chunk
# Used in: check_sample_id, check_all
def check_sample(sample: dict) -> IngestionCheckResult:
    result, opinion_data = sample["result"], sample["opinion"]
    skipped = Counter()

    def skip(reason: str, detail: str) -> IngestionCheckResult:
        return IngestionCheckResult(
            sample_id=sample["id"],
            label=sample["label"],
            status="skipped",
            reason=reason,
            detail=detail,
        )

    # iter_opinions' first check: a case with no main opinion attached
    if not main_opinion_ids(result) or opinion_data is None:
        return skip(MALFORMED, "no opinion attached")

    opinion = parse_opinion(result, opinion_data, skipped)
    if opinion is None:
        reason = next(iter(skipped))
        return skip(reason, missing_fields(result) or REASON_DETAILS.get(reason, reason))
    try:
        chunks = chunk_opinion(opinion)
    except ValueError as e:  # chunk_opinions counts this as malformed too
        return skip(MALFORMED, str(e))

    return IngestionCheckResult(
        sample_id=sample["id"],
        label=sample["label"],
        status="would_save",
        case_name=opinion.case_name,
        chunks=[
            ChunkPreview(
                chunk_index=chunk.chunk_index,
                tokens=count_tokens(embedding_text(chunk)),
                jurisdiction=opinion.court.jurisdiction,
                court_name=opinion.court.name,
                decision_date=opinion.decision_date,
                citation=opinion.citation,
                source_url=opinion.source_url,
                preview=chunk.text[:PREVIEW_CHARACTERS],
            )
            for chunk in chunks
        ],
    )
