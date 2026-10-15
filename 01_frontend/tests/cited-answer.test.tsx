import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { CitedAnswer, type Citation } from "@/app/components/cited-answer";

const citations: Citation[] = [
  {
    marker: 1,
    source_id: 101,
    citation: "4 U.S.C. § 113",
    title: "Sales tax",
    excerpt: "Excerpt one.",
  },
  {
    marker: 2,
    source_id: 205,
    citation: "123 N.E.3d 456",
    title: "Smith v. Jones",
    excerpt: "Excerpt two.",
  },
];

afterEach(cleanup);

describe("CitedAnswer", () => {
  it("links each marker to its source id", () => {
    render(
      <CitedAnswer
        answer="Notice is required [1]. Fees are capped [2]."
        citations={citations}
      />,
    );
    expect(
      screen.getByRole("link", { name: "Source 1: 4 U.S.C. § 113" }),
    ).toHaveAttribute("href", "/sources/101");
    expect(
      screen.getByRole("link", { name: "Source 2: 123 N.E.3d 456" }),
    ).toHaveAttribute("href", "/sources/205");
  });

  it("leaves a marker with no matching citation as plain text", () => {
    render(
      <CitedAnswer answer="Unsupported claim [3]." citations={citations} />,
    );
    expect(screen.getByText(/\[3\]/)).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: /Source 3/ }),
    ).not.toBeInTheDocument();
  });

  it("renders a quote block for every citation, pointing at the same ids", () => {
    render(<CitedAnswer answer="A [1] B [2]" citations={citations} />);
    const links = screen.getAllByRole("link", { name: "View full text" });
    expect(links.map((l) => l.getAttribute("href"))).toEqual([
      "/sources/101",
      "/sources/205",
    ]);
    expect(screen.getByText("Excerpt one.")).toBeInTheDocument();
  });
});
