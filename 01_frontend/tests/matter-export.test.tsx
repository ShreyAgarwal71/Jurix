import { readFileSync } from "node:fs";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../src/lib/api";
import MatterExportPage from "../src/app/matters/[matterId]/export/page";

// Tests for a matter's export view (US-07-F, T-114): every kind of saved item, the disclaimer at
// the top and the bottom, printing only once everything has loaded, and the print stylesheet.

const mocks = vi.hoisted(() => ({ apiRequest: vi.fn(), routes: {} as Record<string, unknown> }));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: true, getToken: async () => "token" }),
}));
vi.mock("next/navigation", () => ({ useParams: () => ({ matterId: "m1" }) }));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));
vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
}));

const MATTER = {
  id: "m1",
  name: "Deposit dispute",
  description: "Kept $1,200 deposit after the move-out.",
  jurisdiction: "US-IN",
  status: "open",
  tags: ["housing"],
  research_query_id: null,
  created_at: "2026-11-12T12:00:00Z",
  updated_at: "2026-11-13T12:00:00Z",
};

const item = (id: string, item_type: string, item_id: string, title: string) => ({
  id,
  matter_id: "m1",
  item_type,
  item_id,
  added_at: "2026-11-12T12:00:00Z",
  title,
  citation: null,
  href: "/",
});

const HIT = {
  source_id: "s1",
  source_type: "statute",
  title: "Return of deposits",
  citation: "Ind. Code § 32-31-3-12",
  jurisdiction: "US-IN",
  court: null,
  decision_date: null,
  code_title: "32",
  section: "32-31-3-12",
  corpus_refreshed_at: "2026-10-11T15:45:31Z",
};

const ANSWER = {
  answer_id: "a1",
  status: "answered",
  message: null,
  sentences: [
    {
      sentence_id: "sent_1",
      text: "A landlord has 45 days to return a deposit.",
      citations: [{ citation_number: 1, source_id: "s1", citation: HIT.citation, title: HIT.title }],
    },
  ],
  available_sources: [HIT],
};

const STATUTE = {
  id: 2,
  source_type: "statute",
  title: "Federal credit reporting",
  citation: "15 U.S.C. § 1681",
  jurisdiction: "US-FED",
  source_url: "https://example.test/1681",
  date: null,
  date_kind: "effective_date",
  case_law: null,
  statute: { code_title: "15", title_name: "Commerce", section: "1681", history: "" },
  corpus: { current_through: "release point 119-138", last_refreshed: "2026-10-11T15:45:31Z" },
};

const CASE = {
  id: 3,
  source_type: "case_law",
  title: "Doe v. Roe",
  citation: "113 N.E.3d 611",
  jurisdiction: "US-IN",
  source_url: "https://example.test/doe",
  date: "2020-05-01",
  date_kind: "decision_date",
  case_law: { court: "ind", court_name: "Indiana Supreme Court", docket_number: "" },
  statute: null,
  corpus: null,
};

const DOCUMENT = {
  document_id: "d1",
  title: "Residential lease",
  format: "pdf",
  clause_count: 24,
  clauses: [],
};

const NOTE = {
  id: "n1",
  matter_id: "m1",
  body: "Call the landlord's office Monday.",
  created_at: "2026-11-12T12:00:00Z",
  updated_at: "2026-11-12T12:00:00Z",
};

function fullMatter() {
  mocks.routes = {
    "/matters/m1": MATTER,
    "/matters/m1/items": [
      item("i1", "answer", "a1", "My landlord kept my deposit"),
      item("i2", "statute", "2", STATUTE.title),
      item("i3", "case", "3", CASE.title),
      item("i4", "document", "d1", DOCUMENT.title),
    ],
    "/matters/m1/notes": [NOTE],
    "/answers/a1": ANSWER,
    "/sources/2": STATUTE,
    "/sources/3": CASE,
    "/documents/d1": DOCUMENT,
  };
}

function emptyMatter() {
  mocks.routes = { "/matters/m1": MATTER, "/matters/m1/items": [], "/matters/m1/notes": [] };
}

const exportButton = () => screen.getByRole("button", { name: "Export as PDF" });

afterEach(cleanup);
beforeEach(() => {
  mocks.apiRequest.mockReset();
  mocks.apiRequest.mockImplementation(async (path: string) => {
    const value = mocks.routes[path];
    if (value instanceof Error) throw value;
    if (value === undefined) throw new ApiError("Not found", 404);
    return value;
  });
  window.print = vi.fn();
});

