import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { renderMarkdown } from "../src/lib/markdown";

// Tests for a note's Markdown (US-03-F, T-63): the heading lines.

afterEach(cleanup);

function show(text: string) {
  return render(<div>{renderMarkdown(text)}</div>).container.firstElementChild as HTMLElement;
}

describe("note Markdown headings", () => {
  it("shows a # line as a heading without its #, and the list under it", () => {
    const note = show("# Facts\n- **rent** late");
    expect(screen.getByRole("heading", { level: 4 }).textContent).toBe("Facts");
    expect(note.textContent).not.toContain("#");
    const item = screen.getByRole("listitem");
    expect(item.querySelector("strong")?.textContent).toBe("rent");
  });

  it("shows a ## line as the same heading", () => {
    show("## Timeline");
    expect(screen.getByRole("heading", { level: 4 }).textContent).toBe("Timeline");
  });

  it("keeps a # without a space after it as ordinary text", () => {
    const note = show("#1 priority");
    expect(screen.queryByRole("heading")).toBeNull();
    expect(note.querySelector("p")?.textContent).toBe("#1 priority");
  });

  it.each(["# ", "#   "])("keeps %j, a # with nothing after it, as ordinary text", (line) => {
    const note = show(line);
    expect(screen.queryByRole("heading")).toBeNull();
    expect(note.querySelector("p")?.textContent).toBe(line);
  });

  it("ends the paragraph before a heading", () => {
    const note = show("before\n# Middle\nafter");
    expect([...note.children].map((child) => `${child.tagName} ${child.textContent}`)).toEqual([
      "P before",
      "H4 Middle",
      "P after",
    ]);
  });

  it("keeps the inline formatting inside a heading", () => {
    show("# **Bold** title");
    const heading = screen.getByRole("heading", { level: 4 });
    expect(heading.textContent).toBe("Bold title");
    expect(heading.querySelector("strong")?.textContent).toBe("Bold");
  });
});
