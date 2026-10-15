import "@testing-library/jest-dom/vitest";
import Link from "next/link";
import { SourceQuote } from "./source-quote";
import type { Corpus } from "./corpus-stamp";
import { DisclaimerBanner } from "./disclaimer-banner";

export type Citation = {
  marker: number; // the N in "[N]" inside the answer text
  source_id: number; // a law.source_id_seq id, accepted by GET /sources/{id}
  citation: string;
  title: string;
  excerpt: string; // verbatim chunk text
  corpus?: Corpus | null;
};

export function CitedAnswer({
  answer,
  citations,
}: {
  answer: string;
  citations: Citation[];
}) {
  const byMarker = new Map(citations.map((c) => [c.marker, c]));
  const parts = answer.split(/(\[\d+\])/);

  return (
    <div className="space-y-6">
      <DisclaimerBanner />
      <p className="whitespace-pre-wrap">
        {parts.map((part, i) => {
          const match = part.match(/^\[(\d+)\]$/);
          const cite = match ? byMarker.get(Number(match[1])) : undefined;
          if (!cite) return <span key={i}>{part}</span>; // plain text, including unknown markers
          return (
            <sup key={i}>
              <Link
                href={`/sources/${cite.source_id}`}
                aria-label={`Source ${cite.marker}: ${cite.citation}`}
                className="px-0.5 font-bold underline"
              >
                [{cite.marker}]
              </Link>
            </sup>
          );
        })}
      </p>
      <section aria-label="Sources" className="space-y-5">
        {citations.map((c) => (
          <SourceQuote
            key={c.marker}
            sourceId={c.source_id}
            citation={c.citation}
            title={c.title}
            excerpt={c.excerpt}
            corpus={c.corpus}
          />
        ))}
      </section>
    </div>
  );
}
