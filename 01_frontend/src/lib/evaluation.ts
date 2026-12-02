import type {
  ValidationReport,
  ValidationVersion,
} from "@/app/components/validation-report";

// The stored evaluation runs of the command `python -m app.eval` (US-07-H, T-90): the types of
// GET /admin/evaluation and GET /admin/evaluation/{run_id}, the words the pages print instead
// of the API's values, and the sentence that says how a run's commit relates to the app's.
// The shapes are in 03_documents/05 API Contract.md, section 18; the types mirror
// 02_backend/app/schemas/evaluation.py.

export type RunStatus = "running" | "completed" | "failed";
export type CaseStatus = "passed" | "failed";
export type AdviceCheck = "not_flagged" | "flagged" | "unavailable";
export type ReadabilityStatus = "within_target" | "above_target" | "below_target" | "unavailable";
export type Direction = "improved" | "unchanged" | "dropped" | "unavailable";
export type MetricName =
  | "retrieval_passed"
  | "all_sentences_cited"
  | "within_200_words"
  | "advice_not_flagged"
  | "contracts_passed"
  | "average_readability";

// The safe error of a failed run or case, the same object as the error of the API's error
// envelope. Its message is the server's fixed text for the code, never a model's own words.
export type JobError = {
  code: string;
  message: string;
  retryable: boolean;
  details: unknown[];
};

// How many benchmark questions found a known relevant source in the top top_n results, and
// whether that reached the required count.
export type RetrievalScore = {
  passed: number;
  total: number; // 10
  required: number; // 8
  top_n: number; // 5
  result: "pass" | "fail";
};

// Of the total answer cases, how many had every sentence cited, stayed within 200 words and
// were not flagged by the advice check, and the average grade of the cases that had sentences
// to measure (null when none had).
export type AnswerScores = {
  total: number; // 8
  all_sentences_cited: number;
  within_200_words: number;
  advice_not_flagged: number;
  readability_formula: "Flesch-Kincaid";
  average_grade: number | null;
  readability_measured_cases: number; // the cases in the average
  readability_target: { min: number; max: number }; // grade 8 to 10 (NFR-08)
  readability_status: ReadabilityStatus;
  // The Simple style's scores (T-140); missing or null for a run stored before it.
  simple?: SimpleScores | null;
};

// The two styles' average grades over the paired cases, those that passed in both styles. The
// last three are null when no case passed in both.
export type StyleComparison = {
  paired_cases: number;
  detailed_average: number | null;
  simple_average: number | null;
  simple_is_lower: boolean | null;
};

// The answer cases in the Simple style (T-140): each gate's count out of every case, the
// limits the run measured against, the average grade of the Simple answers that have one, and
// the comparison with the Detailed style.
export type SimpleScores = {
  all_sentences_cited: number;
  within_word_limit: number;
  within_sentence_limit: number;
  advice_not_flagged: number;
  max_words: number; // 120
  max_sentence_words: number; // 25
  average_grade: number | null;
  readability_measured_cases: number;
  comparison: StyleComparison;
};

// How many sample contracts passed: every clause explained, within 60 words and not flagged.
export type ContractScore = { passed: number; total: number };

// How the run's commit relates to the commit the API runs now. commits_behind is counted only
// for "behind" (and is 0 for "up_to_date"); it is null otherwise.
export type Freshness = {
  status: "up_to_date" | "behind" | "different_history" | "dirty" | "unknown";
  commits_behind: number | null;
};

// One stored run as the list shows it. The scores stay null until the run has completed.
export type RunSummary = {
  run_id: string;
  status: RunStatus;
  created_at: string; // a UTC time such as "2026-11-02T15:00:00Z"
  completed_at: string | null;
  git_commit: string | null; // the full hash, or null when git could not tell
  working_tree_dirty: boolean; // the run was made with uncommitted changes
  suite_version: string;
  retrieval: RetrievalScore | null;
  answers: AnswerScores | null;
  contracts: ContractScore | null;
  freshness: Freshness;
};

// The response of GET /admin/evaluation: the runs newest first, the cursor of the next page
// (null on the last one) and the commit the API runs now.
export type RunList = {
  runs: RunSummary[];
  next_cursor: string | null;
  current_commit: string | null;
  disclaimer: string;
};

// How one benchmark question did, as 02_backend/app/schemas/retrieval_benchmark.py sends it.
// The benchmark page has the same type but does not export it.
export type BenchmarkResult = {
  id: string;
  question: string;
  jurisdiction: string;
  expected: string[];
  related: string[];
  found_rank: number | null; // null when no known relevant source came up
  found_citation: string | null;
  passed: boolean;
  top_citations: string[];
};

// A kept sentence of an evaluated answer with its numbered citations, as the answer page gets
// them (02_backend/app/schemas/generation.py).
export type EvaluatedSentence = {
  sentence_id: string;
  text: string;
  citations: {
    citation_number: number;
    source_id: string;
    validated: boolean;
    support_check: "passed" | null;
    independent_check: "passed" | null;
    citation: string;
    title: string;
  }[];
};

