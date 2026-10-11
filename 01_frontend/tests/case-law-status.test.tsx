import { cleanup, render, screen } from "@testing-library/react";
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
vi.mock("../src/lib/api", () => ({ apiRequest: mocks.apiRequest }));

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
    },
    {
      source_id: "4577879",
      jurisdiction: "US-IN",
      title: "Lisa Livingston v. State of Indiana",
      citation: "113 N.E.3d 611",
      court_name: "Indiana Supreme Court",
      decision_date: "2018-12-28",
    },
  ],
  disclaimer: "Research, not legal advice.",
  case_treatment_notice:
    "Jurix does not verify whether a cited case has been overruled or superseded.",
};

// The same response when nothing has been ingested yet.
const EMPTY_STATUS = {
  ...STATUS,
  opinion_count: 0,
  chunk_count: 0,
  last_run_at: null,
  jurisdictions: [],
  samples: [],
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
});
