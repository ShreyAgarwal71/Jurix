import { readFileSync } from "node:fs";
import { useState } from "react";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ConfirmDialog, Dialog } from "../src/app/components/ui";
import { SiteHeader } from "../src/app/components/site-header";
import { SiteShell } from "../src/app/components/site-shell";
import { Walkthrough } from "../src/app/components/walkthrough";
import MatterPage from "../src/app/matters/[matterId]/page";
import ResearchPage from "../src/app/research/page";
import ResultsPage from "../src/app/research/results/page";

// Tests for Jurix by keyboard and on a phone (US-03-B-03, T-111). Clerk, next/link,
// next/navigation and the API are mocked, so no server or account is needed. jsdom has no
// layout, so the phone-width tests check the page's markup against the phone rules of ui.css.

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  apiRequest: vi.fn(),
  getMatter: vi.fn(),
  getMatterItems: vi.fn(),
  getNotes: vi.fn(),
  pathname: "/research",
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: true, getToken: mocks.getToken, userId: "user_test" }),
  useClerk: () => ({ signOut: vi.fn() }),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));
vi.mock("next/navigation", () => ({
  usePathname: () => mocks.pathname,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  useParams: () => ({ matterId: "matter-1" }),
  useSearchParams: () => ({ get: (name: string) => (name === "query_id" ? "qry_1" : null) }),
}));
vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
}));
vi.mock("../src/lib/matters", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/matters")>()),
  getMatter: mocks.getMatter,
  getMatterItems: mocks.getMatterItems,
}));
vi.mock("../src/lib/notes", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/notes")>()),
  getNotes: mocks.getNotes,
}));

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

const STATUTE = {
  rank: 1,
  source_id: "1637",
  source_type: "statute",
  title: "Return of deposits; deductions; liability",
  citation: "Ind. Code § 32-31-3-12",
  jurisdiction: "US-IN",
  source_name: "Indiana Code",
  source_url: "https://iga.in.gov/laws/2026/ic/titles/32#32-31-3-12",
  excerpt: "(a) Upon termination of a rental agreement, a landlord shall return the security deposit.",
  court: null,
  decision_date: null,
  code_title: "32",
  section: "32-31-3-12",
  effective_date: null,
  corpus_refreshed_at: "2026-10-03T01:51:00Z",
  score: 0.0328,
  vector_rank: 1,
  keyword_rank: 2,
  matched_by: ["vector", "keyword"],
};

const FOUND = {
  retrieval_id: "ret_1",
  query_id: "qry_1",
  facts_revision: 1,
  status: "results_found",
  jurisdiction: "US-IN",
  issue_category: "housing",
  hits: [STATUTE],
  message: null,
  disclaimer: "Research, not legal advice.",
  case_treatment_notice: "Jurix does not verify whether a cited case has been overruled or superseded.",
};

const MATTER = {
  id: "matter-1",
  name: "Deposit dispute",
  description: "Letters to the landlord",
  jurisdiction: "US-IN",
  status: "open",
  tags: ["housing"],
  research_query_id: null,
  created_at: "2026-10-24T14:00:00Z",
  updated_at: "2026-10-25T14:00:00Z",
};

const ITEM = {
  id: "item-1",
  matter_id: "matter-1",
  item_type: "statute",
  item_id: "1637",
  added_at: "2026-10-25T14:00:00Z",
  title: "Return of deposits; deductions; liability",
  citation: "Ind. Code § 32-31-3-12",
  href: "/sources/1637",
};

const PHONE = (() => {
  const css = readFileSync("src/app/components/ui/ui.css", "utf8");
  return css.slice(css.indexOf("/* Phone and tablet width (US-03-B-03"), css.indexOf("/* Print */"));
})();

function name(element: HTMLElement) {
  return (
    element.getAttribute("aria-label") ||
    (element as HTMLInputElement).labels?.[0]?.textContent ||
    element.textContent ||
    ""
  ).trim();
}

function tabOrder(root: ParentNode = document.body) {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)).map(name);
}

function openModal() {
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
}

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mocks.pathname = "/research";
  openModal();
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path === "/terms/status") return { accepted: true, version: "2026-10-04" };
    if (path === "/users/me") return { default_jurisdiction: null };
    if (path === "/auth/me") return { email: "rachel@example.com", role: "user" };
    if (path === "/research/retrieve") return FOUND;
    return { email: "rachel@example.com", display_name: "Rachel", theme: "system" };
  });
  mocks.getMatter.mockResolvedValue(MATTER);
  mocks.getMatterItems.mockResolvedValue([ITEM]);
  mocks.getNotes.mockResolvedValue([]);
});

