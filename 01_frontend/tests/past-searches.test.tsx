import "@testing-library/jest-dom/vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import HistoryPage from "../src/app/research/history/page";
import SavedAnswerPage from "../src/app/research/history/answer/[answerId]/page";
import { HistoryComparison } from "../src/app/research/history/comparison";
import { SiteHeader } from "../src/app/components/site-header";
import { ApiError } from "../src/lib/api";
import {
  historyHref,
  type HistoryEntry,
  type HistoryRerun,
} from "../src/lib/research-history";

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "token"),
  apiRequest: vi.fn(),
  signedIn: true,
  userId: "user-one",
  signOut: vi.fn(),
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    isLoaded: true,
    isSignedIn: mocks.signedIn,
    userId: mocks.userId,
    getToken: mocks.getToken,
  }),
  useClerk: () => ({
    signOut: mocks.signOut,
  }),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/research/history",
  useParams: () => ({ answerId: "answer-1" }),
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));

vi.mock("../src/lib/api", async (original) => ({
  ...(await original<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
}));

const ROW: HistoryEntry = {
  query_id: "q1",
  jurisdiction: "US-IN",
  issue_category: "housing",
  description: "First line\nSecond line",
  description_first_line: "First line",
  created_at: "2026-11-20T18:00:00Z",
  facts_status: "confirmed",
  outcome: "answered",
  latest_retrieval_id: "old",
  latest_answer_id: "answer-1",
  saved_in_matters: [],
  open_target: {
    kind: "answer",
    resource_id: "answer-1",
  },
};

const HIT = {
  rank: 1,
  source_id: "a",
  title: "Law A",
  citation: "Code A",
  excerpt: "Original passage",
};

const ORIGINAL = {
  query_id: "q1",
  retrieval_id: "old",
  jurisdiction: "US-IN",
  issue_category: "housing",
  status: "results_found" as const,
  hits: [HIT],
  case_treatment_notice: "Case treatment is not verified.",
};

const RERUN: HistoryRerun = {
  original_retrieval: ORIGINAL,
  new_retrieval: {
    ...ORIGINAL,
    retrieval_id: "new",
    hits: [
      {
        ...HIT,
        rank: 2,
        excerpt: "Revised passage",
      },
      {
        ...HIT,
        rank: 1,
        source_id: "b",
        title: "Law B",
        citation: "Code B",
      },
    ],
  },
  comparison: {
    unchanged: false,
    changes: [
      {
        source_id: "a",
        kind: "moved",
        old_rank: 1,
        new_rank: 2,
      },
      {
        source_id: "a",
        kind: "changed",
        old_rank: 1,
        new_rank: 2,
      },
      {
        source_id: "b",
        kind: "appeared",
        old_rank: null,
        new_rank: 1,
      },
    ],
  },
};

// jsdom has no scrollIntoView; the comparison scrolls itself into view.
const scrollIntoView = vi.fn();

beforeEach(() => {
  vi.clearAllMocks();
  Element.prototype.scrollIntoView = scrollIntoView;
  mocks.signedIn = true;
  mocks.userId = "user-one";

  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path.includes("/rerun")) return RERUN;

    return {
      queries: [ROW],
      next_cursor: null,
    };
  });
});

afterEach(() => {
  cleanup();
  Reflect.deleteProperty(Element.prototype, "scrollIntoView");
});

it("shows date, scope, first line, outcome and saved-answer Open link", async () => {
  render(<HistoryPage />);

  expect(await screen.findByText("First line")).toBeInTheDocument();
  expect(screen.queryByText("Second line")).not.toBeInTheDocument();
  expect(
    screen.getByText("Indiana + federal law · Housing"),
  ).toBeInTheDocument();
  expect(screen.getByText("Answered")).toBeInTheDocument();

  expect(document.querySelector("time")).toHaveAttribute(
    "dateTime",
    ROW.created_at,
  );

  expect(
    screen.getByRole("link", {
      name: "Open: First line",
    }),
  ).toHaveAttribute("href", "/research/history/answer/answer-1");
});

