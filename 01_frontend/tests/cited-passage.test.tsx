import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// T-136: the cited passage (US-07-D), the five cases of the planning document's row. Each
// path starts on the page that holds the link and, where the case says so, follows the link's
// address to the source page.

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  apiRequest: vi.fn(),
  id: "1637", // the [id] segment of the source page's address
  search: "", // the query string of the page's address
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
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  useParams: () => ({ id: mocks.id }),
  useSearchParams: () => new URLSearchParams(mocks.search),
}));
// Only the network call is faked; ApiError stays the real class.
vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
}));
// The answer page's saved-request lookup is not part of these paths.
vi.mock("../src/lib/urgency", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/urgency")>()),
  getIntakeUrgency: async (_token: string, queryId: string) => ({
    query_id: queryId,
    jurisdiction: "US-IN",
    urgency: { flags: [], dismissed: false },
  }),
}));

import AnswerPage from "../src/app/research/answer/page";
import ResultsPage from "../src/app/research/results/page";
import SourcePage from "../src/app/sources/[id]/page";
import { ClauseAnswer } from "../src/app/documents/[documentId]/clause-questions";
import type { ClauseQuestion } from "../src/lib/clause-questions";

// The stored passage of § 32-31-3-12, with its line breaks, as a stored search holds it.
const PASSAGE =
  "(a) Upon termination of a rental agreement,\na landlord shall return to the tenant\n\nthe security deposit.";
const CITATION = "Ind. Code § 32-31-3-12";
const TITLE = "Return of deposits; deductions; liability";
const MARKER = `Source 1: ${CITATION}. Show the cited passage`;

const citation = {
  citation_number: 1,
  source_id: "1637",
  validated: true,
  support_check: "passed" as const,
  independent_check: "passed" as const,
  citation: CITATION,
  title: TITLE,
};
const hit = { source_id: "1637", citation: CITATION, title: TITLE, excerpt: PASSAGE };

// GET /sources/1637 with a passage that sits right after the first line of the full text.
const BEFORE = "🏠 Section 12.\n\n";
const FULL_TEXT = BEFORE + PASSAGE + "\n\n(b) Trailing text.";
// Code-point offsets, as the API counts them (the emoji is one code point, two UTF-16 units).
const LOCATION = {
  start_char: Array.from(BEFORE).length,
  end_char: Array.from(BEFORE).length + Array.from(PASSAGE).length,
};
const SOURCE = {
  id: 1637,
  source_type: "statute",
  title: TITLE,
  citation: CITATION,
  jurisdiction: "US-IN",
  source_url: "https://example.test/section",
  date: null,
  date_kind: "effective_date",
  full_text: FULL_TEXT,
  chunk_count: 3,
  case_law: null,
  statute: { code_title: "32", title_name: "PROPERTY", section: "32-31-3-12", history: "" },
  source_excerpt: PASSAGE,
  passage_location: LOCATION,
};

// Each request path answers with the given body; any other path is a test's mistake.
function apiAnswers(bodies: Record<string, unknown>) {
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path in bodies) return bodies[path];
    throw new Error(`Unexpected request: ${path}`);
  });
}

// The query string of a link, which becomes the next page's address.
function queryOf(href: string | null) {
  return new URL(href!, "http://localhost").search.slice(1);
}

// Opens the source page at the given address and waits until the source is shown.
async function openSourcePage(search: string, source: object = SOURCE) {
  cleanup();
  mocks.search = search;
  mocks.apiRequest.mockReset();
  mocks.apiRequest.mockResolvedValue(source);
  render(<SourcePage />);
  await screen.findByRole("heading", { name: TITLE });
}

const scroll = vi.fn();

afterEach(() => {
  cleanup();
  Reflect.deleteProperty(HTMLElement.prototype, "scrollIntoView");
});
beforeEach(() => {
  vi.clearAllMocks();
  mocks.apiRequest.mockReset();
  mocks.search = "";
  // jsdom has no scrollIntoView.
  Object.defineProperty(HTMLElement.prototype, "scrollIntoView", {
    configurable: true,
    value: scroll,
  });
});

describe("the popover's text equals the stored passage", () => {
  // POST /research/generate for an answered answer: available_sources holds the cited hit.
  const ANSWER = {
    answer_id: "ans_1",
    query_id: "qry_1",
    retrieval_id: "ret_1",
    status: "answered",
    sentences: [
      {
        sentence_id: "sent_1",
        text: "A landlord must return the security deposit.",
        citations: [citation],
      },
    ],
    word_count: 7,
    message: null,
    available_sources: [hit],
    case_treatment_notice: "Jurix does not verify whether a cited case has been overruled.",
  };

  beforeEach(() => {
    mocks.search = "retrieval_id=ret_1";
    apiAnswers({ "/research/generate": ANSWER });
  });

  async function openPopover() {
    render(<AnswerPage />);
    const marker = await screen.findByRole("button", { name: MARKER });
    fireEvent.click(marker);
    return marker;
  }

  it("shows the hit's excerpt character for character, linked to the source with the search", async () => {
    const marker = await openPopover();
    expect(marker).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("blockquote").textContent).toBe(PASSAGE);
    screen.getByText(`Cited passage · ${CITATION} · ${TITLE}`);
    expect(screen.getByRole("link", { name: "Open the full text" })).toHaveAttribute(
      "href",
      "/sources/1637?retrieval_id=ret_1&cited=1",
    );
  });

  it("closes on Escape", async () => {
    const marker = await openPopover();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("blockquote")).toBeNull();
    expect(document.activeElement).toBe(marker);
  });

  it("closes on a press outside", async () => {
    await openPopover();
    fireEvent.pointerDown(screen.getByRole("heading", { name: "What the law says" }));
    expect(screen.queryByRole("blockquote")).toBeNull();
  });

  it("closes on Close", async () => {
    const marker = await openPopover();
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("blockquote")).toBeNull();
    expect(document.activeElement).toBe(marker);
  });
});

