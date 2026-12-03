import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import CaseLawStatusPage from "../src/app/admin/case-law-status/page";

// Tests for /admin/case-law-status (US-01-D, T-21). Clerk, next/link and the API are mocked,
// so no server or account is needed. Same setup as tests/statute-status.test.tsx.

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  apiRequest: vi.fn(),
  signedIn: true,
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: mocks.signedIn, getToken: mocks.getToken }),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));
vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()), apiRequest: mocks.apiRequest }));

// What GET /admin/case-law-status answered on the local dev database, with a second court added
// so the page has more than one court to list.
const STATUS = {
  opinion_count: 1234,
  chunk_count: 5678,
  last_run_at: "2026-10-04T02:53:32Z",
  jurisdictions: [
    {
      jurisdiction: "US-IN",
      opinion_count: 1234,
      chunk_count: 5678,
      courts: [
        {
          court: "indctapp",
          court_name: "Indiana Court of Appeals",
          opinion_count: 1000,
          chunk_count: 4000,
          last_run_at: "2026-10-03T20:00:00Z",
        },
        {
          court: "ind",
          court_name: "Indiana Supreme Court",
          opinion_count: 234,
          chunk_count: 1678,
          last_run_at: "2026-10-04T02:53:32Z",
        },
      ],
    },
  ],
  samples: [
    {
      source_id: "190040",
      jurisdiction: "US-IN",
      title: "State of Indiana v. Augustine Armando Gomez, Jr.",
      citation: "State of Indiana v. Augustine Armando Gomez, Jr., No. 25S-CR-14 (Ind. June 30, 2026)",
      court_name: "Indiana Supreme Court",
      decision_date: "2026-06-30",
      source_url: "https://www.courtlistener.com/opinion/190040/state-v-gomez/",
    },
    {
      source_id: "4577879",
      jurisdiction: "US-IN",
      title: "Lisa Livingston v. State of Indiana",
      citation: "113 N.E.3d 611",
      court_name: "Indiana Supreme Court",
      decision_date: "2018-12-28",
      source_url: "https://www.courtlistener.com/opinion/4577879/lisa-livingston-v-state-of-indiana/",
    },
  ],
  recent_runs: [
    {
      run_id: 331,
      corpus_type: "case_law",
      source_name: "courtlistener",
      status: "succeeded",
      started_at: "2026-10-18T14:04:00Z",
      finished_at: "2026-10-18T14:05:00Z",
      records_added: 5,
      records_skipped: 0,
      sections_added: 4,
      sections_removed: 0,
      current_through: "October 14, 2026, the newest opinion's date",
      error: null,
    },
    {
      run_id: 330,
      corpus_type: "case_law",
      source_name: "courtlistener",
      status: "succeeded",
      started_at: "2026-10-11T14:48:25Z",
      finished_at: "2026-10-11T14:52:24Z",
      records_added: 20,
      records_skipped: 3,
      sections_added: 18,
      sections_removed: 0,
      current_through: "October 2, 2026, the newest opinion's date",
      error: null,
    },
    {
      run_id: 329,
      corpus_type: "case_law",
      source_name: "courtlistener",
      status: "failed",
      started_at: "2026-10-10T14:00:00Z",
      finished_at: "2026-10-10T14:01:00Z",
      records_added: 0,
      records_skipped: 0,
      sections_added: null,
      sections_removed: null,
      current_through: null,
      error: "adding new opinions: CourtListenerError: COURTLISTENER_API_TOKEN is missing from .env",
    },
    {
      // A run from before the counts and label existed: the API leaves the new fields out.
      run_id: 300,
      corpus_type: "case_law",
      source_name: "courtlistener",
      status: "succeeded",
      started_at: "2026-10-01T14:00:00Z",
      finished_at: "2026-10-01T14:10:00Z",
      records_added: 7,
      records_skipped: 1,
    },
  ],
  // The refresh schedule (T-132). Midday UTC, so the dates read the same in every time zone of
  // the Americas, where the tests run.
  next_scheduled_at: "2026-12-01T08:00:00Z",
  last_succeeded_at: "2026-11-11T12:00:00Z",
  disclaimer: "Research, not legal advice.",
  case_treatment_notice:
    "Jurix does not verify whether a cited case has been overruled or superseded.",
};

// The paragraph whose whole text is `text` (the dates sit in their own <time> elements).
function paragraph(text: string) {
  return screen.queryByText((_, element) => element?.tagName === "P" && element.textContent === text);
}

