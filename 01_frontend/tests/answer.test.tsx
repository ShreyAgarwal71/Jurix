import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AnswerPage from "../src/app/research/answer/page";

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  apiRequest: vi.fn(),
  signedIn: true,
  search: "retrieval_id=ret_demo_01", // the query string of the page's address
  searchPending: false, // true: reading the query string suspends, so the page shows its fallback
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: mocks.signedIn, getToken: mocks.getToken }),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  useSearchParams: () => {
    // A promise that never settles keeps the page in its Suspense fallback.
    if (mocks.searchPending) throw new Promise(() => {});
    return new URLSearchParams(mocks.search);
  },
}));
vi.mock("../src/lib/api", async () => ({ ...(await vi.importActual("../src/lib/api")), apiRequest: mocks.apiRequest }));

// What POST /research/generate answers for the demo retrieval when the model replies with the
// backend tests' GOOD_DRAFT: the second sentence cites § 32-31-3-12 again, so it reuses number 1.
const ANSWER = {
  answer_id: "ans_test_01",
  query_id: "qry_demo_01",
  retrieval_id: "ret_demo_01",
  facts_revision: 1,
  status: "answered",
  sentences: [
    {
      sentence_id: "sent_1",
      text:
        "A landlord must return a security deposit, minus any deductions listed in a " +
        "written notice, within 45 days after the rental agreement ends and the tenant gives " +
        "back the unit.",
      citations: [
        {
          citation_number: 1,
          source_id: "1637",
          validated: true,
          citation: "Ind. Code § 32-31-3-12",
          title: "Return of deposits; deductions; liability",
        },
      ],
    },
    {
      sentence_id: "sent_2",
      text:
        "A landlord who has the tenant's mailing address in writing but mails no " +
        "itemized list of damages within 45 days after the tenant moves out must return the " +
        "full deposit right away.",
      citations: [
        {
          citation_number: 2,
          source_id: "1640",
          validated: true,
          citation: "Ind. Code § 32-31-3-14",
          title: "Notice of damages; refund of remaining deposits",
        },
        {
          citation_number: 3,
          source_id: "1641",
          validated: true,
          citation: "Ind. Code § 32-31-3-15",
          title: "Remittance of full deposit",
        },
        {
          citation_number: 1,
          source_id: "1637",
          validated: true,
          citation: "Ind. Code § 32-31-3-12",
          title: "Return of deposits; deductions; liability",
        },
      ],
    },
  ],
  word_count: 62,
  message: null,
  disclaimer: "Research, not legal advice.",
  case_treatment_notice:
    "Jurix does not verify whether a cited case has been overruled or superseded.",
};
// The label of a listed source whose citations all passed the server's checks.
const CHECKED = "Checked: supports the cited sentence";

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mocks.signedIn = true;
  mocks.search = "retrieval_id=ret_demo_01";
  mocks.searchPending = false;
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path === "/research/generate") return ANSWER;
    throw new Error(`Unexpected request: ${path}`);
  });
});