describe("the source page with and without a cited passage", () => {
  // The page without any parameter (the request has none, no passage heading) is pinned by the
  // first test of tests/source-page.test.tsx.

  it("shows an answer's cited passage before the full text and leads back to the answer", async () => {
    await openSourcePage("retrieval_id=ret_1&cited=1");
    expect(mocks.apiRequest).toHaveBeenCalledWith(
      "/sources/1637?retrieval_id=ret_1",
      "test-token",
    );
    const heading = screen.getByRole("heading", { name: "Cited passage" });
    expect(document.querySelector("blockquote.jx-quote")!.textContent).toBe(PASSAGE);
    const fullText = screen.getByText("Full text · not AI-generated");
    expect(
      heading.compareDocumentPosition(fullText) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "← Back to the answer" })).toHaveAttribute(
      "href",
      "/research/answer?retrieval_id=ret_1",
    );
  });

  it("shows no passage when the search does not list the source", async () => {
    await openSourcePage("retrieval_id=ret_1&cited=1", {
      ...SOURCE,
      source_excerpt: null,
      passage_location: null,
    });
    expect(screen.queryByText("Cited passage")).toBeNull();
    expect(screen.queryByRole("button", { name: "Jump to the passage" })).toBeNull();
    expect(document.querySelectorAll("blockquote")).toHaveLength(1); // the full text only
  });
});

describe("the jump link", () => {
  it("marks exactly the located passage, scrolls it to the middle and focuses it", async () => {
    await openSourcePage("retrieval_id=ret_1&cited=1");
    const jump = screen.getByRole("button", { name: "Jump to the passage" });
    expect(document.querySelector("mark")).toBeNull(); // nothing is marked before the click

    fireEvent.click(jump);
    const mark = document.querySelector("mark")!;
    expect(mark.textContent).toBe(PASSAGE);
    expect(mark.parentElement!.textContent).toBe(FULL_TEXT); // no character lost around it
    expect(scroll).toHaveBeenCalledWith({ block: "center" });
    expect(document.activeElement).toBe(mark);

    // A second click, after the reader scrolled away, jumps again.
    fireEvent.click(jump);
    expect(scroll).toHaveBeenCalledTimes(2);
  });

  it("shows a sentence instead of the button when the passage has no location", async () => {
    await openSourcePage("retrieval_id=ret_1&cited=1", { ...SOURCE, passage_location: null });
    screen.getByText(
      "The text below has changed since this passage was found, so it cannot be shown in place.",
    );
    expect(screen.queryByRole("button", { name: "Jump to the passage" })).toBeNull();
  });

  it("marks nothing when the location lies outside the text", async () => {
    await openSourcePage("retrieval_id=ret_1&cited=1", {
      ...SOURCE,
      passage_location: { start_char: 5, end_char: 9999 },
    });
    fireEvent.click(screen.getByRole("button", { name: "Jump to the passage" }));
    expect(document.querySelector("mark")).toBeNull();
    expect(scroll).not.toHaveBeenCalled();
  });
});

