import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { CorpusStamp } from "@/app/components/corpus-stamp";
import { SourceQuote } from "@/app/components/source-quote";
import { CitedAnswer } from "@/app/components/cited-answer";

const corpus = {
  source_name: "uscode",
  last_refreshed: "2026-10-02T12:00:00Z",
};

afterEach(cleanup);

describe("CorpusStamp", () => {
  it("shows the source name and the latest refresh date", () => {
    const { container } = render(<CorpusStamp corpus={corpus} />);
    expect(screen.getByText("uscode")).toBeInTheDocument();
    expect(container).toHaveTextContent("Corpus last refreshed Oct 2, 2026");
  });

  it("falls back to 'not recorded' when no run date exists, keeping the source name", () => {
    render(
      <CorpusStamp corpus={{ source_name: "uscode", last_refreshed: null }} />,
    );
    expect(screen.getByText("uscode")).toBeInTheDocument();
    expect(
      screen.getByText(/Corpus refresh date not recorded/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/last refreshed/i)).not.toBeInTheDocument();
  });

  it("falls back when there is no corpus info at all", () => {
    render(<CorpusStamp corpus={null} />);
    expect(
      screen.getByText(/Corpus refresh date not recorded/),
    ).toBeInTheDocument();
  });

  it("falls back instead of showing 'Invalid Date' for an unparseable date", () => {
    render(
      <CorpusStamp
        corpus={{ source_name: null, last_refreshed: "not-a-date" }}
      />,
    );
    expect(
      screen.getByText(/Corpus refresh date not recorded/),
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
    expect(container).toHaveTextContent("Corpus last refreshed Oct 2, 2026");
  });

  it("SourceQuote shows the fallback when no corpus info is given", () => {
    render(<SourceQuote sourceId={1} citation="c" title="t" excerpt="e" />);
    expect(
      screen.getByText(/Corpus refresh date not recorded/),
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
      screen.getAllByText(/Corpus refresh date not recorded/),
    ).toHaveLength(1);
  });
});
