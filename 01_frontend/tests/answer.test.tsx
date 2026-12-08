import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../src/lib/api";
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
// Keep the nonurgent saved-request lookup separate from the generation-response mock.
vi.mock("../src/lib/urgency", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/urgency")>()),
  getIntakeUrgency: async (_token: string, queryId: string) => ({
    query_id: queryId,
    jurisdiction: "US-IN",
    urgency: { flags: [], dismissed: false },
  }),
}));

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
// The message of an answer without support.
const NO_SUPPORT = "The retrieved sources did not support an answer that could be validated.";

// POST /research/generate answers with the given answer; any other path is a test's mistake.
function generateReturns(answer: object) {
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path === "/research/generate") return answer;
    throw new Error(`Unexpected request: ${path}`);
  });
}

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mocks.signedIn = true;
  mocks.search = "retrieval_id=ret_demo_01";
  mocks.searchPending = false;
  generateReturns(ANSWER);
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
    // No stored passages come back here, so the markers stay links; since T-134 they say that
    // the answer cited the source (cited=1), which heads the source page "Cited passage".
    expect(markers[0].getAttribute("href")).toBe(
      "/sources/1637?retrieval_id=ret_demo_01&cited=1",
    );
    screen.getByRole("link", { name: "Source 2: Ind. Code § 32-31-3-14" });
    screen.getByRole("link", { name: "Source 3: Ind. Code § 32-31-3-15" });
    screen.getByText(/within 45 days after the rental agreement ends/);
    screen.getByText("62 words");
    const items = within(screen.getByRole("region", { name: "Sources" }))
      .getAllByRole("listitem")
      .map((item) => item.textContent?.replace("Add to matter", "").replace("Copy citation", ""));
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

  it("gives each listed source a Copy citation that copies it in Bluebook form (US-07-F)", async () => {
    const hit = (source_id: string, title: string, section: string) => ({
      rank: 1,
      source_id,
      source_type: "statute",
      title,
      citation: "stored citation",
      jurisdiction: "US-IN",
      source_name: "Indiana Code",
      source_url: null,
      excerpt: "",
      court: null,
      decision_date: null,
      code_title: "32",
      section,
      effective_date: null,
      corpus_refreshed_at: "2026-10-11T15:45:31Z",
    });
    generateReturns({
      ...ANSWER,
      available_sources: [
        hit("1637", "Return of deposits; deductions; liability", "32-31-3-12"),
        hit("1640", "Notice of damages; refund of remaining deposits", "32-31-3-14"),
        hit("1641", "Remittance of full deposit", "32-31-3-15"),
      ],
    });
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    render(<AnswerPage />);
    await screen.findByRole("heading", { name: "Sources" });

    const items = within(screen.getByRole("region", { name: "Sources" })).getAllByRole("listitem");
    const copied = [];
    for (const item of items) {
      const button = within(item).getByRole("button", { name: /^Copy citation/ });
      fireEvent.click(button);
      expect(await within(item).findByText("Copied")).toBe(button);
      copied.push(writeText.mock.lastCall?.[0]);
    }
    expect(copied).toEqual([
      "Ind. Code § 32-31-3-12 (2026)",
      "Ind. Code § 32-31-3-14 (2026)",
      "Ind. Code § 32-31-3-15 (2026)",
    ]);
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
    const items = within(screen.getByRole("region", { name: "Sources" }))
      .getAllByRole("listitem")
      .map((item) => item.textContent?.replace("Add to matter", "").replace("Copy citation", ""));
    expect(items).toEqual([
      "Ind. Code § 32-31-3-12 · Return of deposits; deductions; liability",
      `Ind. Code § 32-31-3-14 · Notice of damages; refund of remaining deposits ${CHECKED}`,
      `Ind. Code § 32-31-3-15 · Remittance of full deposit ${CHECKED}`,
    ]);
  });

  it("shows the message of an answer without support and no sources", async () => {
    mocks.apiRequest.mockResolvedValue({
      ...ANSWER,
      status: "insufficient_support",
      sentences: [],
      word_count: 0,
      message: NO_SUPPORT,
    });
    render(<AnswerPage />);
    await screen.findByText(NO_SUPPORT);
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
    mocks.apiRequest.mockRejectedValue(new ApiError(message, 504, "generation_timeout", [], {retryable:true,requestId:"req-answer"}));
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
    expect(mocks.apiRequest.mock.calls[0][2]).toEqual(mocks.apiRequest.mock.calls[1][2]);
    // One POST on load and one for the click.
    expect(mocks.apiRequest.mock.calls.map(([path]) => path)).toEqual([
      "/research/generate",
      "/research/generate",
    ]);
  });
});

// --- The validation report (US-06-D: T-87, T-88; the contract, section 16) ----------------------

// The sentences with both new check fields set on every citation: "passed" for an answer finished
// by both checks (the support check of its passage and the second, independent check of its
// sentence), null for a legacy answer stored before the second check existed.
function withChecks(sentences: typeof ANSWER.sentences, check: "passed" | null) {
  return sentences.map((sentence) => ({
    ...sentence,
    citations: sentence.citations.map((citation) => ({
      ...citation,
      support_check: check,
      independent_check: check,
    })),
  }));
}