describe("the results-page path", () => {
  // POST /research/retrieve and GET /research/retrievals/{id}: one hit, § 32-31-3-12.
  const retrieval = (retrievalId: string) => ({
    retrieval_id: retrievalId,
    query_id: "qry_1",
    status: "results_found",
    jurisdiction: "US-IN",
    issue_category: "housing",
    hits: [
      {
        ...hit,
        rank: 1,
        source_type: "statute",
        jurisdiction: "US-IN",
        source_name: "Indiana Code",
        source_url: "https://example.test/section",
        court: null,
        decision_date: null,
        code_title: "32",
        section: "32-31-3-12",
        effective_date: null,
        corpus_refreshed_at: null,
        score: 0.03,
        vector_rank: 1,
        keyword_rank: 1,
        matched_by: ["vector", "keyword"],
      },
    ],
    message: null,
    case_treatment_notice: "Jurix does not verify whether a cited case has been overruled.",
  });

  const openSource = () => screen.findByRole("link", { name: "Open source →" });

  it("links a hit with the stored search's id and the request's", async () => {
    mocks.search = "query_id=qry_1&retrieval_id=ret_1";
    apiAnswers({ "/research/retrievals/ret_1": retrieval("ret_1") });
    render(<ResultsPage />);
    expect((await openSource()).getAttribute("href")).toBe(
      "/sources/1637?retrieval_id=ret_1&query_id=qry_1",
    );
  });

  it("links a hit with the new search's id after the page ran one, though the address names none", async () => {
    mocks.search = "query_id=qry_1"; // no search in the address: the page runs a new one
    let runs = 0;
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === "/research/retrieve") return retrieval(`ret_new_${++runs}`);
      throw new Error(`Unexpected request: ${path}`);
    });
    render(<ResultsPage />);
    expect((await openSource()).getAttribute("href")).toBe(
      "/sources/1637?retrieval_id=ret_new_1&query_id=qry_1",
    );

    fireEvent.click(screen.getByRole("button", { name: "↻ Run again" }));
    await screen.findByText(/Same order as the last run/);
    expect((await openSource()).getAttribute("href")).toBe(
      "/sources/1637?retrieval_id=ret_new_2&query_id=qry_1",
    );
  });

  it("opens the source page with the passage this search matched and a link back to the stored results", async () => {
    mocks.search = "query_id=qry_1&retrieval_id=ret_1";
    apiAnswers({ "/research/retrievals/ret_1": retrieval("ret_1") });
    render(<ResultsPage />);
    const href = (await openSource()).getAttribute("href");

    await openSourcePage(queryOf(href));
    // The API is asked with the search alone: the request's id only leads back to the results.
    expect(mocks.apiRequest).toHaveBeenCalledWith(
      "/sources/1637?retrieval_id=ret_1",
      "test-token",
    );
    screen.getByRole("heading", { name: "Passage this search matched" });
    expect(screen.queryByText("Cited passage")).toBeNull();
    expect(screen.getByRole("link", { name: "← Back to the results" })).toHaveAttribute(
      "href",
      "/research/results?query_id=qry_1&retrieval_id=ret_1",
    );
    expect(screen.queryByRole("link", { name: "← Back to the answer" })).toBeNull();
  });
});

describe("the clause-answer path", () => {
  const CLAUSE_TEXT = "The landlord holds a $900 security deposit.";
  const clause = {
    clause_id: "c1",
    position: 1,
    heading: null,
    text: CLAUSE_TEXT,
    start_char: 0,
    end_char: CLAUSE_TEXT.length,
    heading_path: [],
    section_position: null,
    is_continuation: false,
    explanation: null,
  };
  // A stored clause question whose available_sources hold the cited passage.
  const question: ClauseQuestion = {
    question_id: "cq_1",
    document_id: "doc_1",
    clause_id: "c1",
    question: "When must the deposit be returned?",
    jurisdiction: "US-IN",
    status: "answered",
    sentences: [
      {
        sentence_id: "sent_1",
        text: "The landlord must return the deposit.",
        citations: [citation],
      },
    ],
    word_count: 6,
    validation_version: "two_check_v1",
    validation_report: null,
    advice_check: "not_flagged",
    cannot_answer: null,
    available_sources: [hit],
    created_at: "2026-11-16T15:05:00Z",
    case_treatment_notice: "Jurix does not verify whether a cited case has been overruled.",
  };

  function renderAnswer() {
    render(<ClauseAnswer question={question} clause={clause} pending={false} onAskAgain={vi.fn()} />);
  }

  it("opens the same popover, with the question and the document in the full text's link", () => {
    renderAnswer();
    const marker = screen.getByRole("button", { name: MARKER });
    fireEvent.click(marker);
    // The clause is quoted in a <blockquote> too, so the passage is read inside the popover.
    const popover = within(document.getElementById(marker.getAttribute("aria-controls")!)!);
    expect(popover.getByRole("blockquote").textContent).toBe(PASSAGE);
    popover.getByText(`Cited passage · ${CITATION} · ${TITLE}`);
    expect(screen.getByRole("link", { name: "Open the full text" })).toHaveAttribute(
      "href",
      "/sources/1637?question_id=cq_1&document_id=doc_1&cited=1",
    );
    // The list of cited sources links the same way.
    const listed = within(screen.getByRole("list")).getByRole("link", { name: CITATION });
    expect(listed).toHaveAttribute("href", "/sources/1637?question_id=cq_1&document_id=doc_1&cited=1");
  });

  it("opens the source page with the question's passage and a link back to the document", async () => {
    renderAnswer();
    fireEvent.click(screen.getByRole("button", { name: MARKER }));
    const href = screen.getByRole("link", { name: "Open the full text" }).getAttribute("href");

    await openSourcePage(queryOf(href));
    expect(mocks.apiRequest).toHaveBeenCalledWith(
      "/sources/1637?question_id=cq_1",
      "test-token",
    );
    screen.getByRole("heading", { name: "Cited passage" });
    expect(screen.getByRole("link", { name: "← Back to the document" })).toHaveAttribute(
      "href",
      "/documents/doc_1",
    );
  });
});
