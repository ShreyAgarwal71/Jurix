import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { SourceQuote } from "@/app/components/source-quote";

afterEach(cleanup);

describe("SourceQuote", () => {
  it("renders the excerpt, citation, title and a link to the full text", () => {
    render(
      <SourceQuote
        sourceId={42}
        citation="4 U.S.C. § 113"
        title="Sales or use tax"
        excerpt="No State shall impose a tax."
      />,
    );
    expect(
      screen.getByText("No State shall impose a tax."),
    ).toBeInTheDocument();
    expect(screen.getByText("4 U.S.C. § 113")).toBeInTheDocument();
    expect(screen.getByText(/Sales or use tax/)).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "View full text" }),
    ).toHaveAttribute("href", "/sources/42");
  });

  it("labels the passage as not AI-generated", () => {
    render(<SourceQuote sourceId={1} citation="c" title="t" excerpt="e" />);
    expect(screen.getByText(/not AI-generated/i)).toBeInTheDocument();
  });
});
