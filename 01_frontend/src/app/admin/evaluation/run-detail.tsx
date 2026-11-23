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
    <section aria-labelledby="run-detail" className="space-y-6 border-t pt-6">
      <h2 id="run-detail" className="text-2xl font-bold">
        Run of {date} at {shortCommit(run.git_commit)}
      </h2>
      {/* A failed run has no cases to show, so its error comes first. */}
      {detail.error && (
        <p className="text-red-700 dark:text-red-300">Error: {detail.error.message}</p>
      )}
      {detail.retrieval_cases.length > 0 && (
        <RetrievalSection cases={detail.retrieval_cases} score={run.retrieval} />
      )}
      {detail.answer_cases.length > 0 && (
        <section aria-labelledby="run-answers" className="space-y-3">
          <h3 id="run-answers" className="text-xl font-semibold">
            Answer cases
          </h3>
          <ReadabilityLine answers={run.answers} />
          <StyleGrades cases={detail.answer_cases} answers={run.answers} />
          {detail.answer_cases.map((answerCase) => (
            <AnswerCaseDetails key={answerCase.case_id} answerCase={answerCase} />
          ))}
          <p className="text-sm">{detail.case_treatment_notice}</p>
        </section>
      )}
      {detail.contract_cases.length > 0 && (
        <section aria-labelledby="run-contracts" className="space-y-3">
          <h3 id="run-contracts" className="text-xl font-semibold">
            Sample contracts
          </h3>
          {detail.contract_cases.map((contractCase) => (
            <ContractCaseDetails key={contractCase.case_id} contractCase={contractCase} />
          ))}
        </section>
      )}
      <ComparisonSection detail={detail} />
      {detail.report_markdown !== null && (
        <details className="rounded-lg border p-3">
          <summary className="cursor-pointer font-semibold">Markdown report</summary>
          <pre className="whitespace-pre-wrap text-xs">{detail.report_markdown}</pre>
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
    <section aria-labelledby="run-retrieval" className="space-y-3">
      <h3 id="run-retrieval" className="text-xl font-semibold">
        Retrieval
      </h3>
      {score && (
        <p className="font-semibold">
          {score.result === "pass" ? "PASS" : "FAIL"}: {score.passed} of {score.total} found in
          the top {score.top_n}
        </p>
      )}
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b">
              <th className="py-1 pr-3">Question</th>
              <th className="py-1 pr-3">Expected source</th>
              <th className="py-1 pr-3">Rank</th>
              <th className="py-1 pr-3">Source found</th>
              <th className="py-1">Pass</th>
            </tr>
          </thead>
          <tbody>
            {cases.map((result) => (
              <tr key={result.id} className="border-b align-top last:border-0">
                <td className="py-2 pr-3">{result.question}</td>
                <td className="py-2 pr-3">{result.expected.join(" or ")}</td>
                <td className="py-2 pr-3">{result.found_rank ?? "not found"}</td>
                <td className="py-2 pr-3">{result.found_citation}</td>
                <td className="py-2 font-semibold">{result.passed ? "PASS" : "FAIL"}</td>
              </tr>
            ))}
          </tbody>
        </table>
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
      <p className="text-sm">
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
    <details className="rounded-lg border p-3">
      <summary className="cursor-pointer font-semibold">{answerCase.label}</summary>
      <div className="mt-2 space-y-2 text-sm">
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
          <p className="text-red-700 dark:text-red-300">Error: {answerCase.error.message}</p>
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
            <p className="mt-1">{answerCase.answer_text}</p>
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
    <details className="rounded-lg border p-3">
      <summary className="cursor-pointer font-semibold">{contractCase.label}</summary>
      <div className="mt-2 space-y-2 text-sm">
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
          <p className="text-red-700 dark:text-red-300">Error: {contractCase.error.message}</p>
        )}
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b">
                <th className="py-1 pr-3">Clause</th>
                <th className="py-1 pr-3">Explanation</th>
                <th className="py-1 pr-3">Words</th>
                <th className="py-1">Advice check</th>
              </tr>
            </thead>
            <tbody>
              {contractCase.clauses.map((clause) => (
                <tr key={clause.position} className="border-b align-top last:border-0">
                  <td className="py-2 pr-3">{clause.position}</td>
                  <td className="py-2 pr-3">
                    {clause.explanation === null ? "not explained" : "explained"}
                  </td>
                  <td className="py-2 pr-3">{clause.word_count ?? "—"}</td>
                  <td className="py-2">{ADVICE[clause.advice_check]}</td>
                </tr>
              ))}
            </tbody>
          </table>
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
    <section aria-labelledby="run-comparison" className="space-y-3">
      <h3 id="run-comparison" className="text-xl font-semibold">
        Compared with the previous run
      </h3>
      {comparison ? (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b">
                <th className="py-1 pr-3">Score</th>
                <th className="py-1 pr-3">Previous</th>
                <th className="py-1 pr-3">New</th>
                <th className="py-1">Change</th>
              </tr>
            </thead>
            <tbody>
              {comparison.metrics.map((metric) => (
                <tr key={metric.name} className="border-b align-top last:border-0">
                  <td className="py-2 pr-3">{METRIC_LABELS[metric.name]}</td>
                  <td className="py-2 pr-3">{metric.previous ?? "—"}</td>
                  <td className="py-2 pr-3">{metric.current ?? "—"}</td>
                  <td className="py-2">
                    {DIRECTION[metric.direction]}
                    {metric.regression && (
                      <strong className="ml-2 text-red-700 dark:text-red-300">Regression</strong>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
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
