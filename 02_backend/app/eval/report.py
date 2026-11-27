"""The Markdown report of an evaluation run (US-07-H, T-90): what `python -m app.eval` writes to
its dated file and stores with the run, and what the admin page shows as the Markdown report.

It holds the run's commit and suite, the retrieval benchmark question by question, each answer
case with its kept sentences and their citation numbers and the removed sentences with the
reason for each, each contract with its clauses, and the scores. As the contract asks (section
18), nothing else: no key, no provider diagnostics, no user's content (the cases are written
fixtures), only the evaluated answer text and the decisions of the checks.
"""

from datetime import UTC

from app.models.evaluation_run import EvaluationRun

# The words the report prints for the stored values, the same words as the admin page.
YES_NO = {True: "yes", False: "no"}
ADVICE = {"not_flagged": "not flagged", "flagged": "flagged", "unavailable": "not checked"}
READABILITY = {
    "within_target": "within target",
    "above_target": "above target",
    "below_target": "below target",
    "unavailable": "not measured",
}


def render_report(run: EvaluationRun, summary: dict, detail: dict) -> str:
    """The whole report of `run`, from the summary and the detail the run stores."""
    lines = header(run)
    lines += retrieval_section(summary["retrieval"], detail["retrieval_cases"])
    # A run stored before T-140 answered in one style and has no Simple scores: its report is
    # written exactly as it was then.
    with_simple = summary["answers"].get("simple") is not None
    lines += answers_section(detail["answer_cases"], with_simple)
    lines += contracts_section(detail["contract_cases"])
    lines += scores_section(summary)
    return "\n".join(lines) + "\n"


def header(run: EvaluationRun) -> list[str]:
    """The title with the run's date in UTC, then its id, commit and suite."""
    started = run.created_at.astimezone(UTC)
    commit = run.git_commit or "unknown"
    if run.working_tree_dirty:
        commit += " (uncommitted changes)"
    return [
        f"# Evaluation, {started:%Y-%m-%d}",
        "",
        f"- Run: {run.id}",
        f"- Started: {started:%Y-%m-%d %H:%M:%S} UTC",
        f"- Commit: {commit}",
        f"- Suite: {run.suite_version}",
        "",
    ]