describe("skip link", () => {
  it("is the first stop of Tab and moves the focus to the page", () => {
    render(
      <SiteShell>
        <p>Page content</p>
      </SiteShell>,
    );
    const first = document.body.querySelector<HTMLElement>(FOCUSABLE)!;
    expect(first.textContent).toBe("Skip to content");
    expect(first.getAttribute("href")).toBe("#content");
    const content = document.getElementById("content")!;
    expect(content.tabIndex).toBe(-1);
    expect(content.textContent).toBe("Page content");
    expect(readFileSync("src/app/components/ui/ui.css", "utf8")).toMatch(/\.jx-skip:focus \{ top: /);
  });
});

describe("focus order", () => {
  it("follows the research form in reading order, with a label on every field", async () => {
    render(<ResearchPage />);
    await screen.findByLabelText("Jurisdiction");

    const order = tabOrder();
    expect(order.slice(0, 4)).toEqual([
      "New search",
      "Describe your situation",
      "Jurisdiction",
      "Issue category",
    ]);
    expect(order.slice(4).map((example) => example.split("I ")[0])).toEqual([
      "My landlord kept my security deposit",
      "My employer didn't pay my overtime",
      "A gym won't let me cancel my contract",
    ]);
    for (const field of document.querySelectorAll<HTMLElement>("input, select, textarea")) {
      expect(name(field)).not.toBe("");
    }
    expect(document.querySelector("[tabindex]:not([tabindex='0']):not([tabindex='-1'])")).toBeNull();
  });

  it("saves the research request with Enter on Save research request, after the issue category", async () => {
    render(<ResearchPage />);
    fireEvent.change(await screen.findByLabelText("Jurisdiction"), { target: { value: "US-IN" } });
    fireEvent.change(screen.getByLabelText("Issue category"), { target: { value: "housing" } });
    fireEvent.change(screen.getByLabelText("Describe your situation"), {
      target: { value: "My landlord kept my whole security deposit." },
    });

    const save = screen.getByRole("button", { name: "Save research request" }) as HTMLButtonElement;
    const order = tabOrder();
    expect(order[order.indexOf("Issue category") + 1]).toBe("Save research request");
    expect(save.type).toBe("submit");
    expect(save.form).toBe(screen.getByLabelText("Jurisdiction").closest("form"));

    const answer = mocks.apiRequest.getMockImplementation()!;
    mocks.apiRequest.mockImplementation((path: string, ...rest: unknown[]) =>
      path === "/intake" ? new Promise(() => {}) : answer(path, ...rest),
    );
    save.focus();
    expect(document.activeElement).toBe(save);
    save.click();

    await waitFor(() =>
      expect(mocks.apiRequest).toHaveBeenCalledWith("/intake", "test-token", {
        method: "POST",
        body: JSON.stringify({
          jurisdiction: "US-IN",
          issue_category: "housing",
          description: "My landlord kept my whole security deposit.",
        }),
      }),
    );
    expect(save.getAttribute("aria-label")).toBe("Saving…");
  });

  it("puts the focus in a dialog, wraps Tab inside it and gives it back on Escape", () => {
    render(
      <ConfirmDialog trigger="Delete matter" title="Delete this matter?" confirmLabel="Delete" typeToConfirm="DELETE" danger onConfirm={vi.fn()}>
        <p>This cannot be undone.</p>
      </ConfirmDialog>,
    );
    const trigger = screen.getByRole("button", { name: "Delete matter" });
    trigger.focus();
    fireEvent.click(trigger);

    const dialog = document.querySelector("dialog")!;
    const typed = within(dialog).getByLabelText("Type DELETE to confirm");
    const cancel = within(dialog).getByRole("button", { name: "Cancel" });
    expect(dialog.hasAttribute("open")).toBe(true);
    expect(tabOrder(dialog)).toEqual(["Type DELETE to confirm", "Cancel"]);
    expect(document.activeElement).toBe(typed);

    fireEvent.keyDown(typed, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(cancel);
    fireEvent.keyDown(cancel, { key: "Tab" });
    expect(document.activeElement).toBe(typed);

    fireEvent.keyDown(typed, { key: "Escape" });
    expect(dialog.hasAttribute("open")).toBe(false);
    expect(document.activeElement).toBe(trigger);
  });

  it("gives the focus back when a dialog closes by leaving the page", () => {
    function Report() {
      const [shown, setShown] = useState(false);
      return (
        <>
          <button type="button" onClick={() => setShown(true)}>Report a problem</button>
          {shown && <Dialog open onClose={() => setShown(false)} title="Report a problem"><textarea aria-label="What happened" /></Dialog>}
        </>
      );
    }
    render(<Report />);
    const trigger = screen.getByRole("button", { name: "Report a problem" });
    trigger.focus();
    fireEvent.click(trigger);
    expect(document.activeElement).toBe(screen.getByLabelText("What happened"));

    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    expect(document.querySelector("dialog")).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it("leaves the closing to the page when the browser cancels the dialog", () => {
    const onClose = vi.fn();
    render(<Dialog open onClose={onClose} title="Delete this note?"><button type="button">Confirm delete</button></Dialog>);
    const cancel = new Event("cancel", { cancelable: true });

    fireEvent(document.querySelector("dialog")!, cancel);

    expect(onClose).toHaveBeenCalledTimes(1);
    expect(cancel.defaultPrevented).toBe(true);
  });

  it("keeps Tab inside the walkthrough's box", async () => {
    render(<Walkthrough onClose={vi.fn()} />);
    const box = await screen.findByRole("dialog");
    const skip = within(box).getByRole("button", { name: "Skip" });
    const next = within(box).getByRole("button", { name: "Next" });

    fireEvent.keyDown(next, { key: "Tab" });
    expect(document.activeElement).toBe(skip);
    fireEvent.keyDown(skip, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(next);
  });
});

describe("header menu by keyboard", () => {
  it("closes the phone menu with Escape and gives the focus back to Menu", async () => {
    render(<SiteHeader />);
    const menu = await screen.findByRole("button", { name: "Menu" });
    fireEvent.click(menu);
    expect(document.getElementById("jx-mobile-nav")).not.toBeNull();

    fireEvent.keyDown(document, { key: "Escape" });
    expect(document.getElementById("jx-mobile-nav")).toBeNull();
    expect(document.activeElement).toBe(menu);
  });

  it("closes the Research menu when Tab leaves it", async () => {
    render(<SiteHeader />);
    const nav = await screen.findByRole("navigation", { name: "Primary" });
    fireEvent.click(within(nav).getByRole("button", { name: "Research menu" }));
    const history = within(nav).getByRole("link", { name: "Past searches" });

    fireEvent.blur(history, { relatedTarget: within(nav).getByRole("link", { name: "Matters" }) });
    expect(within(nav).queryByRole("link", { name: "Past searches" })).toBeNull();
  });
});

describe("phone and tablet width", () => {
  it("makes buttons, list links and checkboxes at least 44px tall below 1024px", () => {
    const css = readFileSync("src/app/components/ui/ui.css", "utf8");
    expect(css).toMatch(/@media \(max-width: 1023px\) \{\s*\.jx-btn \{ min-height: 44px; \}/);
    expect(PHONE).toMatch(/^[^{]*@media \(max-width: 1023px\) \{/);
    expect(PHONE).toMatch(/:is\(li, div, section, nav\) > a\.jx-link,[^{]*\{[^}]*min-height: 44px;/);
    expect(PHONE).toMatch(/\.jx-check \{ min-height: 44px;/);
    expect(css).toMatch(/\.jx-table-wrap \{\s*overflow-x: auto;/);
  });

  it("lays the results page out in one column of cards with 44px controls", async () => {
    render(<ResultsPage />);
    const title = await screen.findByRole("link", { name: STATUTE.title });

    const card = title.closest("li")!;
    expect(card.classList.contains("jx-card")).toBe(true);
    expect(title.parentElement!.tagName).toBe("H2");
    expect(title.classList.contains("jx-link")).toBe(true);
    for (const button of document.querySelectorAll("button")) {
      expect(button.className).toMatch(/jx-btn|jx-marker|jx-term/);
    }
    expect(document.querySelector("[style*='width']")).toBeNull();
  });

  it("stacks the matter page in one column and gives its item links 44px", async () => {
    render(<MatterPage />);
    const item = await screen.findByRole("link", { name: ITEM.title });

    expect(item.classList.contains("jx-link")).toBe(true);
    expect(item.parentElement!.matches("li.jx-card")).toBe(true);
    const split = document.querySelector(".jx-split")!;
    expect(split.classList.contains("jx-grid")).toBe(true);
    const css = readFileSync("src/app/components/ui/ui.css", "utf8");
    const wide = css.slice(css.indexOf("@media (min-width: 768px) {\n  .jx-grid-2"));
    expect(wide.slice(0, wide.indexOf("\n}"))).toMatch(/\.jx-split \{ grid-template-columns:/);
    for (const button of document.querySelectorAll("button")) {
      expect(button.className).toMatch(/jx-btn|jx-marker|jx-term/);
    }
    expect(document.querySelector("[style*='width']")).toBeNull();
  });
});
