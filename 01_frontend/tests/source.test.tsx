import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import SourcePage from "../src/app/sources/[id]/page";
import { ApiError } from "../src/lib/api";

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  apiRequest: vi.fn(),
  id: "1637", // the [id] segment of the page's address
  search: "", // the query string of the page's address
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: true, getToken: mocks.getToken }),
}));
vi.mock("next/navigation", () => ({
  useParams: () => ({ id: mocks.id }),
  useSearchParams: () => new URLSearchParams(mocks.search),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));
// Only the network call is faked; ApiError stays the real class, so the page's instanceof holds
vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
}));

// A statute section as GET /sources/1637 answers it, with a short stand-in for the full text.
const STATUTE = {
  id: 1637,
  source_type: "statute",
  title: "Return of deposits; deductions; liability",
  citation: "Ind. Code § 32-31-3-12",
  jurisdiction: "US-IN",
  source_url: "https://example.test/section",
  date: null,
  date_kind: "effective_date",
  full_text: "Test full text.",
  chunk_count: 1,
  case_law: null,
  statute: { code_title: "32", title_name: "PROPERTY", section: "32-31-3-12", history: "" },
};

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mocks.search = "";
});

describe("source page", () => {
  it("puts the link to the original source below the full text", async () => {
    mocks.apiRequest.mockResolvedValue(STATUTE);
    render(<SourcePage />);
    const link = await screen.findByRole("link", {
      name: "Open the full statute section at its original source",
    });
    expect(link.getAttribute("href")).toBe("https://example.test/section");
    const quote = document.querySelector("blockquote")!;
    expect(quote.textContent).toBe("Test full text.");
    // compareDocumentPosition sets the FOLLOWING bit when the link comes after the quote.
    expect(quote.compareDocumentPosition(link) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    // Just this one link opens the source; a merge once put a second one back in the header.
    const sourceLinks = screen.getAllByRole("link").filter(
      (a) => a.getAttribute("href") === "https://example.test/section",
    );
    expect(sourceLinks).toHaveLength(1);
  });

  it("says the source was not found when the API answers 404", async () => {
    mocks.apiRequest.mockRejectedValue(new ApiError("Not found", 404));
    render(<SourcePage />);
    await screen.findByText("Source not found");
    const back = screen.getByRole("link", { name: "Back to research" });
    expect(back.getAttribute("href")).toBe("/research");
  });

  it("leads back to the answer it was opened from", async () => {
    mocks.search = "retrieval_id=ret_abc"; // as the answer page's citation links open it
    mocks.apiRequest.mockResolvedValue(STATUTE);
    render(<SourcePage />);
    await screen.findByRole("heading", { name: STATUTE.title });
    const back = screen.getByRole("link", { name: "← Back to the answer" });
    expect(back.getAttribute("href")).toBe("/research/answer?retrieval_id=ret_abc");
  });

  it("has no link back to an answer when opened directly", async () => {
    mocks.apiRequest.mockResolvedValue(STATUTE);
    render(<SourcePage />);
    await screen.findByRole("heading", { name: STATUTE.title });
    expect(screen.queryByRole("link", { name: "← Back to the answer" })).toBeNull();
  });

  it("shows a statute's code title and section number in the header", async () => {
    mocks.apiRequest.mockResolvedValue(STATUTE);
    render(<SourcePage />);
    await screen.findByRole("heading", { name: STATUTE.title });
    const header = document.querySelector("header")!;
    expect(header.textContent).toContain("Title 32 (PROPERTY) · Section 32-31-3-12");
  });
});
