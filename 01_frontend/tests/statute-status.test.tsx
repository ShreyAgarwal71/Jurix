import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import StatuteStatusPage from "../src/app/admin/statute-status/page";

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

// What GET /admin/statute-status answered on the full statute corpus, cut to two samples.
const STATUS = {
  section_count: 126863,
  chunk_count: 187828,
  last_run_at: "2026-10-03T03:25:01Z",
  jurisdictions: [
    {
      jurisdiction: "US-FED",
      section_count: 50982,
      chunk_count: 102396,
      sources: [
        {
          source_name: "uscode.house.gov 119-102not101",
          chunk_count: 99205,
          last_run_at: "2026-10-03T03:25:01Z",
        },
        {
          source_name: "uscode.house.gov 119-36",
          chunk_count: 1217,
          last_run_at: "2026-10-03T02:50:17Z",
        },
        {
          source_name: "uscode.house.gov 119-59",
          chunk_count: 1974,
          last_run_at: "2026-10-03T02:51:29Z",
        },
      ],
    },
    {
      jurisdiction: "US-IN",
      section_count: 75881,
      chunk_count: 85432,
      sources: [
        {
          source_name: "iga.in.gov 2026",
          chunk_count: 85432,
          last_run_at: "2026-10-03T01:51:00Z",
        },
      ],
    },
  ],
  samples: [
    {
      source_id: "190039",
      jurisdiction: "US-FED",
      citation: "50 U.S.C. § 4852",
      title: "Assistant Secretaries of Commerce",
    },
    {
      source_id: "190038",
      jurisdiction: "US-FED",
      citation: "50 U.S.C. § 4851",
      title: "Under Secretary of Commerce for Industry and Security",
    },
  ],
  disclaimer: "Research, not legal advice.",
};

// Three statute runs as GET /admin/statute-status lists them under recent_runs (T-131), newest
// first: a succeeded refresh, a failed one, and an older run that never counted its sections.
const RUNS = [
  {
    run_id: 412,
    source_name: "uscode.house.gov 119-138",
    status: "succeeded",
    started_at: "2026-11-12T03:00:00Z",
    finished_at: "2026-11-12T03:40:00Z",
    sections_added: 1204,
    sections_removed: 3,
    current_through: "release point 119-138 (November 3, 2026)",
    error: null,
  },
  {
    run_id: 411,
    source_name: "iga.in.gov 2026",
    status: "failed",
    started_at: "2026-11-12T02:00:00Z",
    finished_at: "2026-11-12T02:01:00Z",
    sections_added: null,
    sections_removed: null,
    current_through: null,
    error: "downloading the Indiana Code: OSError: Could not fetch https://iga.in.gov/ic/2026/2026-Indiana-Code-html.zip: timed out",
  },
  {
    run_id: 300,
    source_name: "uscode.house.gov 119-102not101",
    status: "succeeded",
    started_at: "2026-10-03T02:52:00Z",
    finished_at: "2026-10-03T03:25:01Z",
    sections_added: null,
    sections_removed: null,
    current_through: "release point 119-102not101",
    error: null,
  },
];

// The cells of the Refresh runs table's row for `runId`, as the reader sees them.
function runCells(runId: number) {
  const row = screen.getByText(RUNS.find((run) => run.run_id === runId)!.source_name).closest("tr");
  return Array.from(row!.querySelectorAll("td"), (cell) => cell.textContent);
}

// The refresh schedule as the API sends it since T-132. Midday UTC, so the dates read the same in
// every time zone of the Americas, where the tests run.
const SCHEDULE = {
  next_scheduled_at: "2026-12-01T08:00:00Z",
  last_succeeded_at: "2026-11-11T12:00:00Z",
};
const SCHEDULE_LINE =
  "Next scheduled refresh: December 1, 2026. The refresh runs on the first day of each month. " +
  "Last successful refresh: November 11, 2026.";

// The paragraph whose whole text is `text` (the dates sit in their own <time> elements).
function paragraph(text: string) {
  return screen.queryByText((_, element) => element?.tagName === "P" && element.textContent === text);
}

// Answers /auth/me with ADMIN and the status request with `status`.
function answer(status: object) {
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path === "/auth/me") return ADMIN;
    if (path === "/admin/statute-status") return status;
    throw new Error(`Unexpected request: ${path}`);
  });
}

// What GET /auth/me answers for an administrator (test data, not a real account).
const ADMIN = {
  id: 1,
  clerk_user_id: "user_test_admin",
  email: "admin@example.com",
  role: "admin",
};

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mocks.signedIn = true;
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path === "/auth/me") return ADMIN;
    if (path === "/admin/statute-status") return STATUS;
    throw new Error(`Unexpected request: ${path}`);
  });
});

