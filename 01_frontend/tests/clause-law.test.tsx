import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ClauseLaw } from "../src/app/documents/[documentId]/clause-law";
import type { ClauseLawLookup } from "../src/lib/documents";

vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));
afterEach(cleanup);
const lookup: ClauseLawLookup = {
  retrieval_id: "ret_saved", jurisdiction: "US-IN", status: "results_found",
  sources: [{source_id: "123", title: "Renewal law", citation: "Test citation", excerpt: "Exact legal passage."}],
};
it("shows saved evidence and links to the same retrieval snapshot", () => {
  render(<ClauseLaw documentId="doc-1" lookup={lookup} />);
  expect(screen.getByText("Indiana + federal law")).toBeTruthy();
  expect(screen.getByText("Exact legal passage.")).toBeTruthy();
  expect(screen.getByRole("link", {name: "Test citation"}).getAttribute("href")).toBe("/sources/123?retrieval_id=ret_saved&document_id=doc-1");
});
it("uses the title when a citation is absent", () => {
  render(<ClauseLaw documentId="doc-1" lookup={{...lookup, sources: [{...lookup.sources[0], citation: ""}]}} />);
  expect(screen.getByRole("link", {name: "Renewal law"})).toBeTruthy();
});
it("shows the federal scope and empty result without source links", () => {
  render(<ClauseLaw documentId="doc-1" lookup={{...lookup, jurisdiction: "US-FED", status: "no_relevant_results", sources: []}} />);
  expect(screen.getByText("Federal law only")).toBeTruthy();
  expect(screen.getByText("No law found in your jurisdiction for this clause type.")).toBeTruthy();
  expect(screen.queryByRole("link")).toBeNull();
});
it.each(["pending", "running"] as const)("shows unfinished status for %s", status => {
  render(<ClauseLaw documentId="doc-1" lookup={{...lookup, status, sources: []}} />);
  expect(screen.getByRole("status").textContent).toContain("not finished");
  expect(screen.queryByText(/No law found/)).toBeNull();
});
it("does not call a failed search an empty success", () => {
  render(<ClauseLaw documentId="doc-1" lookup={{...lookup, status: "failed", sources: []}} />);
  expect(screen.getByText(/The law lookup could not finish/)).toBeTruthy();
  expect(screen.queryByText(/No law found/)).toBeNull();
});
it("renders nothing without a lookup", () => {
  const {container} = render(<ClauseLaw documentId="doc-1" lookup={null} />);
  expect(container.innerHTML).toBe("");
});
it("cuts a long excerpt to one line and keeps its text", () => {
  const excerpt = "The landlord shall return the security deposit within forty-five days. ".repeat(30);
  render(<ClauseLaw documentId="doc-1" lookup={{...lookup, sources: [{...lookup.sources[0], excerpt}]}} />);
  const paragraph = screen.getByText(excerpt.trim());
  expect(paragraph.classList.contains("line-clamp-1")).toBe(true);
  expect(paragraph.textContent).toBe(excerpt);
});