// The same response when nothing has been ingested yet.
const EMPTY_STATUS = {
  ...STATUS,
  opinion_count: 0,
  chunk_count: 0,
  last_run_at: null,
  jurisdictions: [],
  samples: [],
  recent_runs: [],
};

// What the ingestion check's routes answer (shapes of GET /admin/case-law-status/check*).
const SAMPLES = {
  samples: [
    { id: "no-date", label: "Malformed: no decision date" },
    { id: "valid-aegean", label: "Valid: Aegean LLC v. Taggart" },
  ],
};
const SKIPPED = {
  sample_id: "no-date",
  label: "Malformed: no decision date",
  status: "skipped",
  reason: "malformed",
  detail: "missing decision date",
  case_name: null,
  chunks: [],
};
const SAVED = {
  sample_id: "valid-aegean",
  label: "Valid: Aegean LLC v. Taggart",
  status: "would_save",
  reason: null,
  detail: null,
  case_name: "Aegean LLC v. Taggart",
  chunks: [
    {
      chunk_index: 0,
      tokens: 412,
      jurisdiction: "US-IN",
      court_name: "Indiana Court of Appeals",
      decision_date: "2025-05-30",
      citation: "Aegean LLC v. Taggart, No. 24A-PL-2270 (Ind. Ct. App. May 30, 2025)",
      source_url: "https://www.courtlistener.com/opinion/11062224/aegean/",
      preview: "Opinion text",
    },
  ],
};

// What GET /auth/me answers for an administrator (test data, not a real account).
const ADMIN = {
  id: 1,
  clerk_user_id: "user_test_admin",
  email: "admin@example.com",
  role: "admin",
};

// Answers /auth/me with ADMIN and the status request with `status`; anything else is a bug.
function answer(status: object) {
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path === "/auth/me") return ADMIN;
    if (path === "/admin/case-law-status") return status;
    if (path === "/admin/case-law-status/check-samples") return SAMPLES;
    if (path === "/admin/case-law-status/check?sample_id=no-date") return SKIPPED;
    if (path === "/admin/case-law-status/check-all") {
      return { results: [SKIPPED, SAVED], checked: 2, skipped: 1, would_save: 1 };
    }
    if (path.startsWith("/admin/case-law-status/search?q=")) {
      return {
        query: "rent",
        hits: [
          {
            source_id: "1",
            title: "Hunter Warfield, Inc. v. Alexandra Mai",
            citation: "Hunter Warfield, Inc. v. Alexandra Mai, No. 25A-CT-48 (Ind. Ct. App. Sept. 30, 2026)",
            court_name: "Indiana Court of Appeals",
            decision_date: "2026-09-30",
            source_url: "https://www.courtlistener.com/opinion/1/hunter-warfield/",
            words_matched: 2,
            excerpt: "Excerpt",
          },
        ],
      };
    }
    throw new Error(`Unexpected request: ${path}`);
  });
}

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mocks.signedIn = true;
  answer(STATUS);
});