def retrieval_section(score: dict, cases: list[dict]) -> list[str]:
    """The benchmark's total, then one row per question: where a known source ranked."""
    lines = [
        "## Retrieval",
        "",
        (
            f"{score['passed']} of {score['total']} questions found a known source in the top "
            f"{score['top_n']}: {score['result'].upper()} (at least {score['required']} needed)."
        ),
        "",
        "| Question | Asked | Expected | Rank | Found | Result |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for case in cases:
        rank = case["found_rank"] if case["found_rank"] is not None else "not found"
        lines.append(
            table_row(
                [
                    case["id"],
                    case["question"],
                    ", ".join(case["expected"]),
                    rank,
                    case["found_citation"] or "",
                    "pass" if case["passed"] else "fail",
                ]
            )
        )
    return [*lines, ""]


def answers_section(cases: list[dict], with_simple: bool) -> list[str]:
    """One row per answer case, then each case's sentences. `with_simple` adds the Simple
    style's three columns and each case's "Simple style:" block (T-140)."""
    columns = (
        "| Case | Status | Words | Every sentence cited | Within 200 words | Advice check | Grade |"
    )
    rule = "| --- | --- | --- | --- | --- | --- | --- |"
    if with_simple:
        columns += " Simple words | Simple longest sentence | Simple grade |"
        rule += " --- | --- | --- |"
    lines = ["## Answers", "", columns, rule]
    for case in cases:
        cells = [
            case["label"],
            case["status"],
            blank_if_none(case["word_count"]),
            YES_NO[case["every_sentence_cited"]],
            YES_NO[case["within_200_words"]],
            ADVICE[case["advice_check"]],
            grade_text(case["readability"]),
        ]
        if with_simple:
            simple = case["simple"]
            cells += [
                blank_if_none(simple["word_count"]),
                blank_if_none(simple["longest_sentence_words"]),
                grade_text(simple["readability"]),
            ]
        lines.append(table_row(cells))
    lines.append("")
    for case in cases:
        lines += [f"### {case['label']}", ""]
        lines += answer_case_body(case)
        if with_simple:
            lines += ["Simple style:", ""]
            lines += answer_case_body(case["simple"])
    return lines


def blank_if_none(value: object) -> object:
    """A table cell's value, or an empty cell for a case that could not be evaluated."""
    return "" if value is None else value


def answer_case_body(result: dict) -> list[str]:
    """One answer case in one style (the case itself for Detailed, its `simple` for Simple): its
    safe error, or its kept sentences with their citation numbers and sources, then the
    sentences the checks removed with the reason for each."""
    lines = []
    if result["error"] is not None:
        error = result["error"]
        return [f"Not evaluated: {error['message']} ({error['code']})", ""]
    answer = result["answer"]
    if answer["sentences"]:
        lines += ["Kept sentences:", ""]
        sources = {}  # citation number -> the source's citation
        for number, sentence in enumerate(answer["sentences"], start=1):
            markers = "".join(
                f"[{citation['citation_number']}]" for citation in sentence["citations"]
            )
            lines.append(f"{number}. {one_line(sentence['text'])} {markers}")
            for citation in sentence["citations"]:
                sources[citation["citation_number"]] = citation["citation"]
        listed = "; ".join(f"[{number}] {sources[number]}" for number in sorted(sources))
        lines += ["", f"Sources: {listed}", ""]
    else:
        lines += [answer["message"], ""]
    removed = answer["validation_report"]["removed_sentences"]
    if removed:
        lines += ["Removed sentences:", ""]
        for sentence in removed:
            lines.append(f"- {one_line(sentence['text'])}")
            for reason in sentence["reasons"]:
                note = f"  Removed: {reason['message']}"
                if reason["unstated"]:  # the second check's own words: the parts not stated
                    note += f" Not stated by the sources: {'; '.join(reason['unstated'])}."
                lines.append(note)
        lines.append("")
    return lines


def contracts_section(cases: list[dict]) -> list[str]:
    """One row per contract, then each contract's clauses."""
    lines = [
        "## Contracts",
        "",
        "| Contract | Clauses | Explained | Within 60 words | Not flagged | Status |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for case in cases:
        lines.append(
            table_row(
                [
                    case["label"],
                    case["total_clauses"],
                    case["explained_clauses"],
                    case["within_60_words"],
                    case["advice_not_flagged"],
                    case["status"],
                ]
            )
        )
    lines.append("")
    for case in cases:
        lines += [f"### {case['label']}", ""]
        if case["error"] is not None:
            lines += [f"Stopped: {case['error']['message']} ({case['error']['code']})", ""]
        lines += ["| Clause | Words | Advice check |", "| --- | --- | --- |"]
        for clause in case["clauses"]:
            words = "not explained" if clause["word_count"] is None else clause["word_count"]
            lines.append(table_row([clause["position"], words, ADVICE[clause["advice_check"]]]))
        lines.append("")
    return lines


def scores_section(summary: dict) -> list[str]:
    """The run's scores, each count out of its fixed total."""
    retrieval, answers, contracts = summary["retrieval"], summary["answers"], summary["contracts"]
    total = answers["total"]
    grade = answers["average_grade"]
    readability = "not measured"
    if grade is not None:
        readability = (
            f"{grade} over {answers['readability_measured_cases']} of {total} cases, "
            f"{READABILITY[answers['readability_status']]} (grade 8 to 10, NFR-08)"
        )
    return [
        "## Scores",
        "",
        (
            f"- Retrieval: {retrieval['passed']} of {retrieval['total']} found in the top "
            f"{retrieval['top_n']} ({retrieval['result'].upper()})"
        ),
        f"- Answers with every sentence cited: {answers['all_sentences_cited']} of {total}",
        f"- Answers within 200 words: {answers['within_200_words']} of {total}",
        f"- Answers not flagged by the advice check: {answers['advice_not_flagged']} of {total}",
        f"- Average Flesch-Kincaid grade: {readability}",
        *simple_scores_lines(answers.get("simple"), total),
        f"- Contracts passed: {contracts['passed']} of {contracts['total']}",
    ]


def simple_scores_lines(simple: dict | None, total: int) -> list[str]:
    """The Simple style's scores and the two averages over the paired cases; nothing for a run
    stored before T-140. The limits are the ones the run measured against."""
    if simple is None:
        return []
    comparison = simple["comparison"]
    if comparison["paired_cases"] == 0:
        paired = "- No case passed in both styles."
    else:
        paired = (
            f"- Average grade over the {comparison['paired_cases']} cases that passed in both "
            f"styles: Detailed {comparison['detailed_average']}, Simple "
            f"{comparison['simple_average']}. Simple lower: "
            f"{YES_NO[comparison['simple_is_lower']]}"
        )
    return [
        f"- Simple answers with every sentence cited: {simple['all_sentences_cited']} of {total}",
        (
            f"- Simple answers within {simple['max_words']} words: "
            f"{simple['within_word_limit']} of {total}"
        ),
        (
            f"- Simple answers within {simple['max_sentence_words']} words a sentence: "
            f"{simple['within_sentence_limit']} of {total}"
        ),
        (
            f"- Simple answers not flagged by the advice check: "
            f"{simple['advice_not_flagged']} of {total}"
        ),
        paired,
    ]


def grade_text(readability: dict) -> str:
    """An answer's grade with its words, as "15.5 (above target)", or "not measured"."""
    if readability["grade"] is None:
        return "not measured"
    return f"{readability['grade']} ({READABILITY[readability['status']]})"


def table_row(cells: list[object]) -> str:
    """One row of a Markdown table: each cell on one line, with its pipes escaped."""
    return "| " + " | ".join(one_line(str(cell)).replace("|", "\\|") for cell in cells) + " |"


def one_line(text: str) -> str:
    """The text with its line breaks and runs of spaces collapsed into single spaces."""
    return " ".join(text.split())
