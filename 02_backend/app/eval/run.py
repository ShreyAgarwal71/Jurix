"""The evaluation run (US-07-H, T-90; 03_documents/05 API Contract.md, section 18): the retrieval
benchmark, the answer cases and the sample contracts of the suite through the pipeline, stored as
one row of app.evaluation_runs with its Markdown report.

How it runs (run_evaluation): a running row is stored first, with the commit it runs on. Then the
ten benchmark questions (app/retrieval/benchmark.py); then each answer case as a user's request
runs: a live search for its description and facts, the draft and the checks of every sentence
(app/services/generation.py); then each contract's clauses, explained ten per model call with the
checks of the explanation job (app/services/explanations.py). The scores, the evidence of every
case and the report are stored in one commit, and the row ends completed, or failed.

What a reader must know:
- A case's model error ends that case, not the run: the case fails with the safe error the API
  would answer (the code's message in ERROR_MESSAGES, never the exception's text) and counts as
  a failure in the scores, whose denominators stay the suite's 10, 8 and 2. Anything else that
  goes wrong (the benchmark, the database, writing the report, Ctrl-C) fails the whole run with
  internal_error, and the error is raised again for the command to report.
- The row is committed as running before any work and completed in one commit with everything,
  so a half-written run never reads completed. A process killed by a signal leaves its row
  running: nothing marks it failed later (README, "Evaluation").
- No transaction stays open during the model calls: each answer case commits after its search,
  as generate_answer does, so a call waiting for the shared pace holds no database connection.
- The clients and the search are parameters, so the tests pass fakes. Nothing the model wrote is
  logged; the report holds the evaluated answers, which is its purpose.
- A case's stored answer is generation's answer (its sentences, word count and validation
  report), not the whole response of POST /research/generate: an evaluated case has no query,
  retrieval or answer row of its own, so it has none of their ids.
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean

from sqlalchemy.orm import Session

from app.ai.client import AiClient, ModelTimeoutError, ModelUnavailableError
from app.core.config import REPO_ROOT
from app.core.errors import ERROR_MESSAGES
from app.eval import git_info
from app.eval.readability import flesch_kincaid_grade, readability_status
from app.eval.report import render_report
from app.models.case_law_chunk import SOURCE_TYPE as CASE_LAW
from app.models.clause import Clause
from app.models.evaluation_run import EvaluationRun
from app.models.research_query import ResearchQuery
from app.retrieval.benchmark import run_benchmark
from app.schemas.operations import JobError
from app.schemas.retrieval_benchmark import BenchmarkReport
from app.services import clause_explanation, generation
from app.services.advice_check import check_text
from app.services.answers import NO_SUPPORT_MESSAGE
from app.services.clause_explanation import batches
from app.services.clause_splitting import split_clauses
from app.services.documents import normalize_document_text
from app.services.explanations import explain_clause_batch
from app.services.generation import (
    GenerationOutputError,
    MalformedReplyError,
    NoVerdictError,
    Passage,
    draft_answer,
    finish_answer,
    word_count,
)
from app.services.retrieval import search, search_text

log = logging.getLogger(__name__)

READABILITY_FORMULA = "Flesch-Kincaid"
# Whether each error a case can end with is worth trying again: as error_response in
# app/core/errors.py decides by the HTTP status the API answers for the code (502, 503 and 504
# are; 409 and 500 are not).
RETRYABLE = {
    "model_unavailable": True,  # 503
    "generation_timeout": True,  # 504
    "generation_invalid_output": True,  # 502
    "validation_unavailable": True,  # 503
    "explanation_timeout": True,  # 504
    "explanation_invalid_output": True,  # 502
    "no_retrieval_results": False,  # 409
    "internal_error": False,  # 500
}

# What the run is given to search with: (db, text, jurisdiction) -> the passages, best first.
PassageSearch = Callable[[Session, str, str], list[Passage]]


def search_passages(db: Session, text: str, jurisdiction: str) -> list[Passage]:
    """Live retrieval for an answer case, the search POST /research/retrieve runs (search in
    app/services/retrieval.py): one Passage per hit, best first, as a stored hit reads."""
    passages = []
    for hit in search(db, text, jurisdiction):
        row = hit.candidate.row
        passages.append(
            Passage(
                source_id=hit.candidate.source_id,
                source_type="case" if row.source_type == CASE_LAW else "statute",
                citation=row.citation,
                title=row.title,
                excerpt=row.text,
            )
        )
    return passages


def run_evaluation(
    db: Session,
    *,
    answer_client: AiClient,
    explain_client: AiClient,
    cases: dict,
    fixtures_dir: Path,
    out_dir: Path,
    search_passages: PassageSearch = search_passages,
    benchmark: Callable[[Session], BenchmarkReport] = run_benchmark,
) -> EvaluationRun:
    """Run the suite `cases` (app/eval/cases.json's shape), store the run and write its report
    to `out_dir`; return the run, completed. On a failure the run is stored failed and the error
    raised again. `fixtures_dir` holds the contracts the suite names.
    """
    current = git_info.describe(REPO_ROOT)
    run = EvaluationRun(
        status="running",
        git_commit=current.commit,
        working_tree_dirty=current.dirty,
        suite_version=cases["suite_version"],
    )
    db.add(run)
    db.commit()  # the running row is there before any work
    log.info("Evaluation run %s started on commit %s", run.id, current.commit or "unknown")
    # BaseException, not Exception: a run stopped with Ctrl-C must not stay "running" forever
    # (as run_ingestion in app/ingestion/statutes/ingest.py). Nothing is swallowed.
    try:
        benchmark_report = benchmark(db)
        retrieval = {
            "passed": benchmark_report.passed_count,
            "total": benchmark_report.total,
            "required": benchmark_report.required,
            "top_n": benchmark_report.top_n,
            "result": "pass" if benchmark_report.passed else "fail",
        }
        answer_cases = [
            evaluate_answer_case(db, case, answer_client, search_passages)
            for case in cases["answer_cases"]
        ]
        contract_cases = [
            evaluate_contract_case(case, fixtures_dir, explain_client)
            for case in cases["contract_cases"]
        ]
        summary = {
            "retrieval": retrieval,
            "answers": answer_scores(answer_cases),
            "contracts": {
                "passed": sum(case["status"] == "passed" for case in contract_cases),
                "total": len(contract_cases),
            },
        }
        detail = {
            "retrieval_cases": [
                result.model_dump(mode="json") for result in benchmark_report.results
            ],
            "answer_cases": answer_cases,
            "contract_cases": contract_cases,
        }
        markdown = render_report(run, summary, detail)
        # Written before the row completes, so that a report that cannot be written fails the run.
        out_dir.mkdir(parents=True, exist_ok=True)
        report_path(run, out_dir).write_text(markdown, encoding="utf-8")
        run.status = "completed"
        run.completed_at = datetime.now(UTC)
        run.summary = summary
        run.detail = detail
        run.report_markdown = markdown
        db.commit()
    except BaseException:
        # The rollback comes first: after a failed statement the session refuses every other one
        # until it is rolled back.
        db.rollback()
        run.status = "failed"
        run.completed_at = datetime.now(UTC)
        run.summary = None
        run.detail = None
        run.error = safe_error("internal_error")
        db.commit()
        raise
    log.info("Evaluation run %s completed", run.id)
    return run


def report_path(run: EvaluationRun, out_dir: Path) -> Path:
    """The report's file: evaluation-<the run's UTC date>-<8 characters of its id>.md, so that
    two runs of one day get two files."""
    return out_dir / f"evaluation-{run.created_at.astimezone(UTC):%Y-%m-%d}-{run.id[5:13]}.md"


# --- An answer case ------------------------------------------------------------------------------


def evaluate_answer_case(
    db: Session, case: dict, client: AiClient, search_passages: PassageSearch
) -> dict:
    """One answer case as a user's request runs: a search with the case's description and facts,
    then the draft and its checks, the same model judging (finish_answer). Returns the case's
    entry of the run's detail, an AnswerCase of app/schemas/evaluation.py as a dict.
    """
    # A research request in memory only, never added to the session: search_text reads it.
    query = ResearchQuery(
        description=case["description"],
        confirmed_facts=[{"text": fact} for fact in case["facts"]],
    )
    passages = search_passages(db, search_text(query), case["jurisdiction"])
    # The reads are done: ending the transaction gives the connection back to the pool during
    # the model calls that follow (as generate_answer in app/services/answers.py).
    db.commit()
    if not passages:
        return failed_answer_case(case, "no_retrieval_results")  # nothing to answer from
    # The errors are mapped as answer_sentences in app/services/answers.py maps them.
    try:
        draft = draft_answer(client, case["facts"], passages)
    except ModelUnavailableError:
        return failed_answer_case(case, "model_unavailable")
    except ModelTimeoutError:
        return failed_answer_case(case, "generation_timeout")
    except GenerationOutputError:
        return failed_answer_case(case, "generation_invalid_output")
    try:
        finished = finish_answer(draft, passages, client)
    except (ModelUnavailableError, ModelTimeoutError, NoVerdictError):
        return failed_answer_case(case, "validation_unavailable")
    kept = finished.sentences
    texts = [sentence.text for sentence in kept]
    answer_text = " ".join(texts) if kept else None
    words = word_count(texts)
    # An answer without sentences passes no gate: nothing in it is cited, short or clean.
    every_sentence_cited = bool(kept) and all(sentence.citations for sentence in kept)
    within_200_words = bool(kept) and words <= generation.MAX_WORDS
    if not kept:
        advice_check = "unavailable"
    elif check_text(answer_text):
        advice_check = "flagged"
    else:
        advice_check = "not_flagged"
    grade = flesch_kincaid_grade(texts)
    passed = every_sentence_cited and within_200_words and advice_check == "not_flagged"
    return {
        "case_id": case["case_id"],
        "label": case["label"],
        "status": "passed" if passed else "failed",
        "error": None,
        "answer": {
            "status": "answered" if kept else "insufficient_support",
            "sentences": [sentence.model_dump(mode="json") for sentence in kept],
            "word_count": words,
            "validation_version": generation.VALIDATION_VERSION,
            "validation_report": finished.report.model_dump(mode="json"),
            # As a generation response: "not_flagged" or null, never "flagged".
            "advice_check": "not_flagged" if advice_check == "not_flagged" else None,
            "message": None if kept else NO_SUPPORT_MESSAGE,
        },
        "word_count": words,
        "every_sentence_cited": every_sentence_cited,
        "within_200_words": within_200_words,
        "advice_check": advice_check,
        "readability": {
            "formula": READABILITY_FORMULA,
            "grade": grade,
            "status": readability_status(grade),
        },
        "answer_text": answer_text,
    }


def failed_answer_case(case: dict, code: str) -> dict:
    """The entry of an answer case that could not be evaluated: the safe error of `code`, no
    answer, every gate unmet and no grade."""
    log.warning("Answer case %s failed: %s", case["case_id"], code)
    return {
        "case_id": case["case_id"],
        "label": case["label"],
        "status": "failed",
        "error": safe_error(code),
        "answer": None,
        "word_count": None,
        "every_sentence_cited": False,
        "within_200_words": False,
        "advice_check": "unavailable",
        "readability": {"formula": READABILITY_FORMULA, "grade": None, "status": "unavailable"},
        "answer_text": None,
    }


def answer_scores(cases: list[dict]) -> dict:
    """The answers' part of the summary: each gate's count out of every case, and the average
    grade of the cases that have one (an answer without sentences has none)."""
    grades = [
        case["readability"]["grade"] for case in cases if case["readability"]["grade"] is not None
    ]
    average = round(mean(grades), 1) if grades else None
    return {
        "total": len(cases),
        "all_sentences_cited": sum(case["every_sentence_cited"] for case in cases),
        "within_200_words": sum(case["within_200_words"] for case in cases),
        "advice_not_flagged": sum(case["advice_check"] == "not_flagged" for case in cases),
        "readability_formula": READABILITY_FORMULA,
        "average_grade": average,
        "readability_measured_cases": len(grades),
        "readability_target": {"min": 8, "max": 10},  # NFR-08
        "readability_status": readability_status(average),
    }


# --- A contract case -----------------------------------------------------------------------------


def evaluate_contract_case(case: dict, fixtures_dir: Path, client: AiClient) -> dict:
    """One sample contract: split into clauses as a pasted document is, then explained ten
    clauses per model call with the explanation job's checks (explain_clause_batch). A model
    error ends the case there, the clauses left unexplained. Returns the case's entry of the
    run's detail, a ContractCase of app/schemas/evaluation.py as a dict.
    """
    case_id = case["case_id"]
    text = normalize_document_text((fixtures_dir / case["file"]).read_text(encoding="utf-8"))
    # Clause rows in memory only, never added to the session. The id is given here because the
    # model's default makes one only when a row is flushed, and the batch maps replies to ids.
    clauses = [
        Clause(
            id=f"{case_id}-{part.position}",
            document_id=case_id,
            position=part.position,
            heading=part.heading,
            text=part.text,
            start_char=part.start_char,
            end_char=part.end_char,
        )
        for part in split_clauses(text)
    ]
    explained: dict[str, str] = {}  # the accepted explanations, by clause id
    problems: dict[str, str] = {}  # "missing", "too_long" or "flagged", by clause id
    error = None
    for batch in batches(clauses):
        # The codes the explanation job fails with (explain_work and run_job).
        try:
            accepted, failures = explain_clause_batch(client, batch)
        except MalformedReplyError:  # the batch's reply could not be read, twice
            error = "explanation_invalid_output"
            break
        except ModelTimeoutError:
            error = "explanation_timeout"
            break
        except ModelUnavailableError:
            error = "model_unavailable"
            break
        explained.update(accepted)
        problems.update(failures)
    if error is not None:
        log.warning("Contract case %s stopped: %s", case_id, error)
    entries = []
    for clause in clauses:
        explanation = explained.get(clause.id)
        if explanation is not None:
            advice_check = "not_flagged"  # explain_clause_batch accepts only unflagged ones
        elif problems.get(clause.id) == "flagged":
            advice_check = "flagged"
        else:
            advice_check = "unavailable"  # nothing was accepted to check
        entries.append(
            {
                "position": clause.position,
                "text": clause.text,
                "explanation": explanation,
                "word_count": None if explanation is None else word_count([explanation]),
                "advice_check": advice_check,
            }
        )
    total = len(entries)
    explained_count = sum(entry["explanation"] is not None for entry in entries)
    within = sum(
        entry["word_count"] is not None and entry["word_count"] <= clause_explanation.MAX_WORDS
        for entry in entries
    )
    not_flagged = sum(entry["advice_check"] == "not_flagged" for entry in entries)
    passed = explained_count == within == not_flagged == total
    return {
        "case_id": case_id,
        "label": case["label"],
        "status": "passed" if passed else "failed",
        "error": None if error is None else safe_error(error),
        "total_clauses": total,
        "explained_clauses": explained_count,
        "within_60_words": within,
        "advice_not_flagged": not_flagged,
        "clauses": entries,
    }


def safe_error(code: str) -> dict:
    """The safe error object of `code`, as a failed job stores it: the code's own message in
    ERROR_MESSAGES, never an exception's text."""
    return JobError(code=code, message=ERROR_MESSAGES[code], retryable=RETRYABLE[code]).model_dump()
