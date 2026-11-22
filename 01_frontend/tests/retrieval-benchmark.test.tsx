import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import RetrievalBenchmarkPage from "../src/app/admin/retrieval-benchmark/page";

// Tests for /admin/retrieval-benchmark (US-04-D, T-27, acceptance criterion 5). Clerk, next/link
// and the API are mocked, so no server or account is needed.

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

const QUESTIONS = [
  {
    id: "deposit",
    question: "My landlord kept my security deposit.",
    jurisdiction: "US-IN",
    expected: ["Ind. Code § 32-31-3-12"],
    related: ["Ind. Code § 32-31-3-14"],
  },
  {
    id: "overtime",
    question: "My employer did not pay overtime.",
    jurisdiction: "US-FED",
    expected: ["29 U.S.C. § 207"],
    related: [],
  },
];

function report(passedCount: number) {
  return {
    results: [
      {
        ...QUESTIONS[0],
        found_rank: 1,
        found_citation: "Ind. Code § 32-31-3-14",
        passed: true,
        top_citations: ["Ind. Code § 32-31-3-14"],
      },
      {
        ...QUESTIONS[1],
        found_rank: null,
        found_citation: null,
        passed: false,
        top_citations: ["5 U.S.C. § 5544"],
      },
    ],
    passed_count: passedCount,
    total: 10,
    required: 8,
    top_n: 5,
    passed: passedCount >= 8,
    ran_at: "2026-10-18T14:11:00Z",
    seconds: 1.4,
  };
}

// GET /admin/evaluation?limit=1: the newest stored evaluation run (US-07-H, T-90), completed
// with 8 of 10 questions found in the top 5.
const LAST_EVALUATION = {
  runs: [
    {
      run_id: "eval_newest",
      status: "completed",
      created_at: "2026-11-02T15:00:00Z",
      completed_at: "2026-11-02T15:04:00Z",
      git_commit: "0123456789abcdef0123456789abcdef01234567",
      working_tree_dirty: false,
      suite_version: "sprint2_v1",
      retrieval: { passed: 8, total: 10, required: 8, top_n: 5, result: "pass" },
      answers: {
        total: 8,
        all_sentences_cited: 8,
        within_200_words: 8,
        advice_not_flagged: 8,
        readability_formula: "Flesch-Kincaid",
        average_grade: 15.5,
        readability_measured_cases: 8,
        readability_target: { min: 8, max: 10 },
        readability_status: "above_target",
      },
      contracts: { passed: 2, total: 2 },
      freshness: { status: "up_to_date", commits_behind: 0 },
    },
  ],
  next_cursor: null,
  current_commit: "0123456789abcdef0123456789abcdef01234567",
  disclaimer: "Research, not legal advice.",
};

function answer(runReport: object) {
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path === "/auth/me") return { role: mocks.role };
    if (path === "/admin/retrieval-benchmark") return { questions: QUESTIONS };
    if (path === "/admin/retrieval-benchmark/run") return runReport;
    if (path === "/admin/evaluation?limit=1") return LAST_EVALUATION;
    throw new Error(`Unexpected request: ${path}`);
  });
}

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mocks.role = "admin";
  answer(report(9));
});

describe("retrieval benchmark page", () => {
  it("lists the questions and their expected sources before running", async () => {
    render(<RetrievalBenchmarkPage />);
    await screen.findByText("My landlord kept my security deposit.");
    // The layout's site header has the Jurix link, so the page must not add its own.
    expect(screen.queryByRole("link", { name: "Jurix" })).toBeNull();
    screen.getByText("Ind. Code § 32-31-3-12");
    screen.getByText("also: Ind. Code § 32-31-3-14"); // a related section counts too
    expect(mocks.apiRequest).not.toHaveBeenCalledWith(
      "/admin/retrieval-benchmark/run",
      "test-token",
    );
  });

  it("says the questions are loading until they arrive", async () => {
    // the test resolves this promise itself, so the questions request stays pending until then
    const questions = Promise.withResolvers<{ questions: typeof QUESTIONS }>();
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === "/auth/me") return { role: "admin" };
      if (path === "/admin/retrieval-benchmark") return questions.promise;
      throw new Error(`Unexpected request: ${path}`);
    });
    render(<RetrievalBenchmarkPage />);
    const loading = await screen.findByText("Loading the benchmark questions…");
    expect(loading.getAttribute("role")).toBe("status");

    questions.resolve({ questions: QUESTIONS });
    await screen.findByText("My landlord kept my security deposit.");
    expect(screen.queryByText("Loading the benchmark questions…")).toBeNull();
  });

  it("runs the benchmark and shows each rank, pass or fail, and the total", async () => {
    render(<RetrievalBenchmarkPage />);
    fireEvent.click(await screen.findByRole("button", { name: "▶ Run benchmark" }));
    const summary = await screen.findByText(/Result: 9 \/ 10 in the top 5/);
    expect(summary.textContent).toContain("✓ PASS");
    expect(summary.textContent).toContain("1.40 s");
    screen.getByText("✓");
    screen.getByText("✗");
    screen.getByText("—"); // overtime's expected source was not found
    // the deposit question passed on a related section, and the page says which
    const rankCell = screen.getAllByRole("row")[1].querySelectorAll("td")[4];
    expect(rankCell.textContent).toBe("1Ind. Code § 32-31-3-14");
  });

  it("says FAIL when fewer than 8 pass", async () => {
    answer(report(6));
    render(<RetrievalBenchmarkPage />);
    fireEvent.click(await screen.findByRole("button", { name: "▶ Run benchmark" }));
    const summary = await screen.findByText(/Result: 6 \/ 10/);
    expect(summary.textContent).toContain("✗ FAIL");
  });

  it("shows the last evaluation and links to the evaluation runs", async () => {
    render(<RetrievalBenchmarkPage />);
    const line = await screen.findByText(/Last evaluation: .+ · retrieval 8 of 10/);
    // the date in the page's own format, so the test passes in any time zone
    const date = new Date("2026-11-02T15:00:00Z").toLocaleString(undefined, {
      timeZoneName: "short",
    });
    expect(line.textContent).toBe(
      `Last evaluation: ${date} · retrieval 8 of 10 · Open the evaluation runs`,
    );
    expect(
      screen.getByRole("link", { name: "Open the evaluation runs" }).getAttribute("href"),
    ).toBe("/admin/evaluation");
    expect(mocks.apiRequest).toHaveBeenCalledWith("/admin/evaluation?limit=1", "test-token");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("is only for administrators", async () => {
    mocks.role = "user";
    render(<RetrievalBenchmarkPage />);
    await screen.findByText("This page is for Jurix administrators.");
    expect(mocks.apiRequest).toHaveBeenCalledTimes(1);
  });
});
