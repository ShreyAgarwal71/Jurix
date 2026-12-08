import {
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../src/lib/api";
import ResultsPage from "../src/app/research/results/page";

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  apiRequest: vi.fn(),
  signedIn: true,
  queryId: "qry_1" as string | null,
  retrievalId: null as string | null,
  searchPending: false,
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
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  useSearchParams: () => {
    if (mocks.searchPending) throw new Promise(() => {});

    return {
      get: (name: string) => (name === "query_id" ? mocks.queryId : name === "retrieval_id" ? mocks.retrievalId : null),
    };
  },
}));

vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
}));

const STATUTE = {
  rank: 1,
  source_id: "1637",
  source_type: "statute",
  title: "Return of deposits; deductions; liability",
  citation: "Ind. Code § 32-31-3-12",
  jurisdiction: "US-IN",
  source_name: "Indiana Code",
  source_url: "https://iga.in.gov/laws/2026/ic/titles/32#32-31-3-12",
  excerpt:
    "(a) Upon termination of a rental agreement, a landlord shall return the security deposit.",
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
  citation:
    "Hunter Warfield, Inc. v. Alexandra Mai, No. 25A-CT-48 (Ind. Ct. App. Sept. 30, 2026)",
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

const BROKEN = new ApiError(
  "Something went wrong on our side. Try again, and tell the team if it keeps happening.",
  503, "database_unavailable", [], {retryable: true, requestId: "req-results"},
);

const NO_TERMS = new ApiError(
  "Accept the current research terms to continue.",
  403,
  "terms_acceptance_required",
);

function shownTime(iso: string) {
  return new Date(iso)
    .toLocaleString(undefined, { timeZoneName: "short" })
    .replace(/\s+/g, " ");
}

afterEach(cleanup);

beforeEach(() => {
  mocks.retrievalId = null;
  vi.clearAllMocks();
  mocks.signedIn = true;
  mocks.queryId = "qry_1";
  mocks.searchPending = false;
  mocks.apiRequest.mockResolvedValue(FOUND);
});

describe("research results page", () => {
  it("shows the heading and the disclaimer while it loads", () => {
    mocks.searchPending = true;
    render(<ResultsPage />);

    expect(screen.getByRole("status").textContent).toBe("Loading…");
    screen.getByRole("heading", { name: "Research results" });
    screen.getByText("Research, not legal advice.");
  });

  it("retrieves for the query in the address", async () => {
    render(<ResultsPage />);

    await screen.findByText("Return of deposits; deductions; liability");

    expect(screen.queryByRole("link", { name: "Jurix" })).toBeNull();

    expect(mocks.apiRequest).toHaveBeenCalledWith(
      "/research/retrieve",
      "test-token",
      {
        method: "POST",
        body: JSON.stringify({ query_id: "qry_1" }),
      },
    );
  });

  it("retrieves once per visit, though Strict Mode runs the load effect twice", async () => {
    render(<ResultsPage />, { reactStrictMode: true });

    await screen.findByText("Return of deposits; deductions; liability");

    const retrieves = mocks.apiRequest.mock.calls.filter(
      ([path]) => path === "/research/retrieve",
    );

    expect(retrieves).toHaveLength(1);
  });

  it("shows each hit's title, excerpt, type and score (criterion 6)", async () => {
    render(<ResultsPage />);

    await screen.findByText("Return of deposits; deductions; liability");

    expect(
      screen.getAllByText(/Upon termination of a rental agreement/),
    ).toHaveLength(3);

    screen.getByText("Score 0.0328");
    expect(screen.getAllByText("Statute")).toHaveLength(2);
  });

  it("lets an excerpt's long unbroken word, such as a URL, wrap on a phone", async () => {
    const url =
      "https://www.in.gov/judiciary/opinions/pdf/09302601-hunter-warfield.pdf";

    const hit = {
      ...CASE,
      rank: 1,
      excerpt: `The notice was posted at ${url} before the hearing.`,
    };

    mocks.apiRequest.mockResolvedValue({ ...FOUND, hits: [hit] });
    render(<ResultsPage />);

    const excerpt = await screen.findByText(/in\.gov\/judiciary/);

    expect(excerpt.className.split(" ")).toContain("wrap-break-word");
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

  it("shows each hit's current-through label, and the unavailable line for a hit without one", async () => {
    // Only the first hit carries the field; the other two are shaped like hits of a retrieval
    // stored before current_through existed, and must still render.
    mocks.apiRequest.mockResolvedValue({
      ...FOUND,
      hits: [{ ...STATUTE, current_through: "the 2026 edition" }, CASE, FEDERAL],
    });
    render(<ResultsPage />);

    await screen.findByText("Return of deposits; deductions; liability");

    const stamp = screen.getByText(/Current through the 2026 edition/);
    expect(stamp.textContent?.replace(/\s+/g, " ")).toBe(
      `Source: Indiana Code · Corpus last refreshed on ${shownTime(STATUTE.corpus_refreshed_at)} · Current through the 2026 edition`,
    );
    expect(screen.getAllByText(/· Current-through date unavailable$/)).toHaveLength(2);
  });

  it("shows the scope and each hit's jurisdiction (criterion 2)", async () => {
    render(<ResultsPage />);

    await screen.findByText("Indiana + federal law · Housing");

    expect(screen.getAllByText("Indiana")).toHaveLength(2);
    screen.getByText("Federal");
  });

  it("shows the message instead of a list when nothing is relevant (criterion 3)", async () => {
    mocks.apiRequest.mockResolvedValue(NOTHING);
    render(<ResultsPage />);

    await screen.findByText("Jurix found no relevant law for this description");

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

  it("says the number of hits changed when a re-run finds fewer, in the same order", async () => {
    render(<ResultsPage />);

    await screen.findByText("Return of deposits; deductions; liability");

    mocks.apiRequest.mockResolvedValue({
      ...FOUND,
      hits: [STATUTE, CASE],
    });

    fireEvent.click(screen.getByRole("button", { name: "↻ Run again" }));

    await screen.findByText("⚠ The number of hits changed (3 → 2)");

    expect(screen.queryByText(/changed position/)).toBeNull();
  });

  it("says nothing was relevant either time when both runs find nothing", async () => {
    mocks.apiRequest.mockResolvedValue(NOTHING);
    render(<ResultsPage />);

    await screen.findByText("Jurix found no relevant law for this description");

    fireEvent.click(screen.getByRole("button", { name: "↻ Run again" }));

    await screen.findByText("No relevant results either time");

    expect(screen.queryByText(/Same order/)).toBeNull();
  });

  it("links to the answer with the retrieval id, and to each source with the search's ids", async () => {
    render(<ResultsPage />);

    const answer = await screen.findByRole("link", {
      name: "Get an answer →",
    });

    expect(answer.getAttribute("href")).toBe(
      "/research/answer?retrieval_id=ret_1",
    );

    const sources = screen.getAllByRole("link", {
      name: "Open source →",
    });

    // Since T-135 a source link carries the loaded search, so the source page can show the
    // passage this search matched and link back to these results.
    expect(sources[0].getAttribute("href")).toBe(
      "/sources/1637?retrieval_id=ret_1&query_id=qry_1",
    );
  });

  it("shows the API's message when retrieval fails", async () => {
    mocks.apiRequest.mockRejectedValue(
      new ApiError("Confirm the facts of this request before searching.", 409),
    );

    render(<ResultsPage />);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Confirm the facts");
  });

  it("keeps the results on screen when Run again fails, and Run again still works", async () => {
    render(<ResultsPage />);

    await screen.findByText("Return of deposits; deductions; liability");

    mocks.apiRequest.mockRejectedValueOnce(BROKEN);

    fireEvent.click(screen.getByRole("button", { name: "↻ Run again" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Something went wrong on our side.");

    screen.getByText("Indiana + federal law · Housing");
    screen.getByText("Return of deposits; deductions; liability");

    fireEvent.click(screen.getByRole("button", { name: "↻ Run again" }));

    await screen.findByText("✓ Same order as the last run (3 of 3 hits)");

    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("offers Try again and the confirmed searches when the first retrieval fails", async () => {
    mocks.apiRequest.mockRejectedValueOnce(BROKEN);
    render(<ResultsPage />);

    const alert = await screen.findByRole("alert");

    expect(alert.textContent).toContain("Something went wrong on our side.");

    expect(
      screen.queryByRole("link", {
        name: "Open the research terms",
      }),
    ).toBeNull();

    const searches = screen.getByRole("link", {
      name: "Your confirmed searches",
    });

    expect(searches.getAttribute("href")).toBe("/research/results");

    fireEvent.click(screen.getByRole("button", { name: "Try again" }));

    await screen.findByText("Return of deposits; deductions; liability");

    expect(screen.queryByRole("alert")).toBeNull();

    const retrieves = mocks.apiRequest.mock.calls.filter(
      ([path]) => path === "/research/retrieve",
    );

    expect(retrieves).toHaveLength(2);
  });

  it("links to the terms when retrieval is refused for unaccepted terms (403)", async () => {
    mocks.apiRequest.mockRejectedValue(NO_TERMS);
    render(<ResultsPage />);

    const alert = await screen.findByRole("alert");

    expect(alert.textContent).toContain(
      "Accept the current research terms to continue.",
    );

    const terms = screen.getByRole("link", {
      name: "Open the research terms",
    });

    expect(terms.getAttribute("href")).toBe("/terms");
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

    const link = await screen.findByRole("link", {
      name: /^Federal law only · Employment · /,
    });

    expect(link.getAttribute("href")).toBe("/research/results?query_id=qry_9");

    expect(mocks.apiRequest).toHaveBeenCalledWith(
      "/research/queries",
      "test-token",
    );
  });

  it("tells apart confirmed searches with the same scope by the date in each link", async () => {
    mocks.queryId = null;

    const deposit = {
      query_id: "qry_8",
      jurisdiction: "US-IN",
      issue_category: "housing",
      description:
        "My landlord kept my whole security deposit after I moved out of my apartment in " +
        "Lafayette and never sent me a list of damages.",
      created_at: "2026-10-14T12:00:00Z",
    };

    const lease = {
      ...deposit,
      query_id: "qry_7",
      description:
        "My landlord wants two months of rent because I ended my lease early.",
      created_at: "2026-10-09T21:15:00Z",
    };

    mocks.apiRequest.mockResolvedValue({
      queries: [deposit, lease],
      disclaimer: "Research, not legal advice.",
    });

    render(<ResultsPage />);

    const links = await screen.findAllByRole("link", {
      name: /^Indiana \+ federal law · Housing/,
    });

    expect(links.map((link) => link.textContent?.replace(/\s+/g, " "))).toEqual(
      [
        `Indiana + federal law · Housing · ${shownTime(deposit.created_at)}`,
        `Indiana + federal law · Housing · ${shownTime(lease.created_at)}`,
      ],
    );

    screen.getByText(deposit.description);
    screen.getByText(lease.description);
  });

  it("links to the terms when the confirmed searches are refused (403)", async () => {
    mocks.queryId = null;
    mocks.apiRequest.mockRejectedValue(NO_TERMS);

    render(<ResultsPage />);

    const alert = await screen.findByRole("alert");

    expect(alert.textContent).toContain(
      "Accept the current research terms to continue.",
    );

    const terms = screen.getByRole("link", {
      name: "Open the research terms",
    });

    expect(terms.getAttribute("href")).toBe("/terms");
  });

  it("asks a signed-out visitor to sign in and calls nothing", () => {
    mocks.signedIn = false;

    render(<ResultsPage />);

    screen.getByRole("link", { name: "Sign in" });
    expect(mocks.apiRequest).not.toHaveBeenCalled();
  });
});


it("retries saved-result reads without creating a new search", async () => {
  mocks.retrievalId = "ret_saved";
  mocks.apiRequest.mockRejectedValueOnce(BROKEN);
  render(<ResultsPage />);
  await screen.findByRole("alert");
  expect(screen.getByText("Reference: database_unavailable, request req-results")).toBeTruthy();
  fireEvent.click(screen.getByRole("button",{name:"Try again"}));
  await screen.findByText("Return of deposits; deductions; liability");
  expect(mocks.apiRequest.mock.calls.filter(([path]) => path === "/research/retrieve")).toHaveLength(0);
  expect(mocks.apiRequest.mock.calls.filter(([path]) => path === "/research/retrievals/ret_saved")).toHaveLength(2);
});

it("does not offer retry for a refused saved-result read", async () => {
  mocks.retrievalId = "missing";
  mocks.apiRequest.mockRejectedValue(new ApiError("Search results not found. Reopen the request.",404,"retrieval_not_found",[],{retryable:false,requestId:"req-missing"}));
  render(<ResultsPage />);
  await screen.findByRole("alert");
  expect(screen.queryByRole("button",{name:"Try again"})).toBeNull();
});


it("says the request is gone when a deleted request's results are opened", async () => {
  mocks.retrievalId = "ret_deleted";
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path === "/intake/qry_1") {
      throw new ApiError("Research request not found. Open Past searches or start a new request.",404,"query_not_found",[],{retryable:false,requestId:"req-query"});
    }
    throw new ApiError("Search results not found. Open the research request and run the search again.",404,"retrieval_not_found",[],{retryable:false,requestId:"req-results"});
  });
  render(<ResultsPage />);
  expect((await screen.findByRole("alert")).textContent).toBe("Research request not found. Open Past searches or start a new request.");
});

it("keeps the missing-results message while the request still exists", async () => {
  mocks.retrievalId = "ret_deleted";
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path === "/intake/qry_1") return {query_id:"qry_1"};
    throw new ApiError("Search results not found. Open the research request and run the search again.",404,"retrieval_not_found",[],{retryable:false,requestId:"req-results"});
  });
  render(<ResultsPage />);
  expect((await screen.findByRole("alert")).textContent).toBe("Search results not found. Open the research request and run the search again.");
  expect(mocks.apiRequest.mock.calls.filter(([path]) => path === "/intake/qry_1")).toHaveLength(1);
});

it("retries loading the search picker without running retrieval", async () => {
  mocks.queryId = null;
  mocks.apiRequest.mockRejectedValueOnce(BROKEN).mockResolvedValueOnce({queries:[]});
  render(<ResultsPage />);
  await screen.findByRole("alert");
  fireEvent.click(screen.getByRole("button",{name:"Try again"}));
  await screen.findByText(/No confirmed searches on this page/);
  expect(mocks.apiRequest.mock.calls.filter(([path])=>path === "/research/queries")).toHaveLength(2);
  expect(mocks.apiRequest.mock.calls.filter(([path])=>path === "/research/retrieve")).toHaveLength(0);
});
