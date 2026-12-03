import "@testing-library/jest-dom/vitest";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CitationMarker } from "@/app/components/citation-marker";
import { GlossaryScope, GlossaryText } from "@/app/components/glossary";
import { SiteHeader } from "@/app/components/site-header";
import { escapeBelongsToDialog } from "@/lib/modal";

// Escape closes one layer at a time: while a modal dialog is open, a popup under it that listens
// for Escape on the document stays open. GET /glossary, Clerk and Next's link and navigation are
// mocked, so no server or account is needed.

const mocks = vi.hoisted(() => ({ apiRequest: vi.fn(), signedIn: false }));
vi.mock("@/lib/api", async () => ({
  ...(await vi.importActual("@/lib/api")),
  apiRequest: mocks.apiRequest,
}));
vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: mocks.signedIn, getToken: async () => "token" }),
  useClerk: () => ({ signOut: vi.fn() }),
}));
vi.mock("next/navigation", () => ({ usePathname: () => "/" }));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));

beforeEach(() => {
  mocks.signedIn = false;
  mocks.apiRequest.mockReset();
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path === "/glossary") {
      return {
        terms: [{ term: "tenant", definition: "A person who rents a home from a landlord.", see_also: [] }],
        disclaimer: "Research, not legal advice.",
      };
    }
    throw new Error(`unexpected request ${path}`);
  });
});
afterEach(() => {
  cleanup();
  document.querySelectorAll("dialog").forEach((dialog) => dialog.remove());
});

// An open modal dialog elsewhere in the page, such as the footer's "Report a problem".
function openDialogElsewhere() {
  const dialog = document.createElement("dialog");
  dialog.setAttribute("open", "");
  document.body.appendChild(dialog);
  return dialog;
}

describe("escapeBelongsToDialog", () => {
  function escape() {
    return new KeyboardEvent("keydown", { key: "Escape", cancelable: true });
  }

  it("is false while no dialog is open", () => {
    const popup = document.createElement("span");
    document.body.appendChild(popup);
    expect(escapeBelongsToDialog(escape(), popup)).toBe(false);
    expect(escapeBelongsToDialog(escape(), null)).toBe(false);
    popup.remove();
  });

  it("is true while a dialog is open elsewhere", () => {
    openDialogElsewhere();
    const popup = document.createElement("span");
    document.body.appendChild(popup);
    expect(escapeBelongsToDialog(escape(), popup)).toBe(true);
    expect(escapeBelongsToDialog(escape(), null)).toBe(true);
    popup.remove();
  });

  it("is false for a popup inside the open dialog", () => {
    const dialog = openDialogElsewhere();
    const popup = document.createElement("span");
    dialog.appendChild(popup);
    expect(escapeBelongsToDialog(escape(), popup)).toBe(false);
  });

  it("is true for a key a dialog has already handled, though no dialog is open any more", () => {
    const popup = document.createElement("span");
    document.body.appendChild(popup);
    const handled = escape();
    handled.preventDefault();
    expect(escapeBelongsToDialog(handled, popup)).toBe(true);
    popup.remove();
  });
});

describe("the citation popover", () => {
  function openPopover() {
    render(
      <p className="relative">
        A sentence.
        <CitationMarker number={1} citation="Ind. Code § 32-31-3-12" title="Return of deposits"
          passage="A landlord shall return the deposit." href="/sources/1637" />
      </p>,
    );
    fireEvent.click(screen.getByRole("button", { name: /Show the cited passage/ }));
    expect(screen.getByRole("blockquote")).toBeInTheDocument();
  }

  it("stays open on Escape while a dialog is open elsewhere", () => {
    openPopover();
    openDialogElsewhere();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.getByRole("blockquote")).toBeInTheDocument();
  });

  it("closes on Escape while no dialog is open", () => {
    openPopover();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("blockquote")).toBeNull();
  });
});

