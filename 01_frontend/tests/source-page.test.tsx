import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "token"),
  search: "", // the query string of the page's address; empty: the source opened directly
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    getToken: mocks.getToken,
    isLoaded: true,
    isSignedIn: true,
  }),
}));
vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "42" }),
  useSearchParams: () => new URLSearchParams(mocks.search),
}));
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, apiRequest: vi.fn() };
});

import { ApiError, apiRequest } from "@/lib/api";
import SourcePage from "@/app/sources/[id]/page";

const base = {
  id: 42,
  title: "Sales or use tax",
  citation: "4 U.S.C. § 113",
  jurisdiction: "US-FED",
  source_url: "https://example.test/usc/4/113",
  full_text: "No State shall impose a tax.",
  chunk_count: 1,
  case_law: null,
};
const statute = {
  ...base,
  source_type: "statute",
  date: "2024-07-01",
  date_kind: "effective_date",
  statute: {
    code_title: "4",
    title_name: "FLAG AND SEAL",
    section: "113",
    history: "Pub. L. 86-272",
  },
};

afterEach(cleanup);

describe("SourcePage", () => {
  // Braces on purpose: a function returned from beforeEach runs as a cleanup after each test.
  beforeEach(() => {
    vi.mocked(apiRequest).mockReset();
    mocks.search = "";
  });

  it("requests the source by id and shows text and statute metadata", async () => {
    vi.mocked(apiRequest).mockResolvedValue(statute);
    render(<SourcePage />);
    expect(
      await screen.findByRole("heading", { name: "Sales or use tax" }),
    ).toBeInTheDocument();
    expect(apiRequest).toHaveBeenCalledWith("/sources/42", "token");
    expect(
      screen.getByText("No State shall impose a tax."),
    ).toBeInTheDocument();
    expect(screen.getByText(/Effective 2024-07-01/)).toBeInTheDocument();
    // No passage was named, so the page looks as it did before T-135.
    expect(screen.queryByText("Cited passage")).toBeNull();
    expect(screen.queryByText("Passage this search matched")).toBeNull();
    expect(
      screen.getByRole("link", {
        name: "Open the full statute section at its original source",
      }),
    ).toHaveAttribute("href", base.source_url);
  });

  it("shows case-law metadata with a decision date", async () => {
    vi.mocked(apiRequest).mockResolvedValue({
      ...base,
      source_type: "case_law",
      jurisdiction: "IN",
      statute: null,
      date: "2021-03-05",
      date_kind: "decision_date",
      case_law: {
        court: "indctapp",
        court_name: "Indiana Court of Appeals",
        docket_number: "49A02-2001-CT-1",
      },
    });
    render(<SourcePage />);
    expect(
      await screen.findByText(/Indiana Court of Appeals/),
    ).toBeInTheDocument();
    expect(screen.getByText(/Decided 2021-03-05/)).toBeInTheDocument();
    expect(screen.getByText(/No\. 49A02-2001-CT-1/)).toBeInTheDocument();
  });

  it("says so when a statute has no date, never implying it is in force", async () => {
    vi.mocked(apiRequest).mockResolvedValue({ ...statute, date: null });
    render(<SourcePage />);
    expect(
      await screen.findByText(/No effective date stated/),
    ).toBeInTheDocument();
  });

  it("shows the not-found state on a 404", async () => {
    vi.mocked(apiRequest).mockRejectedValue(new ApiError("Not found", 404));
    render(<SourcePage />);
    expect(
      await screen.findByRole("heading", { name: "Source not found" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Back to research" }),
    ).toHaveAttribute("href", "/research");
  });

  it("shows the error message, not the 404 state, on other failures", async () => {
    vi.mocked(apiRequest).mockRejectedValue(
      new ApiError("Server exploded", 500),
    );
    render(<SourcePage />);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Server exploded",
    );
    expect(screen.queryByText("Source not found")).not.toBeInTheDocument();
  });
});

// T-135: the passage that the stored search or clause question named in the link holds.
describe("SourcePage: the cited passage", () => {
  const before = "🏠 First section.\n\n";
  const passage = "Second 🏠 section.";
  const text = before + passage + "\nTrailing text.";
  // Code-point offsets, as the API counts them (the emoji is one code point, two UTF-16 units).
  const location = {
    start_char: Array.from(before).length,
    end_char: Array.from(before).length + Array.from(passage).length,
  };
  const withPassage = {
    ...statute,
    full_text: text,
    source_excerpt: passage,
    passage_location: location,
  };
  const scroll = vi.fn();

  beforeEach(() => {
    vi.mocked(apiRequest).mockReset();
    scroll.mockReset();
    // jsdom has no scrollIntoView.
    Object.defineProperty(HTMLElement.prototype, "scrollIntoView", {
      configurable: true,
      value: scroll,
    });
  });
  afterEach(() => {
    Reflect.deleteProperty(HTMLElement.prototype, "scrollIntoView");
  });

  it("shows an answer's cited passage before the full text and leads back to the answer", async () => {
    mocks.search = "retrieval_id=ret_1&cited=1";
    vi.mocked(apiRequest).mockResolvedValue(withPassage);
    render(<SourcePage />);
    const heading = await screen.findByRole("heading", { name: "Cited passage" });
    expect(apiRequest).toHaveBeenCalledWith("/sources/42?retrieval_id=ret_1", "token");
    const quote = document.querySelector("blockquote.jx-quote")!;
    expect(quote.textContent).toBe(passage);
    const fullText = screen.getByText("Full text · not AI-generated");
    expect(
      heading.compareDocumentPosition(fullText) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "← Back to the answer" }),
    ).toHaveAttribute("href", "/research/answer?retrieval_id=ret_1");
  });

  it("heads a passage from the results page as matched and leads back to the stored results", async () => {
    mocks.search = "retrieval_id=ret_1&query_id=qry_1";
    vi.mocked(apiRequest).mockResolvedValue(withPassage);
    render(<SourcePage />);
    await screen.findByRole("heading", { name: "Passage this search matched" });
    expect(screen.queryByText("Cited passage")).toBeNull();
    expect(
      screen.getByRole("link", { name: "← Back to the results" }),
    ).toHaveAttribute("href", "/research/results?query_id=qry_1&retrieval_id=ret_1");
    expect(screen.queryByRole("link", { name: "← Back to the answer" })).toBeNull();
  });

  it("asks for a clause question's passage and leads back to the document", async () => {
    mocks.search = "question_id=cq_1&document_id=doc_1&cited=1";
    vi.mocked(apiRequest).mockResolvedValue(withPassage);
    render(<SourcePage />);
    await screen.findByRole("heading", { name: "Cited passage" });
    expect(apiRequest).toHaveBeenCalledWith("/sources/42?question_id=cq_1", "token");
    expect(
      screen.getByRole("link", { name: "← Back to the document" }),
    ).toHaveAttribute("href", "/documents/doc_1");
  });

  it("marks exactly the located passage on a jump, scrolls it to the middle and focuses it", async () => {
    mocks.search = "retrieval_id=ret_1&cited=1";
    vi.mocked(apiRequest).mockResolvedValue(withPassage);
    const { container } = render(<SourcePage />);
    const jump = await screen.findByRole("button", { name: "Jump to the passage" });
    // Nothing is marked before the click.
    expect(container.querySelector("mark")).toBeNull();

    fireEvent.click(jump);
    const mark = container.querySelector("mark")!;
    expect(mark.textContent).toBe(passage);
    expect(mark.parentElement!.textContent).toBe(text); // no character lost around the mark
    expect(scroll).toHaveBeenCalledWith({ block: "center" });
    expect(document.activeElement).toBe(mark);

    // A second click, after the reader scrolled away, jumps again.
    fireEvent.click(jump);
    expect(scroll).toHaveBeenCalledTimes(2);
  });

  it("shows a sentence instead of the jump button when the passage has no location", async () => {
    mocks.search = "retrieval_id=ret_1&cited=1";
    vi.mocked(apiRequest).mockResolvedValue({ ...withPassage, passage_location: null });
    render(<SourcePage />);
    await screen.findByRole("heading", { name: "Cited passage" });
    screen.getByText(
      "The text below has changed since this passage was found, so it cannot be shown in place.",
    );
    expect(screen.queryByRole("button", { name: "Jump to the passage" })).toBeNull();
  });

  it("marks nothing when the location lies outside the text", async () => {
    mocks.search = "retrieval_id=ret_1&cited=1";
    vi.mocked(apiRequest).mockResolvedValue({
      ...withPassage,
      passage_location: { start_char: 5, end_char: 9999 },
    });
    const { container } = render(<SourcePage />);
    fireEvent.click(await screen.findByRole("button", { name: "Jump to the passage" }));
    expect(container.querySelector("mark")).toBeNull();
    expect(scroll).not.toHaveBeenCalled();
  });

  it("shows no passage when the search does not list the source", async () => {
    mocks.search = "retrieval_id=ret_1&cited=1";
    vi.mocked(apiRequest).mockResolvedValue({
      ...statute,
      source_excerpt: null,
      passage_location: null,
    });
    render(<SourcePage />);
    await screen.findByRole("heading", { name: "Sales or use tax" });
    expect(screen.queryByText("Cited passage")).toBeNull();
    expect(screen.queryByRole("button", { name: "Jump to the passage" })).toBeNull();
    expect(document.querySelectorAll("blockquote")).toHaveLength(1); // the full text only
  });
});