describe("matter export view", () => {
  it("shows every kind of saved item", async () => {
    fullMatter();
    render(<MatterExportPage />);
    await screen.findByRole("heading", { level: 1, name: "Deposit dispute" });
    const section = (name: string) => within(screen.getByRole("region", { name }));

    section("Saved answers").getByText("My landlord kept my deposit");
    section("Saved answers").getByText(/A landlord has 45 days to return a deposit\. \[1\]/);
    section("Saved answers").getByText("Ind. Code § 32-31-3-12 (2026)");
    section("Statutes").getByText("15 U.S.C. § 1681 (2026)");
    section("Statutes").getByText(/Current through release point 119-138/);
    section("Cases").getByText("Doe v. Roe, 113 N.E.3d 611 (Ind. 2020)");
    section("Documents").getByText("Residential lease");
    section("Notes").getByText("Call the landlord's office Monday.");
    screen.getByText("Indiana + federal law");
    screen.getByText("housing");
  });

  it("puts the disclaimer at the top and the bottom", async () => {
    fullMatter();
    render(<MatterExportPage />);
    await screen.findByRole("heading", { level: 1, name: "Deposit dispute" });
    const disclaimers = screen.getAllByText("Research, not legal advice.");
    expect(disclaimers).toHaveLength(2);
    const article = screen.getByRole("article");
    expect(article.firstElementChild!.nextElementSibling!.textContent).toContain("Research, not legal advice.");
    expect(article.lastElementChild!.textContent).toContain("Research, not legal advice.");
  });

  it("keeps Export as PDF disabled until everything has loaded, then prints", async () => {
    fullMatter();
    render(<MatterExportPage />);
    expect(exportButton().hasAttribute("disabled")).toBe(true);
    await screen.findByRole("heading", { level: 1, name: "Deposit dispute" });
    expect(exportButton().hasAttribute("disabled")).toBe(false);
    fireEvent.click(exportButton());
    expect(window.print).toHaveBeenCalledTimes(1);
  });

  it("shows a failed part with Try again and never enables printing", async () => {
    fullMatter();
    mocks.routes["/answers/a1"] = new ApiError("The database is unavailable.", 503, "database_unavailable", [], {
      retryable: true,
      requestId: "req-1",
    });
    render(<MatterExportPage />);
    await screen.findByText(/The export couldn't be prepared/);
    expect(screen.getByText("Reference: database_unavailable, request req-1")).toBeTruthy();
    expect(exportButton().hasAttribute("disabled")).toBe(true);
    expect(screen.queryByRole("heading", { level: 1, name: "Deposit dispute" })).toBeNull();

    mocks.routes["/answers/a1"] = ANSWER;
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await screen.findByRole("heading", { level: 1, name: "Deposit dispute" });
    expect(exportButton().hasAttribute("disabled")).toBe(false);
  });

  it("copies every source, statutes first and each once", async () => {
    fullMatter();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    render(<MatterExportPage />);
    await screen.findByRole("heading", { level: 1, name: "Deposit dispute" });
    fireEvent.click(screen.getByRole("button", { name: "Copy all sources" }));
    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith(
        ["Ind. Code § 32-31-3-12 (2026)", "15 U.S.C. § 1681 (2026)", "Doe v. Roe, 113 N.E.3d 611 (Ind. 2020)"].join("\n"),
      ),
    );
  });

  it("says No sources to copy and lists each empty part on an empty matter", async () => {
    emptyMatter();
    render(<MatterExportPage />);
    await screen.findByRole("heading", { level: 1, name: "Deposit dispute" });
    expect(screen.getByRole("button", { name: "No sources to copy" }).hasAttribute("disabled")).toBe(true);
    for (const empty of ["No saved answers.", "No saved statutes.", "No saved cases.", "No saved documents.", "No notes."]) {
      screen.getByText(empty);
    }
  });

  it("shows Matter not found for a matter that is missing or someone else's", async () => {
    mocks.routes = {};
    render(<MatterExportPage />);
    expect(await screen.findByRole("heading", { name: "Matter not found" })).toBeTruthy();
    expect(exportButton().hasAttribute("disabled")).toBe(true);
  });

  it("hides the header, the menu and the buttons when printed", async () => {
    fullMatter();
    render(<MatterExportPage />);
    await screen.findByRole("heading", { level: 1, name: "Deposit dispute" });
    expect(exportButton().closest(".jx-no-print")).toBeTruthy();
    expect(screen.getByRole("link", { name: "← Back to the matter" }).closest(".jx-no-print")).toBeTruthy();

    const css = readFileSync("src/app/components/ui/ui.css", "utf8");
    const print = css.slice(css.indexOf("@media print"));
    for (const hidden of [".jx-header", ".jx-footer", ".jx-no-print", ".jx-btn"]) {
      expect(print).toContain(hidden);
    }
    expect(print).toMatch(/display: none !important/);
  });

  it("prints black text on a white page whatever the theme", () => {
    const css = readFileSync("src/app/components/ui/ui.css", "utf8");
    const print = css.slice(css.indexOf("@media print"));
    expect(print).toMatch(/body \{ background: #fff !important;/);
    expect(print).toMatch(/\*, \*::before, \*::after \{[^}]*color: #000 !important;/);
    expect(print).toMatch(/\*, \*::before, \*::after \{[^}]*border-color: #999 !important;/);
    expect(print).toMatch(/\.jx-muted \{ color: #000 !important; \}/);
  });

  it("shows a note's Markdown as it is shown on the matter page", async () => {
    fullMatter();
    mocks.routes["/matters/m1/notes"] = [{ ...NOTE, body: "**Called the landlord**\n\n- Asked for the list" }];
    render(<MatterExportPage />);
    await screen.findByRole("heading", { level: 1, name: "Deposit dispute" });
    const notes = within(screen.getByRole("region", { name: "Notes" }));

    expect(notes.getByText("Called the landlord").tagName).toBe("STRONG");
    expect(notes.getByRole("listitem").textContent).toBe("Asked for the list");
    expect(screen.getByRole("article").textContent).not.toContain("**");
  });
});
