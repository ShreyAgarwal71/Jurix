import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AnswerPage from "../src/app/research/answer/page";
import ResultsPage from "../src/app/research/results/page";

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  apiRequest: vi.fn(),
  push: vi.fn(),
  search: "",
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    isLoaded: true,
    isSignedIn: true,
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
  useRouter: () => ({ push: mocks.push }),
  useSearchParams: () => new URLSearchParams(mocks.search),
}));

vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
}));

const FOUND = {
  retrieval_id: "ret_1",
  query_id: "qry_1",
  status: "results_found",
  jurisdiction: "US-IN",
  issue_category: "housing",
  hits: [
    {
      rank: 1,
      source_id: "1637",
      source_type: "statute",
      title: "Return of deposits",
      citation: "Ind. Code § 32-31-3-12",
      jurisdiction: "US-IN",
      source_name: "Indiana Code",
      source_url: "https://example.test/statute",
      excerpt: "A landlord shall return the security deposit.",
      corpus_refreshed_at: null,
      score: 0.03,
      vector_rank: 1,
      keyword_rank: 1,
      matched_by: ["vector", "keyword"],
    },
  ],
  message: null,
  case_treatment_notice:
    "Jurix does not verify whether a cited case has been overruled.",
};

const ANSWER = {
  answer_id: "ans_1",
  query_id: "qry_2",
  retrieval_id: "ret_1",
  status: "answered",
  sentences: [
    {
      sentence_id: "sent_1",
      text: "A landlord must return a security deposit.",
      citations: [
        {
          citation_number: 1,
          source_id: "1637",
          validated: true,
          citation: "Ind. Code § 32-31-3-12",
          title: "Return of deposits",
        },
      ],
    },
  ],
  word_count: 7,
  message: null,
  case_treatment_notice:
    "Jurix does not verify whether a cited case has been overruled.",
};

function server(replies: Record<string, unknown>) {
  mocks.apiRequest.mockImplementation(async (path: string) => {
    const reply = replies[path];
    if (reply instanceof Error) throw reply;
    return reply;
  });
}

function saveButton() {
  return screen.findByRole("button", {
    name: "Save as a matter",
  });
}

function savesSent() {
  return mocks.apiRequest.mock.calls.filter(([path]) => path === "/matters");
}

afterEach(cleanup);

beforeEach(() => {
  vi.clearAllMocks();
  mocks.search = "query_id=qry_1";

  server({
    "/research/retrieve": FOUND,
    "/research/generate": ANSWER,
    "/matters": { id: "matter 1" },
  });
});

describe("Save as a matter", () => {
  it("creates a matter from the results page's request and opens it", async () => {
    render(<ResultsPage />);
    fireEvent.click(await saveButton());

    await vi.waitFor(() => {
      expect(mocks.push).toHaveBeenCalledWith("/matters/matter%201");
    });

    expect(savesSent()).toEqual([
      [
        "/matters",
        "test-token",
        {
          method: "POST",
          body: JSON.stringify({
            research_query_id: "qry_1",
          }),
        },
      ],
    ]);
  });

  it("creates a matter from the answer page's request and opens it", async () => {
    mocks.search = "retrieval_id=ret_1";

    render(<AnswerPage />);
    fireEvent.click(await saveButton());

    await vi.waitFor(() => {
      expect(mocks.push).toHaveBeenCalledWith("/matters/matter%201");
    });

    expect(JSON.parse(savesSent()[0][2].body)).toEqual({
      research_query_id: "qry_2",
    });
  });

  it("is not offered when the search found nothing", async () => {
    server({
      "/research/retrieve": {
        ...FOUND,
        status: "no_relevant_results",
        hits: [],
        message: "No relevant sources were found.",
      },
    });

    render(<ResultsPage />);

    await screen.findByRole("heading", {
      name: "Jurix cannot answer this yet",
    });

    expect(
      screen.queryByRole("button", {
        name: "Save as a matter",
      }),
    ).toBeNull();
  });

  it("is not offered on an answer without support", async () => {
    mocks.search = "retrieval_id=ret_1";

    server({
      "/research/generate": {
        ...ANSWER,
        status: "insufficient_support",
        sentences: [],
        message: "No sentence could be supported.",
      },
    });

    render(<AnswerPage />);

    await screen.findByRole("heading", {
      name: "Jurix cannot answer this yet",
    });

    expect(
      screen.queryByRole("button", {
        name: "Save as a matter",
      }),
    ).toBeNull();
  });

  it("creates one matter when clicked twice", async () => {
    let finish: (matter: { id: string }) => void = () => {};

    mocks.apiRequest.mockImplementation(async (path: string) =>
      path === "/matters"
        ? new Promise((resolve) => {
            finish = resolve;
          })
        : FOUND,
    );

    render(<ResultsPage />);

    const button = await saveButton();
    fireEvent.click(button);
    fireEvent.click(button);

    await vi.waitFor(() => {
      expect(savesSent()).toHaveLength(1);
    });

    expect((button as HTMLButtonElement).disabled).toBe(true);
    expect(button.textContent).toBe("Saving…");

    finish({ id: "matter-1" });

    await vi.waitFor(() => {
      expect(mocks.push).toHaveBeenCalledWith("/matters/matter-1");
    });

    expect(savesSent()).toHaveLength(1);
  });

  it("shows the error and can be tried again", async () => {
    server({
      "/research/retrieve": FOUND,
      "/matters": new Error("The server is down."),
    });

    render(<ResultsPage />);
    fireEvent.click(await saveButton());

    expect((await screen.findByRole("alert")).textContent).toBe(
      "The server is down.",
    );

    expect(mocks.push).not.toHaveBeenCalled();

    server({
      "/research/retrieve": FOUND,
      "/matters": { id: "matter-1" },
    });

    fireEvent.click(await saveButton());

    await vi.waitFor(() => {
      expect(mocks.push).toHaveBeenCalledWith("/matters/matter-1");
    });

    expect(screen.queryByRole("alert")).toBeNull();
  });
});