// A made-up third draft sentence that the second check rejected: its cited passage does not
// state the 45-day deadline.
const REJECTED =
  "A tenant who gives no forwarding address loses the deposit once the 45-day deadline passes.";

// The demo answer finished by both checks. The draft had three sentences: the second check
// rejected the third, and the check of each citation dropped § 32-31-3-15 (source 1641) from the
// second, which keeps § 32-31-3-14 and § 32-31-3-12. Two sources are left, numbered 1 and 2.
const TWO_CHECK = {
  ...ANSWER,
  validation_version: "two_check_v1",
  advice_check: "not_flagged",
  sentences: withChecks([
    ANSWER.sentences[0],
    {
      ...ANSWER.sentences[1],
      citations: ANSWER.sentences[1].citations.filter((citation) => citation.source_id !== "1641"),
    },
  ], "passed"),
  validation_report: {
    candidate_sentence_count: 3,
    kept_sentence_count: 2,
    removed_sentence_count: 1,
    removed_citation_count: 1,
    removed_sentences: [
      {
        sentence_id: "sent_3",
        text: REJECTED,
        reasons: [
          {
            code: "independent_check_failed",
            source_id: null,
            message: "The cited sources do not state part of the sentence.",
            unstated: ["the 45-day deadline"],
          },
        ],
      },
    ],
    removed_citations: [
      {
        sentence_id: "sent_2",
        source_id: "1641",
        original_citation_number: null,
        citation: "Ind. Code § 32-31-3-15",
        code: "citation_not_supported",
        message: "This source states no part of the sentence.",
      },
    ],
  },
};
// The label of a listed source whose citations all passed both checks.
const CHECKED_TWICE = "Checked by two independent checks: supports the cited sentence";

describe("answer page: the validation report", () => {
  beforeEach(() => {
    generateReturns(TWO_CHECK);
  });

  it("says how many sentences were kept and removed, and lists what was removed and why", async () => {
    render(<AnswerPage />);
    // Criterion 56: the "Checked" line under the answer.
    const line = await screen.findByText(
      "Checked: 2 of 3 sentences kept, 1 removed, 1 citation removed",
    );
    expect(line.getAttribute("role")).toBe("status");
    // The answer's paragraph holds one span per kept sentence, and the rejected one is not there.
    const paragraph = screen.getByText(TWO_CHECK.sentences[0].text).closest("p")!;
    within(paragraph).getByText(TWO_CHECK.sentences[1].text);
    expect(paragraph.children).toHaveLength(2);
    expect(paragraph.textContent).not.toContain(REJECTED);
    // The list of what was removed. A <summary> has no role, so it is found by its text, and
    // jsdom does not hide the items of a closed <details>.
    screen.getByText("What was removed and why");
    const items = screen.getAllByRole("listitem");
    const removedSentences = items.filter((item) => item.textContent?.startsWith("Draft sentence"));
    expect(removedSentences).toHaveLength(1);
    expect(removedSentences[0].textContent).toContain(
      `Draft sentence 3: “${REJECTED}” — The cited sources do not state part of the sentence.`,
    );
    within(removedSentences[0]).getByText("The checker’s note: the 45-day deadline");
    const removedCitations = items.filter((item) => item.textContent?.startsWith("Citation "));
    expect(removedCitations.map((item) => item.textContent)).toEqual([
      "Citation Ind. Code § 32-31-3-15 removed from draft sentence 2: " +
        "This source states no part of the sentence.",
    ]);
    // Criterion 58: the sentences on screen and the removed ones in the list add up to the
    // line's total, so nothing was dropped silently.
    const total = Number(line.textContent!.match(/of (\d+) sentences/)![1]);
    expect(paragraph.children.length + removedSentences.length).toBe(total);
  });

  it("labels each listed source as checked by two independent checks", async () => {
    render(<AnswerPage />);
    // Criterion 57. The removed list has items too, so the sources are counted in their section.
    const sources = await screen.findByRole("region", { name: "Sources" });
    const items = within(sources)
      .getAllByRole("listitem")
      .map((item) => item.textContent?.replace("Add to matter", "").replace("Copy citation", ""));
    expect(items).toEqual([
      `Ind. Code § 32-31-3-12 · Return of deposits; deductions; liability ${CHECKED_TWICE}`,
      `Ind. Code § 32-31-3-14 · Notice of damages; refund of remaining deposits ${CHECKED_TWICE}`,
    ]);
    expect(screen.queryByText(CHECKED)).toBeNull(); // no source keeps the single check's label
  });

  it("says a legacy answer was checked once and keeps the single check's label", async () => {
    // Stored before the second check: no report, and null in every new check field.
    mocks.apiRequest.mockResolvedValue({
      ...ANSWER,
      sentences: withChecks(ANSWER.sentences, null),
      validation_version: "legacy",
      validation_report: null,
      advice_check: null,
    });
    const { container } = render(<AnswerPage />);
    await screen.findByText(
      "Checked once by the earlier single check; no report was stored for this answer.",
    );
    expect(container.querySelector("details")).toBeNull();
    const sources = screen.getByRole("region", { name: "Sources" });
    expect(within(sources).getAllByText(CHECKED)).toHaveLength(3); // once per listed source
    expect(screen.queryByText(CHECKED_TWICE)).toBeNull();
  });

  it("shows an answer without support with its message, the line and the removed sentences", async () => {
    mocks.apiRequest.mockResolvedValue({
      ...TWO_CHECK,
      status: "insufficient_support",
      sentences: [],
      word_count: 0,
      message: NO_SUPPORT,
      advice_check: null, // no sentence for the advice rules to pass
      validation_report: {
        candidate_sentence_count: 2,
        kept_sentence_count: 0,
        removed_sentence_count: 2,
        removed_citation_count: 0,
        removed_sentences: [
          {
            sentence_id: "sent_1",
            text: "A landlord may keep the whole deposit for any damage to the unit.",
            reasons: [
              {
                code: "support_check_failed",
                source_id: null,
                message: "The cited sources do not support the sentence.",
                unstated: [],
              },
            ],
          },
          {
            sentence_id: "sent_2",
            text: "Deposits are usually returned within a few weeks.",
            reasons: [
              {
                code: "no_citation",
                source_id: null,
                message: "The sentence cited no source.",
                unstated: [],
              },
            ],
          },
        ],
        removed_citations: [],
      },
    });
    render(<AnswerPage />);
    await screen.findByText(NO_SUPPORT);
    screen.getByText("Checked: 0 of 2 sentences kept, 2 removed, 0 citations removed");
    screen.getByText("What was removed and why");
    const removed = screen.getByText("What was removed and why").closest("details")!;
    const items = within(removed).getAllByRole("listitem").map((item) => item.textContent);
    expect(items).toEqual([
      "Draft sentence 1: “A landlord may keep the whole deposit for any damage to the unit.” — " +
        "The cited sources do not support the sentence.",
      "Draft sentence 2: “Deposits are usually returned within a few weeks.” — " +
        "The sentence cited no source.",
    ]);
    expect(screen.queryByRole("heading", { name: "Sources" })).toBeNull();
  });

  it("shows the line and no list when the checks removed nothing", async () => {
    // A one-sentence answer (30 words) whose one citation passed both checks.
    mocks.apiRequest.mockResolvedValue({
      ...TWO_CHECK,
      sentences: withChecks([ANSWER.sentences[0]], "passed"),
      word_count: 30,
      validation_report: {
        candidate_sentence_count: 1,
        kept_sentence_count: 1,
        removed_sentence_count: 0,
        removed_citation_count: 0,
        removed_sentences: [],
        removed_citations: [],
      },
    });
    const { container } = render(<AnswerPage />);
    await screen.findByText("Checked: 1 of 1 sentence kept, 0 removed, 0 citations removed");
    expect(container.querySelector("details")).toBeNull();
  });
});


