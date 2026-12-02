import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import EvaluationPage from "../src/app/admin/evaluation/page";
import {
  freshnessSentence,
  type AnswerCase,
  type AnswerScores,
  type ContractCase,
  type EvaluatedSentence,
  type RunDetail,
  type RunList,
  type RunSummary,
  type StyleComparison,
  type StyleResult,
} from "../src/lib/evaluation";

// Tests for /admin/evaluation (US-07-H, T-90 and T-91, acceptance criteria 59 to 64). Clerk,
// next/link and the API are mocked, so no server, account or stored run is needed.

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  apiRequest: vi.fn(),
  role: "admin",
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: true, getToken: mocks.getToken }),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));
vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()), apiRequest: mocks.apiRequest }));

// The commits the runs were made on, and the one the app runs now.
const NEW_COMMIT = "0123456789abcdef0123456789abcdef01234567";
const OLD_COMMIT = "89abcdef0123456789abcdef0123456789abcdef";
const APP_COMMIT = "fedcba9876543210fedcba9876543210fedcba98";

// A time in the page's own format, so the expected dates match in any time zone.
function shown(time: string) {
  return new Date(time).toLocaleString(undefined, { timeZoneName: "short" });
}

// The text of each cell of a table row, header cells included.
function cells(row: HTMLElement) {
  return Array.from(row.querySelectorAll("th, td"), (cell) => cell.textContent);
}

const ANSWERS: AnswerScores = {
  total: 8,
  all_sentences_cited: 8,
  within_200_words: 8,
  advice_not_flagged: 7,
  readability_formula: "Flesch-Kincaid",
  average_grade: 15.5,
  readability_measured_cases: 8,
  readability_target: { min: 8, max: 10 },
  readability_status: "above_target",
};

// A completed run with every score; each run below changes what it needs.
function run(changes: Partial<RunSummary>): RunSummary {
  return {
    run_id: "eval_new",
    status: "completed",
    created_at: "2026-11-02T15:00:00Z",
    completed_at: "2026-11-02T15:04:00Z",
    git_commit: NEW_COMMIT,
    working_tree_dirty: false,
    suite_version: "sprint2_v1",
    retrieval: { passed: 9, total: 10, required: 8, top_n: 5, result: "pass" },
    answers: ANSWERS,
    contracts: { passed: 2, total: 2 },
    freshness: { status: "behind", commits_behind: 3 },
    ...changes,
  };
}

// Newest first, as the API sends them: two completed runs, one still marked running (a killed
// command leaves its row so) and one that failed. The running one has a retrieval score
// already, which the contract allows, but the page shows scores only once a run completed.
const NEWEST = run({});
const OLDER = run({
  run_id: "eval_old",
  created_at: "2026-11-01T15:00:00Z",
  completed_at: "2026-11-01T15:05:00Z",
  git_commit: OLD_COMMIT,
  working_tree_dirty: true,
  retrieval: { passed: 10, total: 10, required: 8, top_n: 5, result: "pass" },
  answers: { ...ANSWERS, within_200_words: 7, average_grade: 16.1 },
  freshness: { status: "dirty", commits_behind: null },
});
const RUNNING = run({
  run_id: "eval_running",
  status: "running",
  created_at: "2026-10-31T15:00:00Z",
  completed_at: null,
  retrieval: { passed: 9, total: 10, required: 8, top_n: 5, result: "pass" },
  answers: null,
  contracts: null,
  freshness: { status: "different_history", commits_behind: null },
});
const FAILED = run({
  run_id: "eval_failed",
  status: "failed",
  created_at: "2026-10-30T15:00:00Z",
  completed_at: "2026-10-30T15:01:00Z",
  git_commit: null,
  retrieval: null,
  answers: null,
  contracts: null,
  freshness: { status: "unknown", commits_behind: null },
});

function list(runs: RunSummary[], nextCursor: string | null = null): RunList {
  return {
    runs,
    next_cursor: nextCursor,
    current_commit: APP_COMMIT,
    disclaimer: "Research, not legal advice.",
  };
}

