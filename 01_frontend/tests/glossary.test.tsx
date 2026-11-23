import "@testing-library/jest-dom/vitest";
import { readFileSync } from "node:fs";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AnswerSentences } from "@/app/components/answer-sentences";
import { GlossaryScope, GlossaryText } from "@/app/components/glossary";
import { SiteFooter } from "@/app/components/site-footer";
import { ClauseExplanation, NOT_STARTED } from "@/app/documents/[documentId]/explanations";
import GlossaryPage from "@/app/glossary/page";
import SavedAnswerPage from "@/app/research/history/answer/[answerId]/page";
import { ApiError } from "@/lib/api";
import type { Clause } from "@/lib/documents";
import {
  findOccurrences,
  markedPieces,
  quotedRanges,
  termKey,
  type GlossaryTerm,
  type Piece,
} from "@/lib/glossary";

// The glossary (US-01-I, T-139): the matcher, the one mark per term, the tooltip, the page and
// its search, and the places that show marks. GET /glossary is faked; every other export of
// the API module stays real, so ApiError is the real class.

const mocks = vi.hoisted(() => ({ apiRequest: vi.fn() }));

vi.mock("@/lib/api", async () => ({
  ...(await vi.importActual("@/lib/api")),
  apiRequest: mocks.apiRequest,
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    isLoaded: true,
    isSignedIn: true,
    userId: "user-one",
    getToken: async () => "token",
  }),
}));

vi.mock("next/navigation", () => ({
  useParams: () => ({ answerId: "answer-1" }),
}));

vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));

// The terms as the API sends them: sorted alphabetically, ignoring case.
const TERMS: GlossaryTerm[] = [
  {
    term: "attorney's fees",
    definition: "The money paid to a lawyer for legal work.",
    see_also: ["damages"],
  },
  { term: "damages", definition: "Money a court orders one side to pay the other.", see_also: [] },
  {
    term: "landlord",
    definition: "The person or company that owns a rental and rents it out.",
    see_also: ["tenant"],
  },
  {
    term: "lease",
    definition: "A written agreement to rent a home for a set time.",
    see_also: ["landlord", "tenant"],
  },
  { term: "statute", definition: "A law passed by a legislature.", see_also: [] },
  {
    term: "statute of limitations",
    definition: "The deadline for bringing a lawsuit.",
    see_also: ["statute"],
  },
  { term: "tenant", definition: "A person who rents a home from a landlord.", see_also: ["lease"] },
];

const TENANT = TERMS[6];

// A made-up term with capitals, a hyphen and two spaces, for the search and the anchor id.
const LEASE_PURCHASE: GlossaryTerm = {
  term: "Lease-Purchase  Agreement",
  definition: "A rental that lets the renter buy the home later.",
  see_also: [],
};
const TERMS_WITH_CAPITALS: GlossaryTerm[] = [
  LEASE_PURCHASE,
  { term: "option", definition: "A right to buy something later.", see_also: [LEASE_PURCHASE.term] },
];
const DISCLAIMER = "Research, not legal advice.";

// GET /glossary answers with these terms; any other path is unexpected in these tests.
function serveGlossary(terms: GlossaryTerm[] = TERMS) {
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path === "/glossary") return { terms, disclaimer: DISCLAIMER };
    throw new Error(`unexpected request ${path}`);
  });
}

function glossaryRequests(): number {
  return mocks.apiRequest.mock.calls.filter(([path]) => path === "/glossary").length;
}

// The marked words of a text when every term may carry its mark.
function marksIn(text: string): string[] {
  const all = new Set(TERMS.map((term) => termKey(term.term)));
  return markedPieces(text, TERMS, all)
    .filter((piece: Piece) => piece.term)
    .map((piece) => piece.text);
}

beforeEach(() => {
  mocks.apiRequest.mockReset();
  serveGlossary();
});

afterEach(cleanup);

