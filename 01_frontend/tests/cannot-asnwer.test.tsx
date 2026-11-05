import "@testing-library/jest-dom/vitest";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import ResultsPage from "../src/app/research/results/page";
import AnswerPage from "../src/app/research/answer/page";
import ReviewPage from "../src/app/research/review/[queryId]/page";
import type { IntakeUrgency } from "../src/lib/urgency";

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(),
  api: vi.fn(),
  push: vi.fn(),
  search: "query_id=q1",
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    isLoaded: true,
    isSignedIn: true,
    userId: "owner",
    getToken: mocks.getToken,
  }),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mocks.push }),
  useSearchParams: () => new URLSearchParams(mocks.search),
  useParams: () => ({ queryId: "q1" }),
}));

vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));

vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.api,
}));

const NO_SOURCES_REASON =
  "No source in the selected scope passed the relevance gate.";

const NO_SUPPORT_REASON =
  "Sources were found, but no sentence passed the answer checks.";

const NO_SUPPORT_MESSAGE =
  "The retrieved sources did not support an answer that could be validated.";

const empty = {
  query_id: "q1",
  retrieval_id: "ret1",
  jurisdiction: "US-FED",
  issue_category: "housing",
  status: "no_relevant_results",
  hits: [],
  message: "No relevant sources were found in the selected scope.",
  cannot_answer: {
    code: "no_relevant_sources",
    reason: NO_SOURCES_REASON,
    message: "Jurix cannot answer this from federal law alone",
    actions: ["broaden_scope", "edit_details"],
    suggested_jurisdiction: "US-IN",
  },
  case_treatment_notice: "Case treatment notice.",
};

const indianaEmpty = {
  ...empty,
  jurisdiction: "US-IN",
  cannot_answer: {
    code: "no_relevant_sources",
    reason: NO_SOURCES_REASON,
    message: "Jurix found no relevant law for this description",
    actions: ["edit_details"],
    suggested_jurisdiction: null,
  },
};

const wider = {
  ...indianaEmpty,
  query_id: "q2",
  retrieval_id: "ret2",
};

const unsupported = {
  answer_id: "a1",
  query_id: "q1",
  retrieval_id: "ret1",
  status: "insufficient_support",

  // Deliberately malformed server data: the UI must still hide partial answers.
  sentences: [
    {
      sentence_id: "bad",
      text: "UNVALIDATED PARTIAL ANSWER",
      citations: [],
    },
  ],
  word_count: 99,
  message: NO_SUPPORT_MESSAGE,
  cannot_answer: {
    code: "no_supported_answer",
    reason: NO_SUPPORT_REASON,
    message: NO_SUPPORT_MESSAGE,
    actions: ["edit_details"],
    suggested_jurisdiction: null,
  },
  validation_version: "legacy",
  validation_report: null,
  available_sources: [
    {
      source_id: "123",
      title: "Deposits",
      citation: "Test Code 1",
    },
  ],
};

// The saved request the answer page loads for its urgency notice; nothing urgent.
const savedRequest: IntakeUrgency = {
  query_id: "q1",
  jurisdiction: "US-FED",
  urgency: { flags: [], dismissed: false },
};

beforeEach(() => {
  vi.resetAllMocks();
  mocks.getToken.mockResolvedValue("token");
  mocks.search = "query_id=q1";

  mocks.api.mockImplementation(async (path) => {
    if (path === "/research/retrieve") return empty;
    throw new Error(`Unexpected request: ${path}`);
  });
});

afterEach(cleanup);

it.each([
  {
    scope: "US-FED",
    response: empty,
    message: "Jurix cannot answer this from federal law alone",
    canBroaden: true,
  },
  {
    scope: "US-IN",
    response: indianaEmpty,
    message: "Jurix found no relevant law for this description",
    canBroaden: false,
  },
])(
  "renders the exact empty-search message and reason for $scope",
  async ({ response, message, canBroaden }) => {
    mocks.api.mockResolvedValue(response);

    render(<ResultsPage />);

    expect(
      await screen.findByRole("heading", {
        name: "Jurix cannot answer this yet",
      }),
    ).toBeInTheDocument();

    expect(screen.getByText(message, { exact: true })).toBeInTheDocument();

    expect(
      screen.getByText(NO_SOURCES_REASON, { exact: true }),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("link", { name: "Edit the details" }),
    ).toHaveAttribute("href", "/research/review/q1");

    if (canBroaden) {
      expect(
        screen.getByRole("button", {
          name: "Search Indiana and federal law",
        }),
      ).toBeInTheDocument();
    } else {
      expect(
        screen.queryByRole("button", {
          name: "Search Indiana and federal law",
        }),
      ).not.toBeInTheDocument();
    }

    expect(
      screen.queryByRole("link", { name: "Get an answer →" }),
    ).not.toBeInTheDocument();
  },
);

