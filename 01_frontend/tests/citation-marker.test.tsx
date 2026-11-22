import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));

import { CitationMarker } from "@/app/components/citation-marker";

const HREF = "/sources/1637?retrieval_id=ret_1&cited=1";
// A stored passage keeps its line breaks.
const PASSAGE = "(a) Upon termination of a rental agreement,\na landlord shall return the deposit.";
const MARKER = "Source 1: Ind. Code § 32-31-3-12. Show the cited passage";

function renderMarker(passage: string | null) {
  return render(
    <p className="relative">
      A sentence.
      <CitationMarker
        number={1}
        citation="Ind. Code § 32-31-3-12"
        title="Return of deposits; deductions; liability"
        passage={passage}
        href={HREF}
      />
    </p>,
  );
}

afterEach(cleanup);

describe("CitationMarker", () => {
  it("stays a plain link to the source page when no passage is stored", () => {
    renderMarker(null);
    const link = screen.getByRole("link", { name: "Source 1: Ind. Code § 32-31-3-12" });
    expect(link).toHaveAttribute("href", HREF);
    expect(link.textContent).toBe("[1]");
    // It looks like a marker that has a passage: the same class on the link and on the button.
    expect(link).toHaveClass("jx-marker");
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("opens the cited passage on a click, with its head line and a link to the full text", () => {
    renderMarker(PASSAGE);
    const marker = screen.getByRole("button", { name: MARKER });
    expect(marker.textContent).toBe("[1]");
    expect(marker).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("Open the full text")).toBeNull();

    fireEvent.click(marker);
    expect(marker).toHaveAttribute("aria-expanded", "true");
    screen.getByText(
      "Cited passage · Ind. Code § 32-31-3-12 · Return of deposits; deductions; liability",
    );
    // The passage character for character, line break included.
    expect(screen.getByRole("blockquote").textContent).toBe(PASSAGE);
    expect(screen.getByRole("link", { name: "Open the full text" })).toHaveAttribute(
      "href",
      HREF,
    );
    // The marker controls the popover it opened.
    const panel = document.getElementById(marker.getAttribute("aria-controls")!);
    expect(panel).toContainElement(screen.getByRole("blockquote"));
  });

  it("closes on a second click of the marker", () => {
    renderMarker(PASSAGE);
    const marker = screen.getByRole("button", { name: MARKER });
    fireEvent.click(marker);
    fireEvent.click(marker);
    expect(marker).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("blockquote")).toBeNull();
  });

  it("closes on Close and gives the focus back to the marker", () => {
    renderMarker(PASSAGE);
    const marker = screen.getByRole("button", { name: MARKER });
    fireEvent.click(marker);
    const close = screen.getByRole("button", { name: "Close" });
    close.focus();

    fireEvent.click(close);
    expect(screen.queryByRole("blockquote")).toBeNull();
    expect(marker).toHaveAttribute("aria-expanded", "false");
    expect(document.activeElement).toBe(marker);
  });

  it("closes on Escape and gives the focus back to the marker", () => {
    renderMarker(PASSAGE);
    const marker = screen.getByRole("button", { name: MARKER });
    fireEvent.click(marker);
    screen.getByRole("blockquote").focus();

    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("blockquote")).toBeNull();
    expect(document.activeElement).toBe(marker);
  });

  it("closes on a press outside, and stays open on a press inside the popover", () => {
    renderMarker(PASSAGE);
    fireEvent.click(screen.getByRole("button", { name: MARKER }));

    fireEvent.pointerDown(screen.getByRole("blockquote"));
    expect(screen.getByRole("blockquote")).toBeInTheDocument();

    fireEvent.pointerDown(document.body);
    expect(screen.queryByRole("blockquote")).toBeNull();
  });
});