describe("answer page", () => {
  it("shows the heading and the disclaimer while it loads", () => {
    // A production build's first HTML is the Suspense fallback, shown before the page can read
    // the query string.
    mocks.searchPending = true;
    render(<AnswerPage />);
    expect(screen.getByRole("status").textContent).toBe("Loading…");
    screen.getByRole("heading", { name: "What the law says" });
    screen.getByText("Research, not legal advice.");
  });

  it("shows the sentences with numbered markers and the sources, each a link", async () => {
    render(<AnswerPage />);
    await screen.findByRole("heading", { name: "Sources" });
    // Both sentences cite § 32-31-3-12, so two markers share this name (getByRole would throw).
    const markers = screen.getAllByRole("link", { name: "Source 1: Ind. Code § 32-31-3-12" });
    expect(markers).toHaveLength(2);
    expect(markers[0].getAttribute("href")).toBe("/sources/1637?retrieval_id=ret_demo_01");
    screen.getByRole("link", { name: "Source 2: Ind. Code § 32-31-3-14" });
    screen.getByRole("link", { name: "Source 3: Ind. Code § 32-31-3-15" });
    screen.getByText(/within 45 days after the rental agreement ends/);
    screen.getByText("62 words");
    const items = screen
      .getAllByRole("listitem")
      .map((item) => item.textContent?.replace("Add to matter", ""));
    expect(items).toEqual([
      `Ind. Code § 32-31-3-12 · Return of deposits; deductions; liability ${CHECKED}`,
      `Ind. Code § 32-31-3-14 · Notice of damages; refund of remaining deposits ${CHECKED}`,
      `Ind. Code § 32-31-3-15 · Remittance of full deposit ${CHECKED}`,
    ]);
    expect(screen.getAllByText(CHECKED)).toHaveLength(3); // once per listed source
    expect(mocks.apiRequest).toHaveBeenCalledWith("/research/generate", "test-token", {
      method: "POST",
      body: JSON.stringify({ retrieval_id: "ret_demo_01" }),
    });
  });

  it("shows no check label for a source with a citation that did not pass the checks", async () => {
    // Sentence 1's citation of § 32-31-3-12 did not pass, sentence 2's did. The list keeps
    // sentence 2's, so the page must look at every citation of the source to leave the label out.
    const [first, second] = ANSWER.sentences;
    mocks.apiRequest.mockResolvedValue({
      ...ANSWER,
      sentences: [{ ...first, citations: [{ ...first.citations[0], validated: false }] }, second],
    });
    render(<AnswerPage />);
    await screen.findByRole("heading", { name: "Sources" });
    const items = screen
      .getAllByRole("listitem")
      .map((item) => item.textContent?.replace("Add to matter", ""));
    expect(items).toEqual([
      "Ind. Code § 32-31-3-12 · Return of deposits; deductions; liability",
      `Ind. Code § 32-31-3-14 · Notice of damages; refund of remaining deposits ${CHECKED}`,
      `Ind. Code § 32-31-3-15 · Remittance of full deposit ${CHECKED}`,
    ]);
  });

  it("shows the message of an answer without support and no sources", async () => {
    const message = "The retrieved sources did not support an answer that could be validated.";
    mocks.apiRequest.mockResolvedValue({
      ...ANSWER,
      status: "insufficient_support",
      sentences: [],
      word_count: 0,
      message,
    });
    render(<AnswerPage />);
    await screen.findByText(message);
    expect(screen.queryByRole("heading", { name: "Sources" })).toBeNull();
    expect(screen.queryByText(/\d+ words/)).toBeNull();
  });

  it("asks a signed-out visitor to sign in and calls nothing", async () => {
    mocks.signedIn = false;
    render(<AnswerPage />);
    // Wait before checking: the effect calls apiRequest only after awaiting the token, so a
    // check made at once would pass even if the guard were missing.
    const link = await screen.findByRole("link", { name: "Sign in" });
    expect(link.getAttribute("href")).toBe("/authentication/sign-in");
    expect(mocks.apiRequest).not.toHaveBeenCalled();
    expect(mocks.getToken).not.toHaveBeenCalled();
  });

  it("explains that the page needs a retrieval id and calls nothing", async () => {
    mocks.search = "";
    render(<AnswerPage />);
    await screen.findByText(/Open it from your results, with a retrieval_id in the address\./);
    expect(mocks.apiRequest).not.toHaveBeenCalled();
    expect(mocks.getToken).not.toHaveBeenCalled();
  });

  it("shows the API's message when generation fails, and tries again on a click", async () => {
    const message = "Answer generation timed out. Try again.";
    mocks.apiRequest.mockRejectedValue(new Error(message));
    render(<AnswerPage />);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(message);
    expect(screen.queryByRole("heading", { name: "Sources" })).toBeNull();
    const link = screen.getByRole("link", { name: "Your confirmed searches" });
    expect(link.getAttribute("href")).toBe("/research/results");

    mocks.apiRequest.mockResolvedValue(ANSWER); // the second POST succeeds
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await screen.findByText(/within 45 days after the rental agreement ends/);
    expect(screen.queryByRole("alert")).toBeNull();
    // One POST on load and one for the click.
    expect(mocks.apiRequest.mock.calls.map(([path]) => path)).toEqual([
      "/research/generate",
      "/research/generate",
    ]);
  });
});