it("renders the reason returned by the backend", async () => {
  mocks.api.mockResolvedValue({
    ...empty,
    cannot_answer: {
      ...empty.cannot_answer,
      reason: "No passage met the relevance threshold for this request.",
    },
  });

  render(<ResultsPage />);

  expect(
    await screen.findByText(
      "No passage met the relevance threshold for this request.",
      { exact: true },
    ),
  ).toBeInTheDocument();

  expect(
    screen.queryByText(NO_SOURCES_REASON, { exact: true }),
  ).not.toBeInTheDocument();
});

it("creates and searches the wider request once, then reopens the stored result", async () => {
  mocks.api.mockImplementation(async (path, _token, options) => {
    if (path === "/intake/q1/broaden") {
      return { query_id: "q2" };
    }

    if (path === "/research/retrievals/ret2") {
      return wider;
    }

    if (path === "/research/retrieve") {
      return JSON.parse(options.body).query_id === "q2" ? wider : empty;
    }

    throw new Error(path);
  });

  const { rerender } = render(<ResultsPage />);

  fireEvent.click(
    await screen.findByRole("button", {
      name: "Search Indiana and federal law",
    }),
  );

  await waitFor(() => {
    expect(mocks.push).toHaveBeenCalledWith(
      "/research/results?query_id=q2&retrieval_id=ret2",
    );
  });

  expect(mocks.api).toHaveBeenCalledWith("/intake/q1/broaden", "token", {
    method: "POST",
  });

  expect(mocks.api).toHaveBeenCalledWith("/research/retrieve", "token", {
    method: "POST",
    body: JSON.stringify({ query_id: "q2" }),
  });

  mocks.search = "query_id=q2&retrieval_id=ret2";
  rerender(<ResultsPage />);

  expect(
    await screen.findByText(
      "Jurix found no relevant law for this description",
      { exact: true },
    ),
  ).toBeInTheDocument();

  expect(
    screen.getByText(NO_SOURCES_REASON, { exact: true }),
  ).toBeInTheDocument();

  // One initial search and one wider search; opening the result adds no POST.
  expect(
    mocks.api.mock.calls.filter(([path]) => path === "/research/retrieve"),
  ).toHaveLength(2);

  expect(mocks.api).toHaveBeenLastCalledWith(
    "/research/retrievals/ret2",
    "token",
  );
});

it("reuses the wider request when its search fails and the user retries", async () => {
  let widerCalls = 0;

  mocks.api.mockImplementation(async (path, _token, options) => {
    if (path === "/intake/q1/broaden") {
      return { query_id: "q2" };
    }

    if (path === "/research/retrieve") {
      if (JSON.parse(options.body).query_id === "q1") {
        return empty;
      }

      if (++widerCalls === 1) {
        throw new Error("Search unavailable.");
      }

      return wider;
    }

    throw new Error(path);
  });

  render(<ResultsPage />);

  fireEvent.click(
    await screen.findByRole("button", {
      name: "Search Indiana and federal law",
    }),
  );

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Search unavailable.",
  );

  fireEvent.click(
    screen.getByRole("button", {
      name: "Search Indiana and federal law",
    }),
  );

  await waitFor(() => {
    expect(mocks.push).toHaveBeenCalledWith(
      "/research/results?query_id=q2&retrieval_id=ret2",
    );
  });

  expect(
    mocks.api.mock.calls.filter(([path]) => path === "/intake/q1/broaden"),
  ).toHaveLength(1);

  expect(widerCalls).toBe(2);
});