describe("a pinned glossary tooltip", () => {
  async function pinTooltip() {
    render(
      <GlossaryScope>
        <GlossaryText text="The tenant pays." />
      </GlossaryScope>,
    );
    const button = await screen.findByRole("button", { name: "tenant" });
    const tip = within(button).getByRole("tooltip");
    fireEvent.click(button);
    expect(tip.style.display).toBe("block");
    return tip;
  }

  it("stays pinned on Escape while a dialog is open elsewhere", async () => {
    const tip = await pinTooltip();
    openDialogElsewhere();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(tip.style.display).toBe("block");
  });

  it("is unpinned on Escape while no dialog is open", async () => {
    const tip = await pinTooltip();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(tip.style.display).toBe("");
  });
});

describe("the phone menu", () => {
  function openMenu() {
    render(<SiteHeader />);
    fireEvent.click(screen.getByRole("button", { name: "Menu" }));
    expect(document.getElementById("jx-mobile-nav")).not.toBeNull();
  }

  it("stays open on Escape while a dialog is open elsewhere", () => {
    openMenu();
    openDialogElsewhere();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(document.getElementById("jx-mobile-nav")).not.toBeNull();
  });

  it("closes on Escape while no dialog is open", () => {
    openMenu();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(document.getElementById("jx-mobile-nav")).toBeNull();
  });
});

describe("the research menu", () => {
  // Only a signed-in user has the Research link and its menu. The account requests fail here,
  // which leaves the header without a name.
  function openResearchMenu() {
    mocks.signedIn = true;
    render(<SiteHeader />);
    fireEvent.click(screen.getByRole("button", { name: "Research menu" }));
    expect(screen.getByRole("link", { name: "Past searches" })).toBeInTheDocument();
  }

  it("stays open on Escape while a dialog is open elsewhere", () => {
    openResearchMenu();
    openDialogElsewhere();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.getByRole("link", { name: "Past searches" })).toBeInTheDocument();
  });

  it("closes on Escape while no dialog is open", () => {
    openResearchMenu();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("link", { name: "Past searches" })).toBeNull();
  });
});

// The order in a browser: the shared Dialog handles Escape itself, marks the key handled and is
// already gone from the page when the key reaches the document. A capture listener on the
// document stands in for the Dialog: it marks the key handled before the popups hear it.
function pressHandledEscape() {
  const handled = (event: Event) => event.preventDefault();
  document.addEventListener("keydown", handled, { capture: true });
  const event = new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true });
  act(() => {
    document.dispatchEvent(event);
  });
  document.removeEventListener("keydown", handled, { capture: true });
  expect(event.defaultPrevented).toBe(true);
}

describe("an Escape already handled by a dialog that has closed", () => {
  it("leaves the citation popover open", () => {
    render(
      <p className="relative">
        A sentence.
        <CitationMarker number={1} citation="Ind. Code § 32-31-3-12" title="Return of deposits"
          passage="A landlord shall return the deposit." href="/sources/1637" />
      </p>,
    );
    fireEvent.click(screen.getByRole("button", { name: /Show the cited passage/ }));
    pressHandledEscape();
    expect(screen.getByRole("blockquote")).toBeInTheDocument();
  });

  it("leaves a pinned glossary tooltip pinned", async () => {
    render(
      <GlossaryScope>
        <GlossaryText text="The tenant pays." />
      </GlossaryScope>,
    );
    const button = await screen.findByRole("button", { name: "tenant" });
    fireEvent.click(button);
    pressHandledEscape();
    expect(within(button).getByRole("tooltip").style.display).toBe("block");
  });

  it("leaves the phone menu open", () => {
    render(<SiteHeader />);
    fireEvent.click(screen.getByRole("button", { name: "Menu" }));
    pressHandledEscape();
    expect(document.getElementById("jx-mobile-nav")).not.toBeNull();
  });

  it("leaves the research menu open", () => {
    mocks.signedIn = true;
    render(<SiteHeader />);
    fireEvent.click(screen.getByRole("button", { name: "Research menu" }));
    pressHandledEscape();
    expect(screen.getByRole("link", { name: "Past searches" })).toBeInTheDocument();
  });
});