describe("statute status page", () => {
  it("shows an admin the counts, the jurisdictions, the last run and the samples", async () => {
    render(<StatuteStatusPage />);
    await screen.findByRole("heading", { name: "Totals" });
    // getByText throws, and so fails the test, when no element on the page has the text.
    screen.getByText("126,863");
    screen.getByText("187,828");
    screen.getByText("US-FED, US-IN");
    // The totals and the newest federal source both show the last run, 03:25:01 UTC.
    const lastRuns = document.querySelectorAll('time[datetime="2026-10-03T03:25:01Z"]');
    expect(lastRuns.length).toBe(2);
    screen.getByText(/uscode\.house\.gov 119-102not101: 99,205 chunks/);
    screen.getByText(/iga\.in\.gov 2026: 85,432 chunks/);
    screen.getByText(/50 U\.S\.C\. § 4852/);
    expect(mocks.apiRequest).toHaveBeenCalledWith("/auth/me", "test-token");
    expect(mocks.apiRequest).toHaveBeenCalledWith("/admin/statute-status", "test-token");
  });

  it("still renders a response without recent_runs, with no runs listed", async () => {
    // STATUS has no recent_runs, as the API answered before T-131.
    render(<StatuteStatusPage />);
    await screen.findByRole("heading", { name: "Refresh runs" });
    screen.getByText("No runs recorded yet.");
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("lists the refresh runs with their outcome, counts and current-through label", async () => {
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === "/auth/me") return ADMIN;
      if (path === "/admin/statute-status") return { ...STATUS, recent_runs: RUNS };
      throw new Error(`Unexpected request: ${path}`);
    });
    render(<StatuteStatusPage />);
    await screen.findByRole("heading", { name: "Refresh runs" });
    const headers = Array.from(document.querySelectorAll("th"), (cell) => cell.textContent);
    expect(headers).toEqual(["Started", "Source", "Outcome", "Added", "Removed", "Current through"]);
    // Index 0 is the start time, which depends on the machine's time zone.
    expect(runCells(412).slice(1)).toEqual([
      "uscode.house.gov 119-138",
      "Succeeded",
      "1,204",
      "3",
      "release point 119-138 (November 3, 2026)",
    ]);
    expect(runCells(411).slice(1)).toEqual([
      "iga.in.gov 2026",
      "Failed: downloading the Indiana Code: OSError: Could not fetch https://iga.in.gov/ic/2026/2026-Indiana-Code-html.zip: timed out",
      "—",
      "—",
      "—",
    ]);
    // A succeeded run that never counted its sections shows a dash, not 0.
    expect(runCells(300).slice(3)).toEqual(["—", "—", "release point 119-102not101"]);
    expect(document.querySelector('time[datetime="2026-11-12T03:00:00Z"]')).not.toBeNull();
  });

  it("shows the next scheduled refresh and the last successful one above the runs table", async () => {
    answer({ ...STATUS, ...SCHEDULE, recent_runs: RUNS });
    render(<StatuteStatusPage />);
    await screen.findByRole("heading", { name: "Refresh runs" });
    const line = paragraph(SCHEDULE_LINE);
    expect(line).not.toBeNull();
    // Above the table, inside the runs section.
    expect(line!.compareDocumentPosition(screen.getByRole("table"))).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );
    expect(line!.querySelector('time[datetime="2026-12-01T08:00:00Z"]')).not.toBeNull();
  });

  it("says that no refresh has succeeded yet when there is no last success", async () => {
    answer({ ...STATUS, ...SCHEDULE, last_succeeded_at: null });
    render(<StatuteStatusPage />);
    await screen.findByRole("heading", { name: "Refresh runs" });
    expect(
      paragraph(
        "Next scheduled refresh: December 1, 2026. The refresh runs on the first day of each " +
          "month. No refresh has succeeded yet.",
      ),
    ).not.toBeNull();
  });

  it("still renders a response without the refresh schedule, with no schedule line", async () => {
    // STATUS has neither field, as the API answered before T-132.
    render(<StatuteStatusPage />);
    await screen.findByRole("heading", { name: "Refresh runs" });
    expect(screen.queryByText(/Next scheduled refresh/)).toBeNull();
    screen.getByText("126,863");
  });

  it("tells a signed-in user without the admin role, and never asks for the status", async () => {
    // Any other request would get the report, so a second call would show up below.
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === "/auth/me") return { ...ADMIN, role: "user" };
      return STATUS;
    });
    render(<StatuteStatusPage />);
    await screen.findByText("This page is for Jurix administrators.");
    expect(mocks.apiRequest).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("heading", { name: "Totals" })).toBeNull();
  });

  it("asks a signed-out visitor to sign in and calls nothing", () => {
    mocks.signedIn = false;
    render(<StatuteStatusPage />);
    const link = screen.getByRole("link", { name: "Sign in" });
    expect(link.getAttribute("href")).toBe("/authentication/sign-in");
    expect(mocks.apiRequest).not.toHaveBeenCalled();
  });

  it("shows the API's message when the account check fails", async () => {
    const message = "Accept the current research terms to continue.";
    mocks.apiRequest.mockRejectedValue(new Error(message));
    render(<StatuteStatusPage />);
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
    render(<StatuteStatusPage />);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(message);
    expect(screen.queryByText("Loading the statute status…")).toBeNull();
    expect(screen.queryByRole("heading", { name: "Totals" })).toBeNull();
  });
});