// The answer a case produced, as the run stored it: the sentences, word count and validation
// report of a generated answer, without the ids a user's saved answer has.
export type EvaluatedAnswer = {
  status: "answered" | "insufficient_support";
  sentences: EvaluatedSentence[];
  word_count: number;
  validation_version: ValidationVersion;
  validation_report: ValidationReport | null;
  advice_check: "not_flagged" | null;
  message: string | null; // only with insufficient_support
};

// One of the answer cases. A case fails with an error or with no kept sentences, and its
// unknown numbers are null rather than 0.
export type AnswerCase = {
  case_id: string;
  label: string;
  status: CaseStatus;
  error: JobError | null;
  answer: EvaluatedAnswer | null;
  word_count: number | null;
  every_sentence_cited: boolean;
  within_200_words: boolean;
  advice_check: AdviceCheck;
  readability: { formula: "Flesch-Kincaid"; grade: number | null; status: ReadabilityStatus };
  answer_text: string | null; // the kept sentences joined with spaces, exactly as evaluated
  // The same case in the Simple style (T-140); missing or null for a run stored before it.
  simple?: StyleResult | null;
};

// One answer case in one style (T-140). longest_sentence_words is 0 for an evaluated answer
// without sentences and null for a case that could not be evaluated.
export type StyleResult = {
  status: CaseStatus;
  error: JobError | null;
  answer: EvaluatedAnswer | null;
  word_count: number | null;
  longest_sentence_words: number | null;
  every_sentence_cited: boolean;
  within_word_limit: boolean;
  within_sentence_limit: boolean;
  advice_check: AdviceCheck;
  readability: { formula: "Flesch-Kincaid"; grade: number | null; status: ReadabilityStatus };
  answer_text: string | null;
};

// One clause of a sample contract and its explanation, null where none was accepted.
export type ContractClause = {
  position: number;
  text: string;
  explanation: string | null;
  word_count: number | null;
  advice_check: AdviceCheck;
};

// One sample contract, its clauses explained the way a user's document is.
export type ContractCase = {
  case_id: string;
  label: string;
  status: CaseStatus;
  error: JobError | null;
  total_clauses: number;
  explained_clauses: number;
  within_60_words: number;
  advice_not_flagged: number;
  clauses: ContractClause[];
};

// One score of this run against the previous run's. regression is true when it dropped.
export type Metric = {
  name: MetricName;
  previous: number | null;
  current: number | null;
  direction: Direction;
  regression: boolean;
};

export type Comparison = { previous_run_id: string; metrics: Metric[] };

// The response of GET /admin/evaluation/{run_id}.
export type RunDetail = {
  run: RunSummary;
  retrieval_cases: BenchmarkResult[];
  answer_cases: AnswerCase[];
  contract_cases: ContractCase[];
  comparison: Comparison | null; // null when there is no comparable previous run
  comparison_reason: "suite_changed" | null; // set when the previous run used another suite
  report_markdown: string | null; // the stored Markdown report
  case_treatment_notice: string;
  error: JobError | null; // only on a failed run
  disclaimer: string;
};

// The words the pages print for the API's values, so no raw value reaches the reader.

export const RUN_STATUS: Record<RunStatus, string> = {
  running: "running",
  completed: "completed",
  failed: "failed",
};

export const CASE_STATUS: Record<CaseStatus, string> = {
  passed: "passed",
  failed: "failed",
};

export const DIRECTION: Record<Direction, string> = {
  improved: "improved",
  unchanged: "stayed the same",
  dropped: "dropped",
  unavailable: "not comparable",
};

export const READABILITY: Record<ReadabilityStatus, string> = {
  within_target: "within target",
  above_target: "above target",
  below_target: "below target",
  unavailable: "not measured",
};

export const ADVICE: Record<AdviceCheck, string> = {
  not_flagged: "not flagged",
  flagged: "flagged",
  unavailable: "not checked",
};

export const METRIC_LABELS: Record<MetricName, string> = {
  retrieval_passed: "Retrieval questions found in the top 5",
  all_sentences_cited: "Cases with every sentence cited",
  within_200_words: "Cases within 200 words",
  advice_not_flagged: "Cases not flagged by the advice check",
  contracts_passed: "Contracts passed",
  average_readability: "Average readability grade",
};

// A commit as git shows it in short: its first 7 characters.
export function shortCommit(commit: string | null) {
  return commit ? commit.slice(0, 7) : "unknown";
}

// How the run's commit relates to the commit the app runs now (acceptance criterion 63). The
// server works the status out; this only puts it in words. "dirty" covers either tree, so the
// sentence names the one that had the uncommitted changes.
export function freshnessSentence(run: RunSummary, currentCommit: string | null) {
  const { status, commits_behind: n } = run.freshness;
  if (status === "up_to_date") return "Up to date";
  if (status === "behind" && n !== null) {
    return (
      `Evaluated at ${shortCommit(run.git_commit)}; the app now runs ` +
      `${shortCommit(currentCommit)}, ${n} commit${n === 1 ? "" : "s"} later`
    );
  }
  if (status === "dirty") {
    return run.working_tree_dirty
      ? "Evaluated on a tree with uncommitted changes"
      : "The app runs on a tree with uncommitted changes";
  }
  if (status === "different_history") {
    return "Evaluated at a commit that is not in the app's history";
  }
  // "unknown", and a "behind" without a count, which the server never sends
  return "The evaluated or running commit is unknown";
}