describe("case-law status page", () => {
  it("shows an admin the counts, the jurisdictions, the courts, the last run and the samples", async () => {
    render(<CaseLawStatusPage />);
    await screen.findByRole("heading", { name: "Totals" });
    // getByText throws, and so fails the test, when no element on the page has the text.
    screen.getByText("1,234");
    screen.getByText("5,678");
    screen.getByText("US-IN");
    screen.getByRole("heading", { name: "Indiana courts" });
    screen.getByText(/Indiana Court of Appeals: 1,000 opinions/);
    screen.getByText(/Indiana Supreme Court: 234 opinions/);
    // The totals and the Supreme Court both show the last run, 02:53:32 UTC.
    const lastRuns = document.querySelectorAll('time[datetime="2026-10-04T02:53:32Z"]');
    expect(lastRuns.length).toBe(2);
    screen.getByText("Lisa Livingston v. State of Indiana");
    screen.getByText(STATUS.case_treatment_notice);
    expect(mocks.apiRequest).toHaveBeenCalledWith("/auth/me", "test-token");
    expect(mocks.apiRequest).toHaveBeenCalledWith("/admin/case-law-status", "test-token");
  });

  it("shows each decision date as stored, not a day early", async () => {
    render(<CaseLawStatusPage />);
    await screen.findByRole("heading", { name: "Sample cases" });
    // "2026-06-30" is read as UTC midnight; in a US time zone a careless format shows Jun 29.
    const decided = document.querySelector('time[datetime="2026-06-30"]');
    expect(decided?.textContent).toBe("Jun 30, 2026");
  });

  it("prints a sample's case name once when its citation already starts with it", async () => {
    const aegean = {
      ...STATUS.samples[0],
      source_id: "7",
      title: "Aegean LLC v. Taggart",
      citation: "Aegean LLC v. Taggart, No. 24A-PL-2270 (Ind. Ct. App. May 30, 2025)",
    };
    answer({ ...STATUS, samples: [aegean, STATUS.samples[1]] });
    render(<CaseLawStatusPage />);
    const name = await screen.findByText("Aegean LLC v. Taggart");
    const line = name.closest("li")!.textContent!;
    expect(line.split("Aegean LLC v. Taggart").length - 1).toBe(1);
    expect(line).toContain("Aegean LLC v. Taggart, No. 24A-PL-2270 (Ind. Ct. App. May 30, 2025)");
    // A reporter citation doesn't hold the name, so that sample reads as before.
    const livingston = screen.getByText("Lisa Livingston v. State of Indiana").closest("li")!.textContent!;
    expect(livingston).toContain("Lisa Livingston v. State of Indiana, 113 N.E.3d 611 (");
  });

  it("prints a search hit's case name once when its citation already starts with it", async () => {
    render(<CaseLawStatusPage />);
    const box = await screen.findByLabelText("Words to search for");
    fireEvent.change(box, { target: { value: "unpaid rent" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    const name = await screen.findByText("Hunter Warfield, Inc. v. Alexandra Mai");
    const hit = name.closest("li")!.textContent!;
    expect(hit.split("Hunter Warfield, Inc. v. Alexandra Mai").length - 1).toBe(1);
    expect(hit).toContain("No. 25A-CT-48 (Ind. Ct. App. Sept. 30, 2026)");
  });

  it("tells a signed-in user without the admin role, and never asks for the status", async () => {
    // Any other request would get the report, so a second call would show up below.
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === "/auth/me") return { ...ADMIN, role: "user" };
      return STATUS;
    });
    render(<CaseLawStatusPage />);
    await screen.findByText("This page is for Jurix administrators.");
    expect(mocks.apiRequest).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("heading", { name: "Totals" })).toBeNull();
  });

  it("asks a signed-out visitor to sign in and calls nothing", () => {
    mocks.signedIn = false;
    render(<CaseLawStatusPage />);
    const link = screen.getByRole("link", { name: "Sign in" });
    expect(link.getAttribute("href")).toBe("/authentication/sign-in");
    expect(mocks.apiRequest).not.toHaveBeenCalled();
  });

  it("shows the API's message when the account check fails", async () => {
    const message = "Accept the current research terms to continue.";
    mocks.apiRequest.mockRejectedValue(new Error(message));
    render(<CaseLawStatusPage />);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(message);
    expect(screen.queryByRole("heading", { name: "Totals" })).toBeNull();
  });

  it("shows the API's message when the status request fails", async () => {
    const message = "The request could not be completed.";
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === "/auth/me") return ADMIN;
      throw new Error(message);
    });
    render(<CaseLawStatusPage />);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(message);
    expect(screen.queryByText("Loading the case-law status…")).toBeNull();
    expect(screen.queryByRole("heading", { name: "Totals" })).toBeNull();
  });

  it("says no cases are stored when the corpus is empty", async () => {
    answer(EMPTY_STATUS);
    render(<CaseLawStatusPage />);
    await screen.findByText("No cases stored yet.");
    screen.getByText("None yet"); // the jurisdictions line
    screen.getByText("not finished yet"); // the last-run line
  });

  it("links each sample case to its opinion", async () => {
    render(<CaseLawStatusPage />);
    await screen.findByRole("heading", { name: "Sample cases" });
    const links = screen.getAllByRole("link", { name: "CourtListener ↗" });
    expect(links[0].getAttribute("href")).toBe(STATUS.samples[0].source_url);
  });

  it("lists the recent runs with what each saved and skipped", async () => {
    render(<CaseLawStatusPage />);
    await screen.findByRole("heading", { name: "Recent ingestion runs" });
    screen.getByText("#331");
    screen.getByText("#330");
    const rows = screen.getAllByRole("row");
    const cells = Array.from(rows[2].querySelectorAll("td"), (cell) => cell.textContent);
    // Run 330 saved 20 and skipped 3 (columns Saved and Skipped, before the three T-131 added).
    expect(cells.slice(-5, -3)).toEqual(["20", "3"]);
  });

  it("shows what each run added and removed, its current-through label, and a failed run's error", async () => {
    render(<CaseLawStatusPage />);
    await screen.findByRole("heading", { name: "Recent ingestion runs" });
    const headers = Array.from(document.querySelectorAll("th"), (cell) => cell.textContent);
    expect(headers.slice(-3)).toEqual(["Added", "Removed", "Current through"]);
    // Each row's cells: Run, Finished, Type, Status, Saved, Skipped, Added, Removed, Current through.
    function cellsOf(runId: number) {
      const row = screen.getByText(`#${runId}`).closest("tr");
      return Array.from(row!.querySelectorAll("td"), (cell) => cell.textContent);
    }
    const succeeded = cellsOf(330);
    expect(succeeded[3]).toBe("succeeded");
    expect(succeeded.slice(-3)).toEqual(["18", "0", "October 2, 2026, the newest opinion's date"]);
    const failed = cellsOf(329);
    expect(failed[3]).toBe(
      "failed: adding new opinions: CourtListenerError: COURTLISTENER_API_TOKEN is missing from .env",
    );
    expect(failed.slice(-3)).toEqual(["—", "—", "—"]);
    // A run listed without the new fields still renders, with dashes.
    expect(cellsOf(300).slice(-3)).toEqual(["—", "—", "—"]);
  });

  it("shows the next scheduled refresh and the last successful one above the runs table", async () => {
    render(<CaseLawStatusPage />);
    await screen.findByRole("heading", { name: "Recent ingestion runs" });
    const line = paragraph(
      "Next scheduled refresh: December 1, 2026. The refresh runs on the first day of each " +
        "month. Last successful refresh: November 11, 2026.",
    );
    expect(line).not.toBeNull();
    // Above the runs table, the first table of the page.
    expect(line!.compareDocumentPosition(screen.getAllByRole("table")[0])).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );
  });

  it("says that no refresh has succeeded yet when there is no last success", async () => {
    answer({ ...EMPTY_STATUS, last_succeeded_at: null });
    render(<CaseLawStatusPage />);
    await screen.findByRole("heading", { name: "Recent ingestion runs" });
    expect(
      paragraph(
        "Next scheduled refresh: December 1, 2026. The refresh runs on the first day of each " +
          "month. No refresh has succeeded yet.",
      ),
    ).not.toBeNull();
  });

  it("still renders a response without the refresh schedule, with no schedule line", async () => {
    // As the API answered before T-132: undefined is what the page reads for a field left out.
    answer({ ...STATUS, next_scheduled_at: undefined, last_succeeded_at: undefined });
    render(<CaseLawStatusPage />);
    await screen.findByRole("heading", { name: "Recent ingestion runs" });
    expect(screen.queryByText(/Next scheduled refresh/)).toBeNull();
    screen.getByText("#331");
  });

  it("runs the test query on the case law and lists what it found", async () => {
    render(<CaseLawStatusPage />);
    const box = await screen.findByLabelText("Words to search for");
    fireEvent.change(box, { target: { value: "unpaid rent" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await screen.findByText("Hunter Warfield, Inc. v. Alexandra Mai");
    expect(mocks.apiRequest).toHaveBeenCalledWith(
      "/admin/case-law-status/search?q=unpaid%20rent",
      "test-token",
    );
  });

  it("shows a malformed sample skipped, with its reason", async () => {
    render(<CaseLawStatusPage />);
    await screen.findByRole("option", { name: "Malformed: no decision date" });
    fireEvent.click(screen.getByRole("button", { name: "Check" }));
    await screen.findByText(/Skipped: malformed \(missing decision date\)/);
  });

  it("checks every sample and carries on past the skipped one", async () => {
    render(<CaseLawStatusPage />);
    await screen.findByRole("option", { name: "Malformed: no decision date" });
    fireEvent.click(screen.getByRole("button", { name: "Check all samples" }));
    await screen.findByText("2 checked · 1 skipped · 1 would be saved");
    screen.getByText(/Would save 1 chunk of Aegean LLC v. Taggart/);
  });
});
