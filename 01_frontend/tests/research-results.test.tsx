import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ResultsPage from "../src/app/research/results/page";

// Tests for /research/results (US-04-D, T-26/T-27). Clerk, next/link, next/navigation and the
// API are mocked, so no server or account is needed. Each test names the acceptance criterion
// whose display it checks.

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  apiRequest: vi.fn(),
  signedIn: true,
  queryId: "qry_1" as string | null,
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    isLoaded: true,
    isSignedIn: mocks.signedIn,
    getToken: mocks.getToken,
    userId: "user_test",
  }),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));
vi.mock("next/navigation", () => ({
  useSearchParams: () => ({ get: (name: string) => (name === "query_id" ? mocks.queryId : null) }),
}));
vi.mock("../src/lib/api", () => ({ apiRequest: mocks.apiRequest }));

const STATUTE = {
  rank: 1,
  source_id: "1637",
  source_type: "statute",
  title: "Return of deposits; deductions; liability",
  citation: "Ind. Code § 32-31-3-12",
  jurisdiction: "US-IN",
  source_name: "Indiana Code",
  source_url: "https://iga.in.gov/laws/2026/ic/titles/32#32-31-3-12",
  excerpt: "(a) Upon termination of a rental agreement, a landlord shall return the security deposit.",
  court: null,
  decision_date: null,
  code_title: "32",
  section: "32-31-3-12",
  effective_date: null,
  corpus_refreshed_at: "2026-10-03T01:51:00Z",
  score: 0.0328,
  vector_rank: 1,
  keyword_rank: 2,
  matched_by: ["vector", "keyword"],
};
const CASE = {
  ...STATUTE,
  rank: 2,
  source_id: "190040",
  source_type: "case",
  title: "Hunter Warfield, Inc. v. Alexandra Mai",
  citation: "Hunter Warfield, Inc. v. Alexandra Mai, No. 25A-CT-48 (Ind. Ct. App. Sept. 30, 2026)",
  source_name: "Indiana Court of Appeals",
  court: "Indiana Court of Appeals",
  decision_date: "2026-09-30",
  code_title: null,
  section: null,
  score: 0.0161,
  vector_rank: 3,
  keyword_rank: null,
  matched_by: ["vector"],
};
const FEDERAL = {
  ...STATUTE,
  rank: 3,
  source_id: "77",
  title: "Harassment or abuse",
  citation: "15 U.S.C. § 1692d",
  jurisdiction: "US-FED",
  source_name: "United States Code",
  score: 0.0159,
  vector_rank: null,
  keyword_rank: 4,
  matched_by: ["keyword"],
};
const FOUND = {
  retrieval_id: "ret_1",
  query_id: "qry_1",
  facts_revision: 1,
  status: "results_found",
  jurisdiction: "US-IN",
  issue_category: "housing",
  hits: [STATUTE, CASE, FEDERAL],
  message: null,
  disclaimer: "Research, not legal advice.",
  case_treatment_notice:
    "Jurix does not verify whether a cited case has been overruled or superseded.",
};
const NOTHING = {
  ...FOUND,
  status: "no_relevant_results",
  hits: [],
  message: "No relevant sources were found in the selected scope.",
};

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mocks.signedIn = true;
  mocks.queryId = "qry_1";
  mocks.apiRequest.mockResolvedValue(FOUND);
});

describe("research results page", () => {
  it("retrieves for the query in the address", async () => {
    render(<ResultsPage />);
    await screen.findByText("Return of deposits; deductions; liability");
    expect(mocks.apiRequest).toHaveBeenCalledWith("/research/retrieve", "test-token", {
      method: "POST",
      body: JSON.stringify({ query_id: "qry_1" }),
    });
  });

  it("shows each hit's title, excerpt, type and score (criterion 6)", async () => {
    render(<ResultsPage />);
    await screen.findByText("Return of deposits; deductions; liability");
    // the three fixtures share one excerpt, shown in quotes on each card
    expect(screen.getAllByText(/Upon termination of a rental agreement/)).toHaveLength(3);
    screen.getByText("Score 0.0328");
    expect(screen.getAllByText("Statute")).toHaveLength(2);
  });

  it("shows cases and statutes together and how each was found (criterion 1)", async () => {
    render(<ResultsPage />);
    await screen.findByText("Hunter Warfield, Inc. v. Alexandra Mai");
    screen.getByText("Case");
    screen.getByText(/meaning #1 · words #2/);
    screen.getByText("◆ both");
    screen.getByText("● meaning only");
    screen.getByText("▲ words only");
  });

  it("shows the scope and each hit's jurisdiction (criterion 2)", async () => {
    render(<ResultsPage />);
    await screen.findByText("Indiana + federal law · Housing");
    expect(screen.getAllByText("IN")).toHaveLength(2);
    screen.getByText("Federal");
  });

  it("shows the message instead of a list when nothing is relevant (criterion 3)", async () => {
    mocks.apiRequest.mockResolvedValue(NOTHING);
    render(<ResultsPage />);
    await screen.findByText("No relevant sources were found in the selected scope.");
    expect(screen.queryByRole("link", { name: "Get an answer →" })).toBeNull();
  });

  it("says the order is the same after Run again (criterion 4)", async () => {
    render(<ResultsPage />);
    await screen.findByText("Return of deposits; deductions; liability");
    fireEvent.click(screen.getByRole("button", { name: "↻ Run again" }));
    await screen.findByText("✓ Same order as the last run (3 of 3 hits)");
    expect(mocks.apiRequest).toHaveBeenCalledTimes(2);
  });

  it("says how many hits moved when the order changes", async () => {
    render(<ResultsPage />);
    await screen.findByText("Return of deposits; deductions; liability");
    mocks.apiRequest.mockResolvedValue({
      ...FOUND,
      hits: [{ ...CASE, rank: 1 }, { ...STATUTE, rank: 2 }, FEDERAL],
    });
    fireEvent.click(screen.getByRole("button", { name: "↻ Run again" }));
    await screen.findByText("⚠ 2 hits changed position");
  });

  it("links to the answer and to each source with the retrieval id", async () => {
    render(<ResultsPage />);
    const answer = await screen.findByRole("link", { name: "Get an answer →" });
    expect(answer.getAttribute("href")).toBe("/research/answer?retrieval_id=ret_1");
    const sources = screen.getAllByRole("link", { name: "Open source →" });
    expect(sources[0].getAttribute("href")).toBe("/sources/1637?retrieval_id=ret_1");
  });

  it("shows the API's message when retrieval fails", async () => {
    mocks.apiRequest.mockRejectedValue(new Error("Confirm the facts of this request before searching."));
    render(<ResultsPage />);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Confirm the facts");
  });

  it("without a query id, lists the user's confirmed searches to open", async () => {
    mocks.queryId = null;
    mocks.apiRequest.mockResolvedValue({
      queries: [
        {
          query_id: "qry_9",
          jurisdiction: "US-FED",
          issue_category: "employment",
          description: "My employer did not pay overtime.",
          created_at: "2026-10-14T12:00:00Z",
        },
      ],
    });
    render(<ResultsPage />);
    const link = await screen.findByRole("link", { name: "Federal law only · Employment" });
    expect(link.getAttribute("href")).toBe("/research/results?query_id=qry_9");
    expect(mocks.apiRequest).toHaveBeenCalledWith("/research/queries", "test-token");
  });

  it("asks a signed-out visitor to sign in and calls nothing", () => {
    mocks.signedIn = false;
    render(<ResultsPage />);
    screen.getByRole("link", { name: "Sign in" });
    expect(mocks.apiRequest).not.toHaveBeenCalled();
  });
});