function citation(
  number: number,
  cited: string,
): EvaluatedSentence["citations"][number] {
  return {
    citation_number: number,
    source_id: `src_${number}`,
    validated: true,
    support_check: "passed",
    independent_check: "passed",
    citation: cited,
    title: cited,
  };
}

// An answer case that passed: two kept sentences, and one the second check removed.
const DEPOSIT: AnswerCase = {
  case_id: "deposit",
  label: "Security deposit not returned (Indiana)",
  status: "passed",
  error: null,
  answer: {
    status: "answered",
    sentences: [
      {
        sentence_id: "sent_1",
        text: "A landlord must return the deposit within forty-five days.",
        citations: [citation(1, "Ind. Code § 32-31-3-12")],
      },
      {
        sentence_id: "sent_3",
        text: "The landlord may keep part of it for unpaid rent.",
        citations: [citation(1, "Ind. Code § 32-31-3-12"), citation(2, "Ind. Code § 32-31-3-13")],
      },
    ],
    word_count: 19,
    validation_version: "two_check_v1",
    validation_report: {
      candidate_sentence_count: 3,
      kept_sentence_count: 2,
      removed_sentence_count: 1,
      removed_citation_count: 0,
      removed_sentences: [
        {
          sentence_id: "sent_2",
          text: "The landlord owes double the deposit in every case.",
          reasons: [
            {
              code: "independent_check_failed",
              source_id: null,
              message: "The cited sources do not state part of the sentence.",
              unstated: ["double the deposit in every case"],
            },
          ],
        },
      ],
      removed_citations: [],
    },
    advice_check: "not_flagged",
    message: null,
  },
  word_count: 19,
  every_sentence_cited: true,
  within_200_words: true,
  advice_check: "not_flagged",
  readability: { formula: "Flesch-Kincaid", grade: 15.5, status: "above_target" },
  answer_text:
    "A landlord must return the deposit within forty-five days. The landlord may keep part of it for unpaid rent.",
};

// A case whose model call failed: no answer, no grade, and the server's safe error.
const OVERTIME: AnswerCase = {
  case_id: "overtime",
  label: "No overtime pay for 50-hour weeks (federal)",
  status: "failed",
  error: {
    code: "model_unavailable",
    message: "The model is temporarily unavailable. Try again later.",
    retryable: true,
    details: [],
  },
  answer: null,
  word_count: null,
  every_sentence_cited: false,
  within_200_words: false,
  advice_check: "unavailable",
  readability: { formula: "Flesch-Kincaid", grade: null, status: "unavailable" },
  answer_text: null,
};

// A case where no sentence survived the checks: it fails, with the answer's own message.
const NEWBORN: AnswerCase = {
  case_id: "newborn_leave",
  label: "Leave for a newborn refused (federal)",
  status: "failed",
  error: null,
  answer: {
    status: "insufficient_support",
    sentences: [],
    word_count: 0,
    validation_version: "two_check_v1",
    validation_report: {
      candidate_sentence_count: 0,
      kept_sentence_count: 0,
      removed_sentence_count: 0,
      removed_citation_count: 0,
      removed_sentences: [],
      removed_citations: [],
    },
    advice_check: null,
    message: "The retrieved sources did not support an answer that could be validated.",
  },
  word_count: 0,
  every_sentence_cited: false,
  within_200_words: false,
  advice_check: "unavailable",
  readability: { formula: "Flesch-Kincaid", grade: null, status: "unavailable" },
  answer_text: null,
};

const LEASE: ContractCase = {
  case_id: "lease",
  label: "Synthetic lease",
  status: "passed",
  error: null,
  total_clauses: 2,
  explained_clauses: 2,
  within_60_words: 2,
  advice_not_flagged: 2,
  clauses: [
    {
      position: 1,
      text: "1. Rent. The tenant pays $900 on the first of each month.",
      explanation: "The tenant pays $900 rent at the start of every month.",
      word_count: 11,
      advice_check: "not_flagged",
    },
    {
      position: 2,
      text: "2. Deposit. The tenant pays a $900 security deposit.",
      explanation: "The tenant also pays a $900 deposit that the landlord holds.",
      word_count: 11,
      advice_check: "not_flagged",
    },
  ],
};

