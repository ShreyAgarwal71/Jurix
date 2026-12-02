import {
  ADVICE,
  CASE_STATUS,
  DIRECTION,
  METRIC_LABELS,
  READABILITY,
  shortCommit,
  type AnswerCase,
  type AnswerScores,
  type BenchmarkResult,
  type ContractCase,
  type RetrievalScore,
  type RunDetail,
} from "@/lib/evaluation";
import { CheckedLine, RemovedList } from "../../components/validation-report";
import { StyleGrades } from "./style-grades";

// One stored evaluation run, opened from the list on page.tsx (US-07-H, T-90, acceptance
// criteria 60 to 64): the retrieval questions, the answer cases with what the checks kept and
// removed, the sample contracts, the comparison with the previous run and the stored Markdown
// report. Everything is read from the run as it was stored; nothing is run again.

export function RunDetailView({ detail }: { detail: RunDetail }) {
  const { run } = detail;
  const date = new Date(run.created_at).toLocaleString(undefined, { timeZoneName: "short" });
  return (
    <section aria-labelledby="run-detail" className="jx-stack">
      <h2 id="run-detail">
        Run of {date} at {shortCommit(run.git_commit)}
      </h2>
      {/* A failed run has no cases to show, so its error comes first. */}
      {detail.error && (
        <p className="jx-error-text">Error: {detail.error.message}</p>
      )}
      {detail.retrieval_cases.length > 0 && (
        <RetrievalSection cases={detail.retrieval_cases} score={run.retrieval} />
      )}
      {detail.answer_cases.length > 0 && (
        <section aria-labelledby="run-answers" className="jx-stack">
          <h3 id="run-answers">
            Answer cases
          </h3>
          <ReadabilityLine answers={run.answers} />
          <StyleGrades cases={detail.answer_cases} answers={run.answers} />
          {detail.answer_cases.map((answerCase) => (
            <AnswerCaseDetails key={answerCase.case_id} answerCase={answerCase} />
          ))}
          <p className="jx-small">{detail.case_treatment_notice}</p>
        </section>
      )}
      {detail.contract_cases.length > 0 && (
        <section aria-labelledby="run-contracts" className="jx-stack">
          <h3 id="run-contracts">
            Sample contracts
          </h3>
          {detail.contract_cases.map((contractCase) => (
            <ContractCaseDetails key={contractCase.case_id} contractCase={contractCase} />
          ))}
        </section>
      )}
      <ComparisonSection detail={detail} />
      {detail.report_markdown !== null && (
        <details className="jx-card">
          <summary className="jx-label cursor-pointer">Markdown report</summary>
          <pre className="jx-xs whitespace-pre-wrap">{detail.report_markdown}</pre>
        </details>
      )}
    </section>
  );
}

// Acceptance criterion 60: each question with its expected source, the rank found or "not
// found", and pass or fail, under the total. The total comes from the run's own score, so a
// different number of questions or another top N would show as it is.
function RetrievalSection({
  cases,
  score,
}: {
  cases: BenchmarkResult[];
  score: RetrievalScore | null;
}) {
  return (
    <section aria-labelledby="run-retrieval" className="jx-stack">
      <h3 id="run-retrieval">
        Retrieval
      </h3>
      {score && (
        <p className="jx-label">
          {score.result === "pass" ? "PASS" : "FAIL"}: {score.passed} of {score.total} found in
          the top {score.top_n}
        </p>
      )}
      <div className="overflow-x-auto">
        <div className="jx-table-wrap" role="region" tabIndex={0} aria-label="Retrieval results">
          <table className="jx-table">
          <thead>
            <tr>
              <th>Question</th>
              <th>Expected source</th>
              <th>Rank</th>
              <th>Source found</th>
              <th>Pass</th>
            </tr>
          </thead>
          <tbody>
            {cases.map((result) => (
              <tr key={result.id} className="align-top">
                <td>{result.question}</td>
                <td>{result.expected.join(" or ")}</td>
                <td>{result.found_rank ?? "not found"}</td>
                <td>{result.found_citation}</td>
                <td>{result.passed ? "PASS" : "FAIL"}</td>
              </tr>
            ))}
          </tbody>
        </table>
          </div>
      </div>
    </section>
  );
}

// Acceptance criterion 64: the run's average grade against the target of NFR-08, in words. A
// case with no kept sentences has no grade and is left out of the average, so the line under
// it says how many cases were measured.
function ReadabilityLine({ answers }: { answers: AnswerScores | null }) {
  if (!answers || answers.average_grade === null) {
    return (
      <p>
        Average Flesch-Kincaid grade against the target of grade 8 to 10 (NFR-08): not measured
      </p>
    );
  }
  return (
    <>
      <p>
        Average Flesch-Kincaid grade {answers.average_grade} against the target of grade 8 to 10
        (NFR-08): {READABILITY[answers.readability_status]}
      </p>
      <p className="jx-small">
        Measured in {answers.readability_measured_cases} of {answers.total} answer cases.
      </p>
    </>
  );
}

