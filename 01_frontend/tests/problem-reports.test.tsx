import "@testing-library/jest-dom/vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ReportProblemButton } from "../src/app/components/report-problem";
import { MyProblemReports } from "../src/app/settings/my-reports";
import AdminReportsPage from "../src/app/admin/problem-reports/page";
import { ApiError } from "../src/lib/api";
import { REPORTS_CHANGED } from "../src/lib/problem-reports";
import {
  clearLastFailure,
  getLastFailure,
  recordFailure,
} from "../src/lib/failure-context";
import { historyTime } from "../src/lib/research-history";

const mocks = vi.hoisted(() => ({
  api: vi.fn(),
  token: vi.fn(async () => "token"),
  signedIn: true,
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    isLoaded: true,
    isSignedIn: mocks.signedIn,
    userId: mocks.signedIn ? "owner" : null,
    getToken: mocks.token,
  }),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));

vi.mock("../src/lib/api", async (original) => ({
  ...(await original<typeof import("../src/lib/api")>()),
  apiRequest: mocks.api,
}));

const row = {
  report_id: "report-1",
  reference: "R-123",
  status: "open",
  description: "The risk labels stopped loading.",
  received_at: "2026-12-01T12:00:00Z",
  resolved_at: null,
  page_address: "/documents/lease",
  occurred_at: "2026-12-01T11:59:00Z",
  browser: "Test browser",
  last_failure: null,
};

// The <time> element shown next to a label, or null when there is none.
function timeFor(label: string) {
  return screen
    .getByText(label, { selector: "dt" })
    .nextElementSibling?.querySelector("time") ?? null;
}

function openForm() {
  render(<ReportProblemButton />);

  fireEvent.click(
    screen.getByRole("button", {
      name: "Report a problem",
    }),
  );
}

afterEach(cleanup);

beforeEach(() => {
  vi.clearAllMocks();
  clearLastFailure();
  mocks.signedIn = true;

  window.history.replaceState({}, "", "/documents/lease?token=secret#private");

  Object.defineProperty(HTMLDialogElement.prototype, "showModal", {
    configurable: true,
    value() {
      this.setAttribute("open", "");
    },
  });

  Object.defineProperty(HTMLDialogElement.prototype, "close", {
    configurable: true,
    value() {
      this.removeAttribute("open");
      this.dispatchEvent(new Event("close"));
    },
  });

  mocks.api.mockResolvedValue({
    report_id: "report-1",
    reference: "R-123",
    status: "open",
    received_at: row.received_at,
  });
});

it("shows captured context, removes query/fragment values and confirms the reference", async () => {
  recordFailure("classification_timeout", "req-123");
  const failure = getLastFailure();

  openForm();

  expect(screen.getByText("/documents/lease")).toBeVisible();
  expect(screen.getByText("classification_timeout")).toBeVisible();
  expect(screen.getByText("req-123")).toBeVisible();
  expect(screen.queryByText(/token=secret/)).toBeNull();

  fireEvent.change(screen.getByLabelText("Description"), {
    target: {
      value: "  The labels stopped loading.  ",
    },
  });

  fireEvent.click(
    screen.getByRole("button", {
      name: "Send report",
    }),
  );

  await screen.findByText("Report sent. Reference R-123.");

  const sent = JSON.parse(mocks.api.mock.calls[0][2].body);

  expect(sent).toMatchObject({
    page_address: "/documents/lease",
    description: "The labels stopped loading.",
    last_failure: failure,
    browser: navigator.userAgent,
  });
  expect(sent.occurred_at).toMatch(/Z$/);
  expect(Object.keys(sent).sort()).toEqual([
    "browser",
    "description",
    "last_failure",
    "occurred_at",
    "page_address",
  ]);
});

