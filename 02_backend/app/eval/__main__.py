"""The evaluation command (US-07-H, T-90; 03_documents/05 API Contract.md, section 18): run the
ten benchmark questions, the eight answer cases and the two sample contracts of cases.json
through the pipeline, store the run in app.evaluation_runs and write its dated Markdown report.

Run from 02_backend, with the database migrated and GENAI_API_KEY and GENAI_MODEL in .env:
    uv run python -m app.eval
    uv run python -m app.eval --out /some/folder

What a reader must know:
- It calls the live model about 160 to 200 times (each case is answered in two styles, Detailed
  and Simple, and an answer costs its draft, a second draft when a Simple one is outside its
  limits, and two or more checks per sentence; a contract about four batch calls, plus a re-ask
  for each clause that fails), so a run takes a few minutes. The calls wait their turn in this
  process's own pace (app/ai/pacing.py) with no wait ceiling; the API in another process has a
  pace of its own, so run it while nobody uses the app.
- The exit status: 0 when every gate passed (the retrieval benchmark, every answer case in both
  styles, a Simple average grade lower than the Detailed one, and every contract), 3 when the
  run completed but a gate failed, 1 when the run failed (logged, and the run stored as
  failed), 2 for a wrong command line (argparse's own).
- The report goes to 02_backend/data/evaluations/ by default, which git ignores; the run stores
  the same text, which the admin page shows.
- Stopped with Ctrl-C, the run is stored failed; killed by a signal, its row stays running.
"""

import argparse
import dataclasses
import json
import logging
from pathlib import Path

from app.ai.purdue_genai import client_from_settings
from app.core.db import SessionLocal
from app.eval.run import report_path, run_evaluation
from app.models.evaluation_run import EvaluationRun
from app.services.explanations import job_client

log = logging.getLogger(__name__)

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
BACKEND_DIR = Path(__file__).resolve().parents[2]
CASES_FILE = Path(__file__).with_name("cases.json")
FIXTURES_DIR = BACKEND_DIR / "tests/fixtures/contracts"
REPORTS_DIR = BACKEND_DIR / "data/evaluations"
# The exit statuses besides argparse's 2.
ALL_PASSED, RUN_FAILED, GATE_FAILED = 0, 1, 3


def main(argv: list[str] | None = None) -> int:
    """Run the evaluation and print its run, report and scores; return the exit status."""
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    args = build_parser().parse_args(argv)
    cases = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    # SessionLocal, client_from_settings, job_client and run_evaluation are looked up here, when
    # the command runs, so that a test can replace them.
    try:
        # The clients of a job: no wait ceiling, so a call waits its turn however long it takes.
        # The explanation client has the longer time limit a batch of ten needs.
        answer_client = dataclasses.replace(client_from_settings(), wait_ceiling=None)
        explain_client = job_client()
        with SessionLocal() as db:
            run = run_evaluation(
                db,
                answer_client=answer_client,
                explain_client=explain_client,
                cases=cases,
                fixtures_dir=FIXTURES_DIR,
                out_dir=args.out,
            )
    except Exception:
        # No key or model in .env, the database down, or the run failed (stored as failed).
        log.exception("The evaluation run failed")
        return RUN_FAILED
    print_summary(run, args.out)
    return ALL_PASSED if every_gate_passed(run) else GATE_FAILED


def build_parser() -> argparse.ArgumentParser:
    """The command-line options; see the module docstring for examples."""
    parser = argparse.ArgumentParser(
        prog="python -m app.eval",
        description="Run the evaluation suite through the pipeline, store the run and write "
        "its Markdown report.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=REPORTS_DIR,
        metavar="DIR",
        help="the folder the report is written to (default: %(default)s)",
    )
    return parser


def every_gate_passed(run: EvaluationRun) -> bool:
    """Whether the retrieval benchmark passed and so did every answer case in both styles, the
    Simple average grade is lower than the Detailed one, and every contract passed. A run
    without Simple results fails these gates: it did not measure them."""
    answer_cases = run.detail["answer_cases"]
    simple_scores = run.summary["answers"].get("simple")
    return (
        run.summary["retrieval"]["result"] == "pass"
        and all(case["status"] == "passed" for case in answer_cases)
        and all(simple_passed(case) for case in answer_cases)
        and simple_scores is not None
        and simple_scores["comparison"]["simple_is_lower"] is True
        and all(case["status"] == "passed" for case in run.detail["contract_cases"])
    )


def simple_passed(case: dict) -> bool:
    """Whether the case passed in the Simple style; a case without a Simple result did not."""
    return case.get("simple") is not None and case["simple"]["status"] == "passed"


def print_summary(run: EvaluationRun, out_dir: Path) -> None:
    """Print the run's id, where its report is and its scores."""
    summary = run.summary
    retrieval, answers, contracts = summary["retrieval"], summary["answers"], summary["contracts"]
    total = answers["total"]
    grade = answers["average_grade"]
    print(f"Evaluation run {run.id}: {run.status}")
    print(f"Report: {report_path(run, out_dir)}")
    print(
        f"Retrieval: {retrieval['passed']} of {retrieval['total']} found in the top "
        f"{retrieval['top_n']} ({retrieval['result']})"
    )
    print(f"Every sentence cited: {answers['all_sentences_cited']} of {total}")
    print(f"Within 200 words: {answers['within_200_words']} of {total}")
    print(f"Not flagged by the advice check: {answers['advice_not_flagged']} of {total}")
    print(
        f"Average Flesch-Kincaid grade: {'not measured' if grade is None else grade} "
        f"({answers['readability_status']}; the target is grade 8 to 10)"
    )
    simple = answers.get("simple")
    if simple is not None:
        print_simple_summary(simple, total)
    print(f"Contracts passed: {contracts['passed']} of {contracts['total']}")


def print_simple_summary(simple: dict, total: int) -> None:
    """Print the Simple style's counts and the two averages over the cases paired."""
    comparison = simple["comparison"]
    print(f"Simple, every sentence cited: {simple['all_sentences_cited']} of {total}")
    print(f"Simple, within {simple['max_words']} words: {simple['within_word_limit']} of {total}")
    print(
        f"Simple, within {simple['max_sentence_words']} words a sentence: "
        f"{simple['within_sentence_limit']} of {total}"
    )
    print(f"Simple, not flagged by the advice check: {simple['advice_not_flagged']} of {total}")
    if comparison["paired_cases"] == 0:
        print("No case passed in both styles.")
    else:
        print(
            f"Average grade over the {comparison['paired_cases']} cases that passed in both "
            f"styles: Detailed {comparison['detailed_average']}, "
            f"Simple {comparison['simple_average']}"
        )


if __name__ == "__main__":
    raise SystemExit(main())