const REPORT_MARKDOWN = `# Evaluation 2026-11-02 at ${NEW_COMMIT}`;

// The newest run opened: compared with the older one, its retrieval count dropped.
const DETAIL: RunDetail = {
  run: NEWEST,
  retrieval_cases: [
    {
      id: "deposit",
      question: "My landlord kept my security deposit.",
      jurisdiction: "US-IN",
      expected: ["Ind. Code § 32-31-3-12"],
      related: [],
      found_rank: 2,
      found_citation: "Ind. Code § 32-31-3-12",
      passed: true,
      top_citations: ["Ind. Code § 32-31-3-14", "Ind. Code § 32-31-3-12"],
    },
    {
      id: "overtime",
      question: "My employer did not pay overtime.",
      jurisdiction: "US-FED",
      expected: ["29 U.S.C. § 207"],
      related: [],
      found_rank: null,
      found_citation: null,
      passed: false,
      top_citations: ["5 U.S.C. § 5544"],
    },
  ],
  answer_cases: [DEPOSIT, OVERTIME, NEWBORN],
  contract_cases: [LEASE],
  comparison: {
    previous_run_id: "eval_old",
    metrics: [
      { name: "retrieval_passed", previous: 10, current: 9, direction: "dropped", regression: true },
      { name: "all_sentences_cited", previous: 8, current: 8, direction: "unchanged", regression: false },
      { name: "within_200_words", previous: 7, current: 8, direction: "improved", regression: false },
      { name: "advice_not_flagged", previous: 7, current: 7, direction: "unchanged", regression: false },
      { name: "contracts_passed", previous: 2, current: 2, direction: "unchanged", regression: false },
      { name: "average_readability", previous: 16.1, current: 15.5, direction: "improved", regression: false },
    ],
  },
  comparison_reason: null,
  report_markdown: REPORT_MARKDOWN,
  case_treatment_notice:
    "Jurix does not verify whether a cited case has been overruled or superseded.",
  error: null,
  disclaimer: "Research, not legal advice.",
};

// The API's answers by path: an Error is thrown as the API's failure, and any other path is a
// request the page should not make.
function answer(routes: Record<string, unknown>) {
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path === "/auth/me") return { role: mocks.role };
    if (path in routes) {
      const body = routes[path];
      if (body instanceof Error) throw body;
      return body;
    }
    throw new Error(`Unexpected request: ${path}`);
  });
}

// Renders the page and opens the newest run.
async function openNewest() {
  render(<EvaluationPage />);
  fireEvent.click((await screen.findAllByRole("button", { name: "Open" }))[0]);
  await screen.findByRole("heading", { name: `Run of ${shown(NEWEST.created_at)} at 0123456` });
}

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mocks.role = "admin";
  answer({
    "/admin/evaluation?limit=100": list([NEWEST, OLDER, RUNNING, FAILED]),
    "/admin/evaluation/eval_new": DETAIL,
  });
});