describe("shared answer error handling", () => {
  it("shows a stale retrieval reference without offering regeneration", async () => {
    mocks.apiRequest.mockRejectedValue(new ApiError(
      "Your reviewed facts changed. Run the search again before generating an answer.",
      409,"stale_retrieval",[],{retryable:false,requestId:"req-stale"},
    ));
    render(<AnswerPage />);
    await screen.findByRole("alert");
    expect(screen.getByText("Reference: stale_retrieval, request req-stale")).toBeTruthy();
    expect(screen.queryByRole("button",{name:"Try again"})).toBeNull();
    expect(screen.getByRole("link",{name:"Your confirmed searches"})).toBeTruthy();
  });

  it("keeps the terms action and reference on an acceptance error", async () => {
    mocks.apiRequest.mockRejectedValue(new ApiError(
      "Accept the current research terms to continue.",403,"terms_acceptance_required",[],
      {retryable:false,requestId:"req-terms"},
    ));
    render(<AnswerPage />);
    await screen.findByRole("alert");
    expect(screen.getByRole("link",{name:"Open the research terms"}).getAttribute("href")).toBe("/terms");
    expect(screen.getByText("Reference: terms_acceptance_required, request req-terms")).toBeTruthy();
    expect(screen.queryByRole("button",{name:"Try again"})).toBeNull();
  });

  it("preserves the held-back answer workflow and regeneration", async () => {
    mocks.apiRequest.mockRejectedValueOnce(new ApiError(
      "Draft withheld.",422,"advice_language_detected",["recommendation"],
    )).mockResolvedValueOnce(ANSWER);
    render(<AnswerPage />);
    await screen.findByRole("heading",{name:"Answer held back"});
    expect(screen.getByText(/Gives a personal recommendation/)).toBeTruthy();
    expect(screen.queryByRole("heading",{name:"Sources"})).toBeNull();
    fireEvent.click(screen.getByRole("button",{name:"Generate again"}));
    await screen.findByText(/within 45 days after the rental agreement ends/);
    expect(screen.queryByRole("heading",{name:"Answer held back"})).toBeNull();
  });
});