it("shows the form's times in the reader's own time and sends the ISO text", async () => {
  recordFailure("classification_timeout", "req-123");
  const failure = getLastFailure()!;

  openForm();

  const time = timeFor("Time")!;
  expect(time.dateTime).toMatch(/Z$/);
  expect(time.textContent).toBe(historyTime(time.dateTime));

  const failed = timeFor("Last failed request time")!;
  expect(failed.dateTime).toBe(failure.occurred_at);
  expect(failed.textContent).toBe(historyTime(failure.occurred_at));

  fireEvent.change(screen.getByLabelText("Description"), {
    target: { value: "The labels stopped loading." },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send report" }));

  await screen.findByText("Report sent. Reference R-123.");

  const sent = JSON.parse(mocks.api.mock.calls[0][2].body);
  expect(sent.occurred_at).toBe(time.dateTime);
  expect(sent.last_failure.occurred_at).toBe(failure.occurred_at);
});

it("blocks invalid description lengths without losing the text or sending anything", () => {
  openForm();

  for (const value of ["too short", "🏠".repeat(2001)]) {
    fireEvent.change(screen.getByLabelText("Description"), {
      target: { value },
    });

    fireEvent.click(
      screen.getByRole("button", {
        name: "Send report",
      }),
    );

    expect(screen.getByRole("alert")).toHaveTextContent("between 10 and 2,000");
    expect(screen.getByLabelText("Description")).toHaveValue(value);
  }

  expect(mocks.api).not.toHaveBeenCalled();
});

it("accepts 2,000 Unicode characters and sends null when no failure was recorded", async () => {
  openForm();

  fireEvent.change(screen.getByLabelText("Description"), {
    target: {
      value: "🏠".repeat(2000),
    },
  });

  fireEvent.click(
    screen.getByRole("button", {
      name: "Send report",
    }),
  );

  await screen.findByText("Report sent. Reference R-123.");

  expect(JSON.parse(mocks.api.mock.calls[0][2].body).last_failure).toBeNull();
});

it("preserves the original context and draft if sending fails", async () => {
  recordFailure("extraction_timeout", "original-request");

  mocks.api.mockImplementation(async () => {
    recordFailure("network_error", null);
    throw new ApiError("Could not send report", 503);
  });

  openForm();

  fireEvent.change(screen.getByLabelText("Description"), {
    target: {
      value: "My extracted facts did not load.",
    },
  });

  fireEvent.click(
    screen.getByRole("button", {
      name: "Send report",
    }),
  );

  await screen.findByText("Could not send report");

  expect(screen.getByLabelText("Description")).toHaveValue(
    "My extracted facts did not load.",
  );
  expect(screen.getByText("original-request")).toBeVisible();
  expect(screen.queryByText(/Report sent/)).toBeNull();
});

it("opens context on signed-out pages but requires sign-in to submit", () => {
  mocks.signedIn = false;
  openForm();

  expect(screen.getByRole("dialog")).toBeVisible();
  expect(
    screen.getByRole("button", {
      name: "Send report",
    }),
  ).toBeDisabled();
  expect(
    screen.getByRole("link", {
      name: /Sign in to send/,
    }),
  ).toHaveAttribute("href", "/authentication/sign-in");
  expect(mocks.api).not.toHaveBeenCalled();
});

it("lists the reporter's statuses and pages through their reports", async () => {
  mocks.api
    .mockResolvedValueOnce({
      reports: [row],
      next_cursor: "report-1",
    })
    .mockResolvedValueOnce({
      reports: [
        {
          ...row,
          report_id: "report-2",
          reference: "R-122",
          status: "resolved",
          resolved_at: row.received_at,
        },
      ],
      next_cursor: null,
    });

  render(<MyProblemReports />);

  await screen.findByText("R-123");
  expect(screen.getByText("Open")).toBeVisible();

  fireEvent.click(
    screen.getByRole("button", {
      name: "Load more reports",
    }),
  );

  await screen.findByText("R-122");

  expect(screen.getAllByText("Resolved")[0]).toBeVisible();
  expect(mocks.api.mock.calls[1][0]).toBe(
    "/problem-reports/mine?limit=20&cursor=report-1",
  );
});

it("shows admin context and removes a resolved report from the open list", async () => {
  mocks.api
    .mockResolvedValueOnce({
      reports: [row],
      next_cursor: null,
    })
    .mockResolvedValueOnce({
      ...row,
      status: "resolved",
      resolved_at: row.received_at,
    })
    .mockResolvedValueOnce({
      reports: [],
      next_cursor: null,
    });

  render(<AdminReportsPage />);

  await screen.findByText("R-123");

  expect(screen.getByText("Test browser")).toBeVisible();

  fireEvent.click(
    screen.getByRole("button", {
      name: "Mark R-123 resolved",
    }),
  );

  await screen.findByText("R-123 resolved.");
  await screen.findByText("No reports match this status.");

  expect(mocks.api).toHaveBeenCalledWith(
    "/admin/problem-reports/report-1",
    "token",
    {
      method: "PATCH",
      body: JSON.stringify({
        status: "resolved",
      }),
    },
  );

  expect(
    screen.queryByRole("button", {
      name: "Mark R-123 resolved",
    }),
  ).toBeNull();
});

it("shows the admin list's client times in the reader's own time", async () => {
  const failedAt = "2026-12-01T11:58:00Z";
  mocks.api.mockResolvedValueOnce({
    reports: [
      {
        ...row,
        last_failure: {
          code: "classification_timeout",
          request_id: "req-123",
          occurred_at: failedAt,
        },
      },
    ],
    next_cursor: null,
  });

  render(<AdminReportsPage />);

  await screen.findByText("R-123");

  const client = timeFor("Client time")!;
  expect(client.dateTime).toBe(row.occurred_at);
  expect(client.textContent).toBe(historyTime(row.occurred_at));

  const failed = timeFor("Last failed request time")!;
  expect(failed.dateTime).toBe(failedAt);
  expect(failed.textContent).toBe(historyTime(failedAt));
});

it("shows failed resolve errors while retaining the open report", async () => {
  mocks.api
    .mockResolvedValueOnce({
      reports: [row],
      next_cursor: null,
    })
    .mockRejectedValueOnce(new ApiError("Resolve failed", 503));

  render(<AdminReportsPage />);

  await screen.findByText("R-123");

  fireEvent.click(
    screen.getByRole("button", {
      name: "Mark R-123 resolved",
    }),
  );

  await screen.findByText("Resolve failed");

  expect(
    screen.getByRole("button", {
      name: "Mark R-123 resolved",
    }),
  ).toBeEnabled();
});

it("keeps the admin list on screen while a window focus reads it again", async () => {
  let finish: (value: unknown) => void = () => {};
  mocks.api
    .mockResolvedValueOnce({ reports: [row], next_cursor: null })
    .mockImplementationOnce(() => new Promise((resolve) => (finish = resolve)));

  render(<AdminReportsPage />);

  await screen.findByText("R-123");

  fireEvent.focus(window);

  await waitFor(() => expect(mocks.api).toHaveBeenCalledTimes(2));
  expect(screen.getByText("R-123")).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Mark R-123 resolved" }),
  ).toBeInTheDocument();

  finish({
    reports: [{ ...row, report_id: "report-2", reference: "R-124" }],
    next_cursor: null,
  });

  await screen.findByText("R-124");
  expect(screen.queryByText("R-123")).toBeNull();
});

it("keeps My reports on screen while a sent report reads it again", async () => {
  let finish: (value: unknown) => void = () => {};
  mocks.api
    .mockResolvedValueOnce({ reports: [row], next_cursor: null })
    .mockImplementationOnce(() => new Promise((resolve) => (finish = resolve)));

  render(<MyProblemReports />);

  await screen.findByText("R-123");

  window.dispatchEvent(new Event(REPORTS_CHANGED));

  await waitFor(() => expect(mocks.api).toHaveBeenCalledTimes(2));
  expect(screen.getByText("R-123")).toBeInTheDocument();

  finish({
    reports: [{ ...row, report_id: "report-2", reference: "R-124" }],
    next_cursor: null,
  });

  await screen.findByText("R-124");
  expect(screen.queryByText("R-123")).toBeNull();
});

it("clears a failed load's error when a focus refresh succeeds", async () => {
  mocks.api
    .mockRejectedValueOnce(new ApiError("Reports could not be loaded", 503))
    .mockResolvedValueOnce({ reports: [row], next_cursor: null });

  render(<AdminReportsPage />);

  await screen.findByText("Reports could not be loaded");

  fireEvent.focus(window);

  await screen.findByText("R-123");
  expect(screen.queryByText("Reports could not be loaded")).toBeNull();
});

it("filters admin reports and shows the admin rejection to a normal user", async () => {
  mocks.api.mockResolvedValueOnce({
    reports: [],
    next_cursor: null,
  });

  render(<AdminReportsPage />);

  await screen.findByText("No reports match this status.");

  mocks.api.mockRejectedValueOnce(
    new ApiError("Administrator access is required.", 403, "admin_required"),
  );

  fireEvent.change(screen.getByLabelText("Report status"), {
    target: {
      value: "resolved",
    },
  });

  await waitFor(() =>
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Administrator access is required.",
    ),
  );

  expect(mocks.api.mock.calls[1][0]).toBe(
    "/admin/problem-reports?limit=20&status=resolved",
  );
});

it("includes My reports in the real Settings page", async () => {
  mocks.api.mockImplementation(async (path: string) =>
    path === "/users/me"
      ? {
          email: "owner@example.test",
          display_name: "Owner",
          default_jurisdiction: null,
          theme: "system",
          walkthrough_seen: true,
          history_paused: false,
          answer_style: "detailed",
        }
      : {
          reports: [row],
          next_cursor: null,
        },
  );

  const { default: SettingsPage } = await import("../src/app/settings/page");

  render(<SettingsPage />);

  await screen.findByRole("heading", {
    name: "My reports",
  });

  expect(await screen.findByText("R-123")).toBeVisible();
});