it("prevents duplicate broaden clicks while a request is pending", async () => {
  let finish!: (value: { query_id: string }) => void;

  const pending = new Promise<{ query_id: string }>((resolve) => {
    finish = resolve;
  });

  mocks.api.mockImplementation(async (path, _token, options) => {
    if (path === "/intake/q1/broaden") return pending;

    if (path === "/research/retrieve") {
      return JSON.parse(options.body).query_id === "q2" ? wider : empty;
    }

    throw new Error(path);
  });

  render(<ResultsPage />);

  const button = await screen.findByRole("button", {
    name: "Search Indiana and federal law",
  });

  fireEvent.click(button);
  fireEvent.click(button);

  expect(button).toBeDisabled();

  await act(async () => {
    finish({ query_id: "q2" });
  });

  await waitFor(() => {
    expect(mocks.push).toHaveBeenCalledTimes(1);
  });

  expect(
    mocks.api.mock.calls.filter(([path]) => path === "/intake/q1/broaden"),
  ).toHaveLength(1);
});

it("renders the exact unsupported-answer message and reason without a partial answer", async () => {
  mocks.search = "retrieval_id=ret1";
  mocks.api.mockImplementation(async (path) => {
    if (path === "/research/generate") return unsupported;
    if (path === "/intake/q1") return savedRequest;
    throw new Error(`Unexpected request: ${path}`);
  });

  render(<AnswerPage />);

  expect(
    await screen.findByRole("heading", {
      name: "Jurix cannot answer this yet",
    }),
  ).toBeInTheDocument();

  expect(
    screen.getByText(NO_SUPPORT_MESSAGE, { exact: true }),
  ).toBeInTheDocument();

  expect(
    screen.getByText(NO_SUPPORT_REASON, { exact: true }),
  ).toBeInTheDocument();

  expect(
    screen.getByRole("link", { name: "Edit the details" }),
  ).toHaveAttribute("href", "/research/review/q1");

  expect(
    screen.getByRole("link", { name: "Test Code 1 · Deposits" }),
  ).toHaveAttribute("href", "/sources/123?retrieval_id=ret1");

  expect(
    screen.queryByText("UNVALIDATED PARTIAL ANSWER"),
  ).not.toBeInTheDocument();

  expect(screen.queryByText("99 words")).not.toBeInTheDocument();

  expect(
    screen.queryByRole("button", {
      name: "Search Indiana and federal law",
    }),
  ).not.toBeInTheDocument();

  expect(
    screen.queryByRole("button", { name: "Save as a matter" }),
  ).not.toBeInTheDocument();
});

it("marks expected no-answer outcomes in the picker, but not technical failures", async () => {
  mocks.search = "";

  mocks.api.mockResolvedValue({
    queries: [
      {
        query_id: "empty",
        jurisdiction: "US-FED",
        issue_category: "housing",
        description: "Empty search",
        created_at: null,
        answer_status: "no_answer",
      },
      {
        query_id: "failed",
        jurisdiction: "US-IN",
        issue_category: "housing",
        description: "Failed search",
        created_at: null,
        answer_status: "failed",
      },
    ],
  });

  render(<ResultsPage />);

  const description = await screen.findByText("Empty search");

  expect(
    within(description.closest("li")!).getByText("No answer"),
  ).toBeInTheDocument();

  expect(
    within(screen.getByText("Failed search").closest("li")!).queryByText(
      "No answer",
    ),
  ).not.toBeInTheDocument();
});

it("opens saved facts for editing and saves their original ids", async () => {
  mocks.api.mockImplementation(async (path, _token, options) => {
    if (path === "/intake/q1") {
      return {
        query_id: "q1",
        jurisdiction: "US-FED",
        description: "The original description.",
        facts: [
          {
            fact_id: "original",
            text: "The deposit was $900.",
          },
        ],
        clarifying_questions: [],
      };
    }

    if (path === "/intake/q1/facts") {
      return { facts: JSON.parse(options.body).facts };
    }

    throw new Error(path);
  });

  render(<ReviewPage />);

  const fact = await screen.findByLabelText("Fact 1");
  expect(fact).toHaveValue("The deposit was $900.");

  fireEvent.change(fact, {
    target: { value: "The deposit was $800." },
  });

  fireEvent.click(
    screen.getByRole("button", { name: "Confirm reviewed facts" }),
  );

  expect(await screen.findByText("Reviewed facts saved.")).toBeInTheDocument();

  expect(mocks.api).toHaveBeenCalledWith("/intake/q1/facts", "token", {
    method: "PUT",
    body: JSON.stringify({
      facts: [
        {
          fact_id: "original",
          text: "The deposit was $800.",
        },
      ],
    }),
  });

  expect(
    screen.getByRole("link", { name: "Search for relevant law →" }),
  ).toHaveAttribute("href", "/research/results?query_id=q1");
});