describe("the matcher: whole words", () => {
  it("marks a term standing as a whole word", () => {
    expect(marksIn("the tenant pays")).toEqual(["tenant"]);
  });

  it("does not mark a term inside a longer word or with a plural ending", () => {
    expect(marksIn("the subtenant pays")).toEqual([]);
    expect(marksIn("the tenants pay")).toEqual([]);
  });

  it("ignores case and keeps the text's own spelling", () => {
    const pieces = markedPieces("The Tenant pays.", TERMS, new Set(["tenant"]));
    const mark = pieces.find((piece) => piece.term);
    expect(mark?.text).toBe("Tenant");
    expect(mark?.term?.term).toBe("tenant");
  });

  it("gives the text back when the pieces are joined", () => {
    const text = "The Tenant and the landlord signed a lease; the tenant pays.";
    const pieces = markedPieces(text, TERMS, new Set(["tenant", "landlord", "lease"]));
    expect(pieces.map((piece) => piece.text).join("")).toBe(text);
    expect(pieces.filter((piece) => piece.term)).toHaveLength(3); // the first "Tenant" only
  });

  it("treats a hyphen as a word boundary and keeps a possessive's mark on the word", () => {
    expect(marksIn("a co-tenant moved in")).toEqual(["tenant"]);
    expect(marksIn("the tenant's deposit")).toEqual(["tenant"]);
  });

  it("marks a term written with a straight apostrophe where the text has a curly one", () => {
    const pieces = markedPieces("He paid the attorney’s fees.", TERMS, new Set(["attorney's fees"]));
    const mark = pieces.find((piece) => piece.term);
    expect(mark?.text).toBe("attorney’s fees");
    expect(mark?.term?.term).toBe("attorney's fees");
  });

  it("puts the mark on the first occurrence of a term and leaves a later one plain", () => {
    const text = "The Tenant and the landlord signed a lease; the tenant pays.";
    const pieces = markedPieces(text, TERMS, new Set(["tenant"]));
    expect(pieces.map((piece) => [piece.text, piece.term?.term ?? null])).toEqual([
      ["The ", null],
      ["Tenant", "tenant"],
      [" and the landlord signed a lease; the tenant pays.", null],
    ]);
  });
});

describe("the matcher: longest first", () => {
  it("marks a longer term once and never also the shorter term inside it", () => {
    const occurrences = findOccurrences("The statute of limitations ran out.", TERMS);
    expect(occurrences.map((occurrence) => occurrence.term.term)).toEqual([
      "statute of limitations",
    ]);
  });

  it("keeps the shorter term hidden inside a second, unmarked occurrence of the longer one", () => {
    const text = "The statute of limitations ran out; the statute of limitations is two years.";
    const pieces = markedPieces(text, TERMS, new Set(["statute of limitations", "statute"]));
    expect(pieces.filter((piece) => piece.term).map((piece) => piece.text)).toEqual([
      "statute of limitations",
    ]);
  });
});

describe("the matcher: quoted text skipped", () => {
  it("does not mark a term inside straight double quotation marks", () => {
    expect(marksIn('The clause says "the tenant pays" each month.')).toEqual([]);
  });

  it("does not mark a term inside curly double quotation marks", () => {
    expect(marksIn("The clause says “the tenant pays” each month.")).toEqual([]);
  });

  it("does not mark a term inside straight or curly single quotation marks", () => {
    expect(marksIn("The clause says 'the tenant pays' each month.")).toEqual([]);
    expect(marksIn("The clause says ‘the tenant pays’ each month.")).toEqual([]);
  });

  it("does not take the apostrophes of landlord's and tenants' for quotation marks", () => {
    const text = "The landlord's notice reached the tenants' lease.";
    expect(quotedRanges(text)).toEqual([]);
    expect(marksIn(text)).toEqual(["landlord", "lease"]);
  });

  it("still skips a single-quoted phrase that holds an apostrophe", () => {
    const text = "It is called 'the landlord's lease' in the file.";
    expect(quotedRanges(text)).toEqual([[13, 35]]);
    expect(marksIn(text)).toEqual([]);
  });
});