// Acceptance criterion 61: one answer case, closed until opened. Inside: its numbers, the kept
// sentences with their citation markers, what the checks removed and why (the answer page's
// own lines), and the answer text exactly as it was evaluated.
function AnswerCaseDetails({ answerCase }: { answerCase: AnswerCase }) {
  const { answer, readability } = answerCase;
  return (
    <details className="jx-card">
      <summary className="jx-label cursor-pointer">{answerCase.label}</summary>
      <div className="jx-stack-sm jx-small">
        <p>Status: {CASE_STATUS[answerCase.status]}</p>
        <p>Words: {answerCase.word_count ?? "not counted"}</p>
        <p>Every kept sentence cited: {answerCase.every_sentence_cited ? "yes" : "no"}</p>
        <p>Within 200 words: {answerCase.within_200_words ? "yes" : "no"}</p>
        <p>Advice check: {ADVICE[answerCase.advice_check]}</p>
        <p>
          {readability.grade === null
            ? "Flesch-Kincaid grade: not measured"
            : `Flesch-Kincaid grade ${readability.grade} (${READABILITY[readability.status]})`}
        </p>
        {answerCase.error && (
          <p className="jx-error-text">Error: {answerCase.error.message}</p>
        )}
        {answer?.status === "insufficient_support" && <p>{answer.message}</p>}
        {answer && answer.sentences.length > 0 && (
          <p>
            {answer.sentences.map((sentence) => (
              <span key={sentence.sentence_id}>
                {sentence.text}
                {sentence.citations.map((citation) => (
                  <sup key={citation.citation_number}>[{citation.citation_number}]</sup>
                ))}{" "}
              </span>
            ))}
          </p>
        )}
        {/* A failed case has no answer and so no report: the "Checked" line would wrongly
            call it an answer from the earlier single check. */}
        {answer && (
          <>
            <CheckedLine report={answer.validation_report} version={answer.validation_version} />
            <RemovedList report={answer.validation_report} />
          </>
        )}
        {answerCase.answer_text !== null && (
          <details>
            <summary className="cursor-pointer">Answer text as evaluated</summary>
            <p>{answerCase.answer_text}</p>
          </details>
        )}
      </div>
    </details>
  );
}

// One sample contract, closed until opened: how many of its clauses were explained, stayed
// within 60 words and were not flagged, then the same for each clause.
function ContractCaseDetails({ contractCase }: { contractCase: ContractCase }) {
  const total = contractCase.total_clauses;
  return (
    <details className="jx-card">
      <summary className="jx-label cursor-pointer">{contractCase.label}</summary>
      <div className="jx-stack-sm jx-small">
        <p>Status: {CASE_STATUS[contractCase.status]}</p>
        <p>
          Clauses explained: {contractCase.explained_clauses} of {total}
        </p>
        <p>
          Within 60 words: {contractCase.within_60_words} of {total}
        </p>
        <p>
          Not flagged by the advice check: {contractCase.advice_not_flagged} of {total}
        </p>
        {contractCase.error && (
          <p className="jx-error-text">Error: {contractCase.error.message}</p>
        )}
        <div className="overflow-x-auto">
          <div className="jx-table-wrap" role="region" tabIndex={0} aria-label={`${contractCase.label}: clause results`}>
            <table className="jx-table">
            <thead>
              <tr>
                <th>Clause</th>
                <th>Explanation</th>
                <th>Words</th>
                <th>Advice check</th>
              </tr>
            </thead>
            <tbody>
              {contractCase.clauses.map((clause) => (
                <tr key={clause.position} className="align-top">
                  <td>{clause.position}</td>
                  <td>
                    {clause.explanation === null ? "not explained" : "explained"}
                  </td>
                  <td>{clause.word_count ?? "—"}</td>
                  <td>{ADVICE[clause.advice_check]}</td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </div>
      </div>
    </details>
  );
}

// Acceptance criterion 62: each score against the previous completed run, with "Regression"
// where one dropped. Without a comparable run, a sentence says why there is no table.
function ComparisonSection({ detail }: { detail: RunDetail }) {
  const { comparison } = detail;
  return (
    <section aria-labelledby="run-comparison" className="jx-stack">
      <h3 id="run-comparison">
        Compared with the previous run
      </h3>
      {comparison ? (
        <div className="overflow-x-auto">
          <div className="jx-table-wrap" role="region" tabIndex={0} aria-label="Comparison with the previous run">
            <table className="jx-table">
            <thead>
              <tr>
                <th>Score</th>
                <th>Previous</th>
                <th>New</th>
                <th>Change</th>
              </tr>
            </thead>
            <tbody>
              {comparison.metrics.map((metric) => (
                <tr key={metric.name} className="align-top">
                  <td>{METRIC_LABELS[metric.name]}</td>
                  <td>{metric.previous ?? "—"}</td>
                  <td>{metric.current ?? "—"}</td>
                  <td>
                    {DIRECTION[metric.direction]}
                    {metric.regression && (
                      <strong className="jx-error-text">Regression</strong>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </div>
      ) : (
        <p>
          {detail.comparison_reason === "suite_changed"
            ? "The previous run used a different suite"
            : "No comparable previous run"}
        </p>
      )}
    </section>
  );
}
