import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { CorpusStamp } from "@/app/components/corpus-stamp";
import { SourceQuote } from "@/app/components/source-quote";
import { CitedAnswer } from "@/app/components/cited-answer";

const REFRESHED = "2026-10-02T12:00:00Z";
const corpus = {
  source_name: "uscode",
  last_refreshed: REFRESHED,
};
// The time shown depends on the machine's time zone and locale, so the
// expected text comes from the same call the component makes. Its spaces are
// made plain, as toHaveTextContent does with the page text, since some Node
// versions put a narrow no-break space before AM/PM.
const shown = new Date(REFRESHED)
  .toLocaleString(undefined, { timeZoneName: "short" })
  .replace(/\s+/g, " ");

afterEach(cleanup);

describe("CorpusStamp", () => {
  it("shows the source name and the latest refresh date", () => {
    const { container } = render(<CorpusStamp corpus={corpus} />);
    expect(screen.getByText("uscode")).toBeInTheDocument();
    expect(container).toHaveTextContent(`Corpus last refreshed on ${shown}`);
    const time = container.querySelector("time");
    expect(time).toHaveAttribute("datetime", REFRESHED);
  });

  it("falls back to 'Refresh date unavailable' when no run date exists, keeping the source name", () => {
    render(
      <CorpusStamp corpus={{ source_name: "uscode", last_refreshed: null }} />,
    );
    expect(screen.getByText("uscode")).toBeInTheDocument();
    expect(
      screen.getByText(/Refresh date unavailable/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/last refreshed/i)).not.toBeInTheDocument();
  });

  it("falls back when there is no corpus info at all", () => {
    render(<CorpusStamp corpus={null} />);
    expect(
      screen.getByText(/Refresh date unavailable/),
    ).toBeInTheDocument();
  });

  it("shows what the text is current through after the refresh date", () => {
    const { container } = render(
      <CorpusStamp
        corpus={{ ...corpus, current_through: "release point 119-138 (November 3, 2026)" }}
      />,
    );
    expect(container.querySelector("p")?.textContent?.replace(/\s+/g, " ")).toBe(
      `Source: uscode · Corpus last refreshed on ${shown} · Current through release point 119-138 (November 3, 2026)`,
    );
    expect(screen.queryByText(/Current-through date unavailable/)).not.toBeInTheDocument();
  });

  it("says the current-through date is unavailable when the label is null", () => {
    const { container } = render(
      <CorpusStamp corpus={{ ...corpus, current_through: null }} />,
    );
    expect(container.querySelector("p")?.textContent?.replace(/\s+/g, " ")).toBe(
      `Source: uscode · Corpus last refreshed on ${shown} · Current-through date unavailable`,
    );
  });

  it("says the current-through date is unavailable when the field is missing", () => {
    // `corpus` has no current_through at all, as a retrieval stored before the field existed.
    const { container } = render(<CorpusStamp corpus={corpus} />);
    expect(container).toHaveTextContent(
      `Corpus last refreshed on ${shown} · Current-through date unavailable`,
    );
    expect(screen.queryByText(/Current through /)).not.toBeInTheDocument();
  });

  it("falls back instead of showing 'Invalid Date' for an unparseable date", () => {
    render(
      <CorpusStamp
        corpus={{ source_name: null, last_refreshed: "not-a-date" }}
      />,
    );
    expect(
      screen.getByText(/Refresh date unavailable/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Invalid Date/)).not.toBeInTheDocument();
  });
});

describe("corpus info on results", () => {
  it("SourceQuote shows the corpus stamp", () => {
    const { container } = render(
      <SourceQuote
        sourceId={1}
        citation="c"
        title="t"
        excerpt="e"
        corpus={corpus}
      />,
    );
    expect(container).toHaveTextContent(`Corpus last refreshed on ${shown}`);
  });

  it("SourceQuote shows the fallback when no corpus info is given", () => {
    render(<SourceQuote sourceId={1} citation="c" title="t" excerpt="e" />);
    expect(
      screen.getByText(/Refresh date unavailable/),
    ).toBeInTheDocument();
  });

  it("CitedAnswer passes each citation's corpus info to its quote block", () => {
    render(
      <CitedAnswer
        answer="A [1] B [2]"
        citations={[
          {
            marker: 1,
            source_id: 101,
            citation: "c1",
            title: "t1",
            excerpt: "e1",
            corpus,
          },
          {
            marker: 2,
            source_id: 205,
            citation: "c2",
            title: "t2",
            excerpt: "e2",
            corpus: { source_name: "courtlistener", last_refreshed: null },
          },
        ]}
      />,
    );
    expect(screen.getByText("uscode")).toBeInTheDocument();
    expect(screen.getByText("courtlistener")).toBeInTheDocument();
    expect(
      screen.getAllByText(/Refresh date unavailable/),
    ).toHaveLength(1);
  });
});