// Two pieces of prose in one scope, the first of them shown or not.
function TwoPieces({ withFirst }: { withFirst: boolean }) {
  return (
    <GlossaryScope>
      {withFirst && (
        <p data-testid="first">
          <GlossaryText text="First, the tenant pays." />
        </p>
      )}
      <p data-testid="second">
        <GlossaryText text="Then the tenant stays." />
      </p>
    </GlossaryScope>
  );
}

describe("one mark per term", () => {
  it("marks the term in the first piece of the page only", async () => {
    render(<TwoPieces withFirst />);
    const marks = await screen.findAllByRole("button", { name: "tenant" });
    expect(marks).toHaveLength(1);
    expect(screen.getByTestId("first")).toContainElement(marks[0]);
  });

  it("moves the mark to the first piece in page order when that piece is mounted later", async () => {
    const { rerender } = render(<TwoPieces withFirst={false} />);
    const before = await screen.findByRole("button", { name: "tenant" });
    expect(screen.getByTestId("second")).toContainElement(before);

    rerender(<TwoPieces withFirst />);
    await waitFor(() => {
      expect(within(screen.getByTestId("first")).getByRole("button", { name: "tenant" })).toBeVisible();
    });
    expect(screen.getAllByRole("button", { name: "tenant" })).toHaveLength(1);
  });

  it("moves the mark to the next piece when the first one unmounts", async () => {
    const { rerender } = render(<TwoPieces withFirst />);
    await screen.findByRole("button", { name: "tenant" });

    rerender(<TwoPieces withFirst={false} />);
    await waitFor(() => {
      expect(within(screen.getByTestId("second")).getByRole("button", { name: "tenant" })).toBeVisible();
    });
  });

  it("renders plain text outside a scope and requests nothing", () => {
    render(<GlossaryText text="The tenant pays." />);
    expect(screen.getByText("The tenant pays.")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(mocks.apiRequest).not.toHaveBeenCalled();
  });

  it("does not request the glossary again for a second page's prose", async () => {
    const { rerender } = render(
      <GlossaryScope>
        <GlossaryText text="The tenant pays." />
      </GlossaryScope>,
    );
    await screen.findByRole("button", { name: "tenant" });

    // A page without prose, then a second page with prose, under the same scope.
    rerender(
      <GlossaryScope>
        <p>No prose here.</p>
      </GlossaryScope>,
    );
    rerender(
      <GlossaryScope>
        <GlossaryText text="The landlord fixes the heat." />
      </GlossaryScope>,
    );
    await screen.findByRole("button", { name: "landlord" });
    expect(glossaryRequests()).toBe(1);
  });

  // Beyond the table: the scope's own rule that a failed load is tried again.
  it("leaves the prose plain when the load fails and tries again when prose next appears", async () => {
    mocks.apiRequest.mockRejectedValueOnce(new Error("offline"));
    const { rerender } = render(
      <GlossaryScope>
        <GlossaryText text="The tenant pays." />
      </GlossaryScope>,
    );
    await waitFor(() => expect(glossaryRequests()).toBe(1));
    expect(screen.queryByRole("button")).not.toBeInTheDocument();

    rerender(
      <GlossaryScope>
        <p>No prose here.</p>
      </GlossaryScope>,
    );
    rerender(
      <GlossaryScope>
        <GlossaryText text="The tenant stays." />
      </GlossaryScope>,
    );
    await screen.findByRole("button", { name: "tenant" });
    expect(glossaryRequests()).toBe(2);
  });
});

// One marked term in a scope, and its tooltip.
async function renderMark(text = "The Tenant pays.") {
  render(
    <GlossaryScope>
      <GlossaryText text={text} />
    </GlossaryScope>,
  );
  const button = await screen.findByRole("button", { name: "Tenant" });
  const tip = within(button).getByRole("tooltip");
  return { button, tip };
}

// The pointer leaves the term. jsdom works out `:hover` from the last mouse event, and a click
// counts as hovering until a mouseout; a browser has already ended the hover when it fires
// pointerleave. So the mouseout comes first here, as the hover's end, then the pointerleave.
function leaveWithPointer(button: HTMLElement) {
  fireEvent.mouseOut(button);
  fireEvent.pointerLeave(button);
}

describe("the tooltip", () => {
  it("is a jx-term button named by the term's own text and described by its tooltip", async () => {
    const { button, tip } = await renderMark();
    expect(button).toHaveAttribute("type", "button");
    expect(button).toHaveClass("jx-term");
    expect(button).toHaveAttribute("aria-describedby", tip.id);
    expect(tip).toHaveClass("jx-term-tip");
    expect(within(tip).getByText("Glossary")).toHaveClass("jx-label");
    expect(within(tip).getByText(TENANT.term).tagName).toBe("STRONG");
    expect(tip).toHaveTextContent(`Glossary${TENANT.term}: ${TENANT.definition}`);
    // Until a click, the stylesheet alone decides whether it shows.
    expect(tip.style.display).toBe("");
  });

  it("pins the tooltip open on a click", async () => {
    const { button, tip } = await renderMark();
    fireEvent.click(button);
    expect(tip.style.display).toBe("block");
  });

  it("hides a pinned tooltip on the next click", async () => {
    const { button, tip } = await renderMark();
    fireEvent.click(button);
    fireEvent.click(button);
    expect(tip.style.display).toBe("none");
  });

  it("stays hidden when the pointer leaves while the term has the focus, until the focus leaves too", async () => {
    const { button, tip } = await renderMark();
    act(() => button.focus());
    fireEvent.click(button);
    fireEvent.click(button);
    expect(tip.style.display).toBe("none");

    leaveWithPointer(button); // the focus would still show it through the stylesheet
    expect(tip.style.display).toBe("none");

    act(() => button.blur());
    expect(tip.style.display).toBe("");
  });

  it("returns a hidden tooltip to the stylesheet once the pointer leaves a term without the focus", async () => {
    const { button, tip } = await renderMark();
    fireEvent.click(button);
    fireEvent.click(button);
    leaveWithPointer(button);
    expect(tip.style.display).toBe("");
  });

  it("hides a pinned tooltip on Escape", async () => {
    const { button, tip } = await renderMark();
    act(() => button.focus());
    fireEvent.click(button);
    fireEvent.keyDown(button, { key: "Escape" });
    expect(tip.style.display).toBe("none");
  });

  it("leaves a pinned tooltip to the stylesheet on Escape when the term has no focus", async () => {
    const { button, tip } = await renderMark();
    fireEvent.click(button);
    fireEvent.keyDown(document, { key: "Escape" });
    expect(tip.style.display).toBe("");
  });

  it("unpins the tooltip on a press elsewhere", async () => {
    const { button, tip } = await renderMark();
    fireEvent.click(button);
    fireEvent.pointerDown(document.body);
    expect(tip.style.display).toBe("");
  });

  it("hides a tooltip shown by the keyboard's focus alone on Escape, until the focus leaves", async () => {
    const { button, tip } = await renderMark();
    act(() => button.focus());
    fireEvent.keyDown(button, { key: "Escape" });
    expect(tip.style.display).toBe("none");

    act(() => button.blur());
    expect(tip.style.display).toBe("");
  });

  it("unpins an open tooltip when the term loses the focus", async () => {
    const { button, tip } = await renderMark();
    act(() => button.focus());
    fireEvent.click(button);
    expect(tip.style.display).toBe("block");

    act(() => button.blur());
    expect(tip.style.display).toBe("");
  });

  // Where the tooltip hangs. jsdom has no layout, so a test gives the window a width and the
  // term a place by hand; "relative" is what the stylesheet sets on the term on a wide screen.
  function placeTerm(button: HTMLElement, left: number, position = "relative") {
    Object.defineProperty(document.documentElement, "clientWidth", { value: 1000, configurable: true });
    button.style.position = position;
    button.getBoundingClientRect = () => ({ left }) as DOMRect;
  }

  // The window's width set by placeTerm is removed, so other tests see jsdom's own.
  afterEach(() => {
    delete (document.documentElement as { clientWidth?: number }).clientWidth;
  });

  it("hangs the tooltip from the term's right edge when the term stands in the right half of the window", async () => {
    const { button, tip } = await renderMark();
    placeTerm(button, 700);
    fireEvent.pointerEnter(button);
    expect(tip.style.left).toBe("auto");
    expect(tip.style.right).toBe("0px");
  });

  it("leaves the tooltip at the term's left edge when the term stands in the left half", async () => {
    const { button, tip } = await renderMark();
    placeTerm(button, 300);
    fireEvent.pointerEnter(button);
    expect(tip.style.left).toBe("");
    expect(tip.style.right).toBe("");
  });

  it("places the tooltip again when the keyboard's focus arrives", async () => {
    const { button, tip } = await renderMark();
    placeTerm(button, 700);
    act(() => button.focus());
    expect(tip.style.right).toBe("0px");

    act(() => button.blur());
    placeTerm(button, 300);
    act(() => button.focus());
    expect(tip.style.left).toBe("");
    expect(tip.style.right).toBe("");
  });

  it("leaves the placing to the stylesheet on a narrow screen", async () => {
    const { button, tip } = await renderMark();
    placeTerm(button, 700, "static");
    fireEvent.pointerEnter(button);
    expect(tip.style.left).toBe("");
    expect(tip.style.right).toBe("");
  });

  it("keeps the tooltip's place while it is pinned open and hidden", async () => {
    const { button, tip } = await renderMark();
    placeTerm(button, 700);
    fireEvent.pointerEnter(button);
    fireEvent.click(button);
    expect(tip.style.display).toBe("block");
    expect(tip.style.right).toBe("0px");

    fireEvent.click(button);
    expect(tip.style.display).toBe("none");
    expect(tip.style.right).toBe("0px");
  });

  it("keeps the stylesheet rules that show the tooltip on hover and on focus", () => {
    const css = readFileSync("src/app/components/ui/ui.css", "utf8");
    expect(css).toContain(".jx-term:hover .jx-term-tip");
    expect(css).toContain(".jx-term:focus .jx-term-tip");
  });
});

// The terms of the page's list, in their order.
function listedTerms(): string[] {
  return Array.from(document.querySelectorAll("dt")).map((dt) => dt.textContent ?? "");
}

function searchBox(): HTMLInputElement {
  return screen.getByLabelText("Search the glossary");
}

describe("the glossary page", () => {
  it("lists every term in the API's order with its definition", async () => {
    render(<GlossaryPage />);
    await screen.findByText(TENANT.definition);
    expect(listedTerms()).toEqual(TERMS.map((term) => term.term));
    for (const term of TERMS) expect(screen.getByText(term.definition).tagName).toBe("DD");
    expect(document.getElementById("term-attorney-s-fees")).toHaveTextContent("attorney's fees");
    expect(document.getElementById("term-statute-of-limitations")).toBeInTheDocument();
    // One heading, and every control styled by the shared component set.
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Glossary");
    expect(
      screen.getByText(
        "Plain-language meanings of legal terms that appear in Jurix. They are general information, not legal advice.",
      ),
    ).toBeInTheDocument();
    expect(searchBox()).toHaveAttribute("id", "glossary-search");
    expect(searchBox()).toHaveAttribute("type", "search");
    for (const control of document.querySelectorAll("button, input")) {
      expect(control.className).toMatch(/\bjx-/);
    }
    expect(mocks.apiRequest).toHaveBeenCalledWith("/glossary");
  });

  it("links each See also term to its anchor and clears the search on a click", async () => {
    render(<GlossaryPage />);
    await screen.findByText(TENANT.definition);
    fireEvent.change(searchBox(), { target: { value: "written agreement" } });
    expect(listedTerms()).toEqual(["lease"]);

    const link = screen.getByRole("link", { name: "tenant" });
    expect(link).toHaveAttribute("href", "#term-tenant");
    fireEvent.click(link);
    expect(searchBox()).toHaveValue("");
    expect(document.getElementById("term-tenant")).toHaveTextContent("tenant");
    expect(listedTerms()).toHaveLength(TERMS.length);
    // The site header is sticky: without this offset the jump's target lands under it (measured
    // in a browser on 11/23; jsdom has no layout, so the class is what a test can pin).
    expect(document.getElementById("term-tenant")).toHaveClass("scroll-mt-24");
  });

  it("shows the loading line while the glossary loads", () => {
    mocks.apiRequest.mockImplementation(() => new Promise(() => {}));
    render(<GlossaryPage />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading the glossary…");
  });

  it("shows an error with Try again, which loads the glossary again", async () => {
    mocks.apiRequest.mockRejectedValueOnce(
      new ApiError("The glossary could not be loaded.", 503, "service_unavailable", [], {
        retryable: true,
      }),
    );
    render(<GlossaryPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("The glossary could not be loaded.");

    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await screen.findByText(TENANT.definition);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(glossaryRequests()).toBe(2);
  });

  it("shows the empty state when the glossary has no terms", async () => {
    serveGlossary([]);
    render(<GlossaryPage />);
    expect(await screen.findByText("The glossary has no terms yet.")).toBeInTheDocument();
    expect(screen.queryByLabelText("Search the glossary")).not.toBeInTheDocument();
  });
});

describe("the glossary page's search", () => {
  it("narrows the list as the reader types, by term, ignoring case and outer spaces", async () => {
    render(<GlossaryPage />);
    await screen.findByText(TENANT.definition);
    fireEvent.change(searchBox(), { target: { value: "  STAT" } });
    expect(listedTerms()).toEqual(["statute", "statute of limitations"]);
    fireEvent.change(searchBox(), { target: { value: "  STATUTE OF " } });
    expect(listedTerms()).toEqual(["statute of limitations"]);
  });

  it("matches the typed text in a definition too", async () => {
    render(<GlossaryPage />);
    await screen.findByText(TENANT.definition);
    fireEvent.change(searchBox(), { target: { value: "Lawyer" } });
    expect(listedTerms()).toEqual(["attorney's fees"]);
  });

  it("finds a capitalized word of a definition when the reader types lower case", async () => {
    render(<GlossaryPage />);
    await screen.findByText(TENANT.definition);
    fireEvent.change(searchBox(), { target: { value: "the deadline" } });
    expect(listedTerms()).toEqual(["statute of limitations"]);
  });

  it("finds a term stored with capitals when the reader types lower case", async () => {
    serveGlossary(TERMS_WITH_CAPITALS);
    render(<GlossaryPage />);
    await screen.findByText(LEASE_PURCHASE.definition);
    fireEvent.change(searchBox(), { target: { value: "lease-purchase" } });
    expect(listedTerms()).toEqual([LEASE_PURCHASE.term]);
  });

  it("gives a term an anchor in lower case, each run of other characters one hyphen", async () => {
    serveGlossary(TERMS_WITH_CAPITALS);
    render(<GlossaryPage />);
    await screen.findByText(LEASE_PURCHASE.definition);
    expect(document.getElementById("term-lease-purchase-agreement")).toHaveTextContent(
      "Lease-Purchase Agreement",
    );
    expect(screen.getByRole("link", { name: /Lease-Purchase/ })).toHaveAttribute(
      "href",
      "#term-lease-purchase-agreement",
    );
  });

  it("says how many of the terms are shown", async () => {
    render(<GlossaryPage />);
    const count = await screen.findByText(`Showing ${TERMS.length} of ${TERMS.length} terms`);
    expect(count).toHaveAttribute("aria-live", "polite");
    fireEvent.change(searchBox(), { target: { value: "landlord" } });
    // "landlord" itself, and the tenant's definition ("…from a landlord").
    expect(count).toHaveTextContent(`Showing 2 of ${TERMS.length} terms`);
  });

  it("says that no term matches when the search finds none", async () => {
    render(<GlossaryPage />);
    await screen.findByText(TENANT.definition);
    fireEvent.change(searchBox(), { target: { value: "zoning" } });
    expect(screen.getByText("No term matches “zoning”.")).toBeInTheDocument();
    expect(listedTerms()).toEqual([]);
  });
});

describe("where it shows", () => {
  it("marks a term in an answer's sentence, and not in a cited passage opened from its marker", async () => {
    render(
      <GlossaryScope>
        <AnswerSentences
          sentences={[
            {
              sentence_id: "s1",
              text: "The landlord must return the deposit.",
              citations: [
                { citation_number: 1, source_id: "law-1", citation: "Code A", title: "Deposits" },
              ],
            },
          ]}
          sources={[{ source_id: "law-1", excerpt: "A landlord shall return the deposit." }]}
          hrefFor={(sourceId) => `/sources/${sourceId}`}
        />
      </GlossaryScope>,
    );
    expect(await screen.findByRole("button", { name: "landlord" })).toHaveClass("jx-term");

    fireEvent.click(screen.getByRole("button", { name: "Source 1: Code A. Show the cited passage" }));
    const passage = screen.getByRole("blockquote");
    expect(passage).toHaveTextContent("A landlord shall return the deposit.");
    expect(passage.querySelector(".jx-term")).toBeNull();
  });

  it("marks a term in a clause's explanation", async () => {
    const clause: Clause = {
      clause_id: "c1",
      position: 0,
      heading: null,
      text: "Lessee shall pay rent monthly.",
      start_char: 0,
      end_char: 30,
      heading_path: [],
      section_position: null,
      is_continuation: false,
      explanation: {
        text: "The tenant pays rent every month.",
        word_count: 6,
        advice_check: "not_flagged",
        created_at: "2026-11-20T18:00:00Z",
      },
    };
    render(
      <GlossaryScope>
        <ClauseExplanation clause={clause} progress={NOT_STARTED} />
      </GlossaryScope>,
    );
    const mark = await screen.findByRole("button", { name: "tenant" });
    expect(mark.closest("p")).toHaveClass("relative");
    expect(screen.queryByRole("button", { name: "Lessee" })).not.toBeInTheDocument();
  });

  it("marks a term in a sentence of the saved-answer page", async () => {
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === "/glossary") return { terms: TERMS, disclaimer: DISCLAIMER };
      return {
        answer_id: "answer-1",
        query_id: "q1",
        retrieval_id: "r1",
        status: "answered",
        word_count: 5,
        sentences: [
          {
            sentence_id: "s1",
            text: "The tenant may sue.",
            citations: [{ citation_number: 1, source_id: "law-1", citation: "Code A" }],
          },
        ],
        validation_report: null,
        validation_version: "legacy",
        case_treatment_notice: "Case treatment notice.",
      };
    });
    render(
      <GlossaryScope>
        <SavedAnswerPage />
      </GlossaryScope>,
    );
    const mark = await screen.findByRole("button", { name: "tenant" });
    expect(mark.closest("p")).toHaveClass("relative");
  });

  it("links Glossary from the footer to /glossary", () => {
    render(<SiteFooter />);
    expect(screen.getByRole("link", { name: "Glossary" })).toHaveAttribute("href", "/glossary");
  });

  it("wraps every page of the root layout in GlossaryScope", () => {
    const layout = readFileSync("src/app/layout.tsx", "utf8");
    expect(layout).toContain('import { GlossaryScope } from "./components/glossary";');
    // Whatever the line breaks: the scope sits directly inside SiteShell, around the pages.
    expect(layout).toMatch(
      /<SiteShell>\s*<GlossaryScope>\s*\{children\}\s*<\/GlossaryScope>\s*<\/SiteShell>/,
    );
  });
});