it("uses stored result and intake targets with encoded IDs", () => {
  expect(
    historyHref({
      ...ROW,
      open_target: {
        kind: "results",
        resource_id: "a/b",
      },
    }),
  ).toBe("/research/results?query_id=q1&retrieval_id=a%2Fb");

  expect(
    historyHref({
      ...ROW,
      open_target: {
        kind: "intake",
        resource_id: "a/b",
      },
    }),
  ).toBe("/research/review/a%2Fb");
});

it("loads subsequent pages without losing the first page", async () => {
  mocks.apiRequest.mockResolvedValueOnce({
    queries: [ROW],
    next_cursor: "next/1",
  });

  mocks.apiRequest.mockResolvedValueOnce({
    queries: [
      {
        ...ROW,
        query_id: "q2",
        description_first_line: "Older request",
        outcome: "no_answer",
      },
    ],
    next_cursor: null,
  });

  render(<HistoryPage />);

  fireEvent.click(
    await screen.findByRole("button", {
      name: "Load more searches",
    }),
  );

  expect(await screen.findByText("Older request")).toBeInTheDocument();
  expect(screen.getByText("First line")).toBeInTheDocument();
  expect(screen.getByText("No answer")).toBeInTheDocument();

  expect(mocks.apiRequest).toHaveBeenCalledWith(
    "/research/queries?cursor=next%2F1",
    "token",
    { cache: "no-store" },
  );
});

it("shows the empty state and a new-request link", async () => {
  mocks.apiRequest.mockResolvedValue({
    queries: [],
    next_cursor: null,
  });

  render(<HistoryPage />);

  expect(
    await screen.findByText("You have no past searches yet."),
  ).toBeInTheDocument();

  expect(
    screen.getByRole("link", {
      name: "Start a new research request",
    }),
  ).toHaveAttribute("href", "/research");
});

it("keeps unfinished requests visible and disables their rerun", async () => {
  mocks.apiRequest.mockResolvedValue({
    queries: [
      {
        ...ROW,
        facts_status: "not_extracted",
        outcome: "not_finished",
        open_target: {
          kind: "intake",
          resource_id: "q1",
        },
      },
    ],
    next_cursor: null,
  });

  render(<HistoryPage />);

  expect(await screen.findByText("Not finished")).toBeInTheDocument();

  expect(
    screen.getByRole("button", {
      name: "Run again: First line",
    }),
  ).toBeDisabled();

  expect(
    screen.getByRole("link", {
      name: "Open: First line",
    }),
  ).toHaveAttribute("href", "/research/review/q1");
});

it("runs again once and displays original and new passages in separate columns", async () => {
  render(<HistoryPage />);

  const button = await screen.findByRole("button", {
    name: "Run again: First line",
  });

  fireEvent.click(button);
  fireEvent.click(button);

  const original = await screen.findByRole("region", {
    name: "Original results",
  });
  const next = screen.getByRole("region", {
    name: "New results",
  });

  expect(within(original).getByText("Original passage")).toBeInTheDocument();
  expect(within(next).getByText("Revised passage")).toBeInTheDocument();
  expect(within(next).getByText("Appeared")).toBeInTheDocument();
  expect(within(original).getByText("Passage changed")).toBeInTheDocument();
  expect(within(next).getByText("Moved: #1 → #2")).toBeInTheDocument();

  expect(
    mocks.apiRequest.mock.calls.filter(([path]) => path.includes("/rerun")),
  ).toHaveLength(1);

  expect(mocks.apiRequest).toHaveBeenCalledWith(
    "/research/queries/q1/rerun",
    "token",
    { method: "POST" },
  );
});

it("marks disappeared sources on the original and says when results are unchanged", () => {
  const result: HistoryRerun = {
    ...RERUN,
    new_retrieval: {
      ...ORIGINAL,
      hits: [],
    },
    comparison: {
      unchanged: false,
      changes: [
        {
          source_id: "a",
          kind: "disappeared",
          old_rank: 1,
          new_rank: null,
        },
      ],
    },
  };

  const { rerender } = render(
    <HistoryComparison result={result} description="First line" />,
  );

  expect(screen.getByText("Disappeared")).toBeInTheDocument();

  rerender(
    <HistoryComparison
      result={{
        ...RERUN,
        comparison: {
          unchanged: true,
          changes: [],
        },
      }}
      description="First line"
    />,
  );

  expect(
    screen.getByText("Same results as the original run"),
  ).toBeInTheDocument();
});