describe("evaluation runs page", () => {
  it("lists every run newest first with its date, commit and scores", async () => {
    render(<EvaluationPage />);
    await screen.findAllByRole("button", { name: "Open" });
    const rows = screen.getAllByRole("row");
    expect(rows).toHaveLength(5);
    expect(cells(rows[0])).toEqual([
      "Date",
      "Commit",
      "Status",
      "Found in the top 5",
      "Every sentence cited",
      "Within 200 words",
      "Not flagged by the advice check",
      "Average readability grade",
      "Contracts passed",
      "",
    ]);
    expect(cells(rows[1])).toEqual([
      shown(NEWEST.created_at),
      "0123456",
      "completed",
      "9 of 10",
      "8 of 8",
      "8 of 8",
      "7 of 8",
      "15.5 (above target)",
      "2 of 2",
      "Open",
    ]);
    expect(cells(rows[2])).toEqual([
      shown(OLDER.created_at),
      "89abcde (uncommitted changes)",
      "completed",
      "10 of 10",
      "8 of 8",
      "7 of 8",
      "7 of 8",
      "16.1 (above target)",
      "2 of 2",
      "Open",
    ]);
    // a run still marked running, and a failed one, have no scores to show
    expect(cells(rows[3])).toEqual([
      shown(RUNNING.created_at),
      "0123456",
      "running",
      "—",
      "—",
      "—",
      "—",
      "—",
      "—",
      "Open",
    ]);
    expect(cells(rows[4])).toEqual([
      shown(FAILED.created_at),
      "unknown",
      "failed",
      "—",
      "—",
      "—",
      "—",
      "—",
      "—",
      "Open",
    ]);
    expect(mocks.apiRequest).toHaveBeenCalledWith("/admin/evaluation?limit=100", "test-token");
    // the last page: nothing older to show
    expect(screen.queryByRole("button", { name: "Show older runs" })).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("says how the newest run's commit relates to the commit the app runs", async () => {
    render(<EvaluationPage />);
    await screen.findByText("Evaluated at 0123456; the app now runs fedcba9, 3 commits later");
    cleanup();

    const upToDate = run({
      git_commit: APP_COMMIT,
      freshness: { status: "up_to_date", commits_behind: 0 },
    });
    answer({ "/admin/evaluation?limit=100": list([upToDate, OLDER]) });
    render(<EvaluationPage />);
    await screen.findByText("Up to date");
    expect(screen.queryByText(/commits later/)).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("puts each freshness status in words", () => {
    function sentence(changes: Partial<RunSummary>) {
      return freshnessSentence(run(changes), APP_COMMIT);
    }
    expect(sentence({ freshness: { status: "behind", commits_behind: 1 } })).toBe(
      "Evaluated at 0123456; the app now runs fedcba9, 1 commit later",
    );
    expect(
      sentence({ working_tree_dirty: true, freshness: { status: "dirty", commits_behind: null } }),
    ).toBe("Evaluated on a tree with uncommitted changes");
    // the run's tree was clean, so the uncommitted changes are the app's
    expect(sentence({ freshness: { status: "dirty", commits_behind: null } })).toBe(
      "The app runs on a tree with uncommitted changes",
    );
    expect(sentence({ freshness: { status: "different_history", commits_behind: null } })).toBe(
      "Evaluated at a commit that is not in the app's history",
    );
    expect(sentence({ freshness: { status: "unknown", commits_behind: null } })).toBe(
      "The evaluated or running commit is unknown",
    );
  });

  it("says so when no run is stored yet", async () => {
    answer({ "/admin/evaluation?limit=100": list([]) });
    render(<EvaluationPage />);
    await screen.findByText("No evaluation run stored yet");
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("opens a run with each retrieval question and the total", async () => {
    await openNewest();
    expect(mocks.apiRequest).toHaveBeenCalledWith("/admin/evaluation/eval_new", "test-token");
    const retrieval = within(screen.getByRole("region", { name: "Retrieval" }));
    retrieval.getByText("PASS: 9 of 10 found in the top 5");
    const rows = retrieval.getAllByRole("row");
    expect(cells(rows[1])).toEqual([
      "My landlord kept my security deposit.",
      "Ind. Code § 32-31-3-12",
      "2",
      "Ind. Code § 32-31-3-12",
      "PASS",
    ]);
    expect(cells(rows[2])).toEqual([
      "My employer did not pay overtime.",
      "29 U.S.C. § 207",
      "not found",
      "",
      "FAIL",
    ]);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("opens an answer case with what was kept, what was removed and why, and its text", async () => {
    await openNewest();
    const deposit = within(
      screen.getByText("Security deposit not returned (Indiana)").closest("details")!,
    );
    deposit.getByText("Status: passed");
    deposit.getByText("Words: 19");
    deposit.getByText("Every kept sentence cited: yes");
    deposit.getByText("Within 200 words: yes");
    deposit.getByText("Advice check: not flagged");
    deposit.getByText("Flesch-Kincaid grade 15.5 (above target)");
    // the kept sentences, each with its citation markers
    const kept = deposit.getByText("A landlord must return the deposit within forty-five days.");
    expect(kept.closest("p")!.textContent).toBe(
      "A landlord must return the deposit within forty-five days.[1] " +
        "The landlord may keep part of it for unpaid rent.[1][2] ",
    );
    // what the checks removed, and why, in the answer page's own lines
    deposit.getByText("Checked: 2 of 3 sentences kept, 1 removed, 0 citations removed");
    const removed = deposit
      .getByText("The landlord owes double the deposit in every case.")
      .closest("li")!;
    expect(removed.textContent).toContain("The cited sources do not state part of the sentence.");
    expect(removed.textContent).toContain("The checker’s note: double the deposit in every case");
    // the answer text exactly as it was evaluated, in its own closed block
    const evaluated = within(deposit.getByText("Answer text as evaluated").closest("details")!);
    evaluated.getByText(DEPOSIT.answer_text!);
    screen.getByText(DETAIL.case_treatment_notice);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows a failed case's error and an unsupported case's message", async () => {
    await openNewest();
    const overtime = within(
      screen.getByText("No overtime pay for 50-hour weeks (federal)").closest("details")!,
    );
    overtime.getByText("Status: failed");
    overtime.getByText("Words: not counted");
    overtime.getByText("Every kept sentence cited: no");
    overtime.getByText("Within 200 words: no");
    overtime.getByText("Advice check: not checked");
    overtime.getByText("Flesch-Kincaid grade: not measured");
    overtime.getByText("Error: The model is temporarily unavailable. Try again later.");
    // no answer, so no "Checked" line and no answer text
    expect(overtime.queryByText(/^Checked/)).toBeNull();
    expect(overtime.queryByText("Answer text as evaluated")).toBeNull();

    const newborn = within(
      screen.getByText("Leave for a newborn refused (federal)").closest("details")!,
    );
    newborn.getByText("Words: 0");
    newborn.getByText("The retrieved sources did not support an answer that could be validated.");
    expect(newborn.queryByText("Answer text as evaluated")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("compares the run with the previous one and shows its readability and report", async () => {
    await openNewest();
    const comparison = within(screen.getByRole("region", { name: "Compared with the previous run" }));
    const dropped = comparison.getByText("Retrieval questions found in the top 5").closest("tr")!;
    expect(cells(dropped)).toEqual([
      "Retrieval questions found in the top 5",
      "10",
      "9",
      "droppedRegression",
    ]);
    within(dropped).getByText("Regression");
    const same = within(comparison.getByText("Cases with every sentence cited").closest("tr")!);
    same.getByText("stayed the same");
    expect(same.queryByText("Regression")).toBeNull();
    within(comparison.getByText("Average readability grade").closest("tr")!).getByText("improved");
    // acceptance criterion 64: the average against the target, in words
    screen.getByText(
      "Average Flesch-Kincaid grade 15.5 against the target of grade 8 to 10 (NFR-08): above target",
    );
    screen.getByText("Measured in 8 of 8 answer cases.");
    // the sample contract, and the stored Markdown report
    const lease = within(screen.getByText("Synthetic lease").closest("details")!);
    lease.getByText("Clauses explained: 2 of 2");
    expect(cells(lease.getAllByRole("row")[1])).toEqual(["1", "explained", "11", "not flagged"]);
    const report = screen.getByText(REPORT_MARKDOWN);
    expect(report.tagName).toBe("PRE");
    expect(report.closest("details")!.querySelector("summary")!.textContent).toBe(
      "Markdown report",
    );
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("says why there is no comparison", async () => {
    answer({
      "/admin/evaluation?limit=100": list([NEWEST, OLDER, RUNNING, FAILED]),
      "/admin/evaluation/eval_new": {
        ...DETAIL,
        comparison: null,
        comparison_reason: "suite_changed",
      },
      "/admin/evaluation/eval_old": {
        ...DETAIL,
        run: OLDER,
        comparison: null,
        comparison_reason: null,
      },
    });
    await openNewest();
    within(screen.getByRole("region", { name: "Compared with the previous run" })).getByText(
      "The previous run used a different suite",
    );
    expect(screen.queryByText("Regression")).toBeNull();

    // the older run has no completed run before it to compare with
    fireEvent.click(screen.getAllByRole("button", { name: "Open" })[1]);
    await screen.findByRole("heading", { name: `Run of ${shown(OLDER.created_at)} at 89abcde` });
    expect(mocks.apiRequest).toHaveBeenCalledWith("/admin/evaluation/eval_old", "test-token");
    within(screen.getByRole("region", { name: "Compared with the previous run" })).getByText(
      "No comparable previous run",
    );
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows a run that cannot be opened in the alert and keeps the list", async () => {
    answer({
      "/admin/evaluation?limit=100": list([NEWEST, OLDER, RUNNING, FAILED]),
      "/admin/evaluation/eval_new": new Error("Evaluation run not found."),
    });
    render(<EvaluationPage />);
    fireEvent.click((await screen.findAllByRole("button", { name: "Open" }))[0]);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toBe("Evaluation run not found.");
    expect(screen.getAllByRole("row")).toHaveLength(5);
    expect(screen.queryByRole("heading", { level: 2 })).toBeNull();
  });

  it("offers older runs only while there are more, and lists each run once", async () => {
    answer({
      "/admin/evaluation?limit=100": list([NEWEST, OLDER], "eval_old"),
      // the next page repeats the older run, which must not be listed twice
      "/admin/evaluation?limit=100&cursor=eval_old": list([OLDER, RUNNING, FAILED]),
    });
    render(<EvaluationPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Show older runs" }));
    await screen.findByText(shown(FAILED.created_at));
    expect(mocks.apiRequest).toHaveBeenCalledWith(
      "/admin/evaluation?limit=100&cursor=eval_old",
      "test-token",
    );
    const rows = screen.getAllByRole("row");
    expect(rows.map((row) => cells(row)[0])).toEqual([
      "Date",
      shown(NEWEST.created_at),
      shown(OLDER.created_at),
      shown(RUNNING.created_at),
      shown(FAILED.created_at),
    ]);
    // that was the last page
    expect(screen.queryByRole("button", { name: "Show older runs" })).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("is only for administrators", async () => {
    mocks.role = "user";
    render(<EvaluationPage />);
    await screen.findByText("This page is for Jurix administrators.");
    expect(mocks.apiRequest).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("table")).toBeNull();
  });
});

// --- Both styles on the page (T-140, T-142) -----------------------------------------------------

// One case's Simple result with this grade, word count and longest sentence. A grade of null
// is an answer that kept no sentence.
function simpleResult(grade: number | null, words: number, longest: number): StyleResult {
  return {
    status: grade === null ? "failed" : "passed",
    error: null,
    answer: null,
    word_count: words,
    longest_sentence_words: longest,
    every_sentence_cited: grade !== null,
    within_word_limit: grade !== null,
    within_sentence_limit: grade !== null,
    advice_check: grade === null ? "unavailable" : "not_flagged",
    readability: {
      formula: "Flesch-Kincaid",
      grade,
      status: grade === null ? "unavailable" : "within_target",
    },
    answer_text: null,
  };
}

// Every number differs between the two styles and between the cases, so a swapped column fails.
const REPAIRS: AnswerCase = {
  ...DEPOSIT,
  case_id: "landlord-repairs",
  label: "Repairs not made (Indiana)",
  readability: { formula: "Flesch-Kincaid", grade: 17.3, status: "above_target" },
};
const PAIRED: StyleComparison = {
  paired_cases: 2,
  detailed_average: 16.4,
  simple_average: 10.4,
  simple_is_lower: true,
};

// The newest run with Simple results: two cases graded in both styles, one that kept no
// sentence in either (0 Simple words), and one without a Simple result at all.
function detailWithStyles(comparison: StyleComparison): RunDetail {
  return {
    ...DETAIL,
    run: {
      ...NEWEST,
      answers: {
        ...ANSWERS,
        simple: {
          all_sentences_cited: 2,
          within_word_limit: 2,
          within_sentence_limit: 2,
          advice_not_flagged: 2,
          max_words: 120,
          max_sentence_words: 25,
          average_grade: 10.4,
          readability_measured_cases: 2,
          comparison,
        },
      },
    },
    answer_cases: [
      { ...DEPOSIT, simple: simpleResult(9.1, 36, 20) },
      { ...REPAIRS, simple: simpleResult(11.7, 37, 24) },
      { ...NEWBORN, simple: simpleResult(null, 0, 0) },
      { ...OVERTIME, simple: null },
    ],
  };
}

const STYLE_TABLE = "Case, Detailed grade, Simple grade, Simple words, Simple longest sentence";
const LOWER = "The Simple average is lower than the Detailed one.";
const NOT_LOWER = "The Simple average is not lower than the Detailed one.";
const NONE_PAIRED = "No case passed in both styles.";

async function openWithStyles(comparison: StyleComparison) {
  answer({
    "/admin/evaluation?limit=100": list([NEWEST, OLDER, RUNNING, FAILED]),
    "/admin/evaluation/eval_new": detailWithStyles(comparison),
  });
  await openNewest();
}

describe("the two answer styles on a run", () => {
  it("shows each case's grade in both styles and the averages of the paired cases", async () => {
    await openWithStyles(PAIRED);
    const table = within(screen.getByRole("region", { name: STYLE_TABLE }));
    expect(table.getAllByRole("row").map(cells)).toEqual([
      ["Case", "Detailed grade", "Simple grade", "Simple words", "Simple longest sentence"],
      ["Security deposit not returned (Indiana)", "15.5", "9.1", "36", "20"],
      ["Repairs not made (Indiana)", "17.3", "11.7", "37", "24"],
      // no sentence kept in either style: no grade, but 0 words is measured
      ["Leave for a newborn refused (federal)", "not measured", "not measured", "0", "0"],
      // no Simple result at all
      [
        "No overtime pay for 50-hour weeks (federal)",
        "not measured",
        "not measured",
        "not measured",
        "not measured",
      ],
      ["Average of the 2 cases that passed in both styles", "16.4", "10.4", "", ""],
    ]);
    screen.getByText(LOWER);
    expect(screen.queryByText(NOT_LOWER)).toBeNull();
    expect(screen.queryByText(NONE_PAIRED)).toBeNull();
  });

  it("says when the Simple average is not lower", async () => {
    await openWithStyles({ ...PAIRED, simple_average: 16.4, simple_is_lower: false });
    screen.getByText(NOT_LOWER);
    expect(screen.queryByText(LOWER)).toBeNull();
    expect(screen.queryByText(NONE_PAIRED)).toBeNull();
  });

  it("says when no case passed in both styles", async () => {
    await openWithStyles({
      paired_cases: 0,
      detailed_average: null,
      simple_average: null,
      simple_is_lower: null,
    });
    const table = within(screen.getByRole("region", { name: STYLE_TABLE }));
    const rows = table.getAllByRole("row");
    expect(cells(rows[rows.length - 1])).toEqual([
      "Average of the 0 cases that passed in both styles",
      "not measured",
      "not measured",
      "",
      "",
    ]);
    screen.getByText(NONE_PAIRED);
    expect(screen.queryByText(LOWER)).toBeNull();
    expect(screen.queryByText(NOT_LOWER)).toBeNull();
  });

  it("shows a run without Simple results as before", async () => {
    await openNewest(); // DETAIL, a run stored before T-140
    expect(screen.queryByRole("region", { name: STYLE_TABLE })).toBeNull();
    expect(screen.queryByText("Simple grade")).toBeNull();
    for (const sentence of [LOWER, NOT_LOWER, NONE_PAIRED]) {
      expect(screen.queryByText(sentence)).toBeNull();
    }
  });
});