it("handles missing original results", () => {
  render(
    <HistoryComparison
      result={{
        ...RERUN,
        original_retrieval: null,
      }}
      description="First line"
    />,
  );

  expect(
    screen.getByText("No earlier results were stored for this request."),
  ).toBeInTheDocument();
});

it("does not fetch private history while signed out", () => {
  mocks.signedIn = false;

  render(<HistoryPage />);

  expect(
    screen.getByRole("link", {
      name: "Sign in to see your past searches",
    }),
  ).toBeInTheDocument();

  expect(mocks.apiRequest).not.toHaveBeenCalled();
});

it("clears rendered private history when the identity changes", async () => {
  const { rerender } = render(<HistoryPage />);

  await screen.findByText("First line");

  mocks.signedIn = false;
  rerender(<HistoryPage />);

  expect(screen.queryByText("First line")).not.toBeInTheDocument();
});

it("links to terms on a terms failure", async () => {
  mocks.apiRequest.mockRejectedValue(
    new ApiError("Accept the terms", 403, "terms_acceptance_required"),
  );

  render(<HistoryPage />);

  expect(
    await screen.findByRole("link", {
      name: "Open the research terms",
    }),
  ).toHaveAttribute("href", "/terms");
});

it("preserves the list when a rerun returns an ownership/not-found failure", async () => {
  render(<HistoryPage />);

  const button = await screen.findByRole("button", {
    name: "Run again: First line",
  });

  mocks.apiRequest.mockRejectedValueOnce(
    new ApiError("Research request not found.", 404, "query_not_found"),
  );

  fireEvent.click(button);

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Research request not found.",
  );

  expect(screen.getByText("First line")).toBeInTheDocument();

  expect(
    screen.queryByRole("region", {
      name: "New results",
    }),
  ).not.toBeInTheDocument();
});

it("opens saved answers by GET without generating again", async () => {
  mocks.apiRequest.mockResolvedValue({
    answer_id: "answer-1",
    query_id: "q1",
    retrieval_id: "old",
    status: "answered",
    word_count: 3,
    sentences: [
      {
        sentence_id: "s1",
        text: "Saved answer text.",
        citations: [
          {
            citation_number: 1,
            source_id: "law/1",
            citation: "Code A",
          },
        ],
      },
    ],
    validation_report: null,
    validation_version: "legacy",
    case_treatment_notice: "Case treatment notice.",
  });

  render(<SavedAnswerPage />);

  expect(await screen.findByText("Saved answer text.")).toBeInTheDocument();

  expect(
    screen.getByRole("link", {
      name: "Source 1: Code A",
    }),
  ).toHaveAttribute("href", "/sources/law%2F1?retrieval_id=old");

  expect(mocks.apiRequest).toHaveBeenCalledWith("/answers/answer-1", "token", {
    cache: "no-store",
  });

  expect(
    mocks.apiRequest.mock.calls.some(([path]) => path === "/research/generate"),
  ).toBe(false);
});

it("adds Past searches to the header Research menu", () => {
  render(<SiteHeader />);

  fireEvent.click(screen.getByRole("button", { name: "Research menu" }));

  expect(
    screen.getByRole("link", {
      name: "Past searches",
    }),
  ).toHaveAttribute("href", "/research/history");
});

it("can retry a failed initial load", async () => {
  mocks.apiRequest.mockRejectedValueOnce(
    new ApiError("Connection failed", 0, "network_error", [], {
      retryable: true,
    }),
  );

  render(<HistoryPage />);

  await screen.findByRole("alert");

  fireEvent.click(
    screen.getByRole("button", {
      name: "Try again",
    }),
  );

  await waitFor(() =>
    expect(screen.getByText("First line")).toBeInTheDocument(),
  );
});

it("brings the comparison into view and focuses it after Run again", async () => {
  render(<HistoryPage />);

  fireEvent.click(
    await screen.findByRole("button", { name: "Run again: First line" }),
  );

  const heading = await screen.findByRole("heading", {
    name: "Compare search results",
  });
  const section = heading.closest("section");

  expect(scrollIntoView).toHaveBeenCalledWith({ block: "start" });
  expect(scrollIntoView.mock.contexts).toContain(section);
  expect(section).toHaveFocus();
});

it("shows the reference line when the list fails to load", async () => {
  mocks.apiRequest.mockRejectedValue(
    new ApiError("Past searches could not be loaded.", 503, "service_unavailable", [], {
      retryable: true,
      requestId: "req-list-1",
    }),
  );

  render(<HistoryPage />);

  expect(
    await screen.findByText("Reference: service_unavailable, request req-list-1"),
  ).toBeInTheDocument();
});

it("shows the reference line and no retry for a missing saved answer", async () => {
  mocks.apiRequest.mockRejectedValue(
    new ApiError("Answer not found.", 404, "answer_not_found", [], {
      retryable: false,
      requestId: "req-answer-1",
    }),
  );

  render(<SavedAnswerPage />);

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Answer not found.",
  );
  expect(
    screen.getByText("Reference: answer_not_found, request req-answer-1"),
  ).toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Try again" }),
  ).not.toBeInTheDocument();
});

it("retries a saved answer after a retryable failure", async () => {
  mocks.apiRequest.mockRejectedValueOnce(
    new ApiError("The request could not be completed. Try again.", 503, "service_unavailable", [], {
      retryable: true,
      requestId: "req-answer-2",
    }),
  );
  mocks.apiRequest.mockResolvedValueOnce({
    answer_id: "answer-1",
    query_id: "q1",
    retrieval_id: "old",
    status: "answered",
    word_count: 3,
    sentences: [{ sentence_id: "s1", text: "Saved answer text.", citations: [] }],
    validation_report: null,
    validation_version: "legacy",
    case_treatment_notice: "Case treatment notice.",
  });

  render(<SavedAnswerPage />);

  expect(
    await screen.findByText("Reference: service_unavailable, request req-answer-2"),
  ).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Try again" }));

  expect(await screen.findByText("Saved answer text.")).toBeInTheDocument();
});

it("links to terms on a saved-answer terms failure", async () => {
  mocks.apiRequest.mockRejectedValue(
    new ApiError("Accept the terms", 403, "terms_acceptance_required"),
  );

  render(<SavedAnswerPage />);

  expect(
    await screen.findByRole("link", { name: "Open the research terms" }),
  ).toHaveAttribute("href", "/terms");
});

it("keeps the delete dialog open on Escape while the deletion runs", async () => {
  // jsdom has no modal dialogs; open and close them by their attribute.
  const { showModal, close } = HTMLDialogElement.prototype;
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute("open");
  };

  try {
    let finish: (value: null) => void = () => {};
    render(<HistoryPage />);

    fireEvent.click(
      await screen.findByRole("button", { name: "Delete: First line" }),
    );
    mocks.apiRequest.mockImplementationOnce(
      () => new Promise((resolve) => (finish = resolve)),
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Delete research request" }),
    );
    await waitFor(() =>
      expect(mocks.apiRequest).toHaveBeenCalledWith(
        "/research/queries/q1",
        "token",
        { method: "DELETE" },
      ),
    );

    fireEvent.keyDown(
      screen.getByRole("dialog", { name: "Delete this research request?" }),
      { key: "Escape" },
    );

    expect(
      screen.getByRole("dialog", { name: "Delete this research request?" }),
    ).toBeInTheDocument();

    finish(null);

    expect(
      await screen.findByText("Research request deleted."),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("dialog", { name: "Delete this research request?" }),
    ).not.toBeInTheDocument();
  } finally {
    HTMLDialogElement.prototype.showModal = showModal;
    HTMLDialogElement.prototype.close = close;
  }
});
