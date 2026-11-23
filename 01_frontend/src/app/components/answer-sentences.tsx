import { CitationMarker } from "./citation-marker";
import { GlossaryText } from "./glossary";

// An answer's sentences, each followed by its citation markers (US-07-D, T-134). The research
// answer and the clause answer both render their sentences with it.

type SentenceCitation = {
  citation_number: number;
  source_id: string;
  citation: string;
  title: string;
};

export type AnswerSentence = {
  sentence_id: string;
  text: string;
  citations: SentenceCitation[];
};

// A source the answer came with; `excerpt` is the passage its stored search holds for it.
type AnswerSource = { source_id: string; excerpt?: string };

export function AnswerSentences({
  sentences,
  sources,
  hrefFor,
}: {
  sentences: AnswerSentence[];
  sources: AnswerSource[]; // the answer's available_sources, which hold each cited passage
  hrefFor: (sourceId: string) => string; // the source page's address for a citation
}) {
  const passages = passagesBySource(sources);
  // `relative` makes each marker's popover span the answer's width, right under its line.
  return (
    <p className="jx-answer relative">
      {sentences.map((sentence) => (
        <span key={sentence.sentence_id}>
          <GlossaryText text={sentence.text} />
          {sentence.citations.map((citation) => (
            <CitationMarker
              key={citation.citation_number}
              number={citation.citation_number}
              citation={citation.citation}
              title={citation.title}
              passage={passages.get(citation.source_id) ?? null}
              href={hrefFor(citation.source_id)}
            />
          ))}{" "}
        </span>
      ))}
    </p>
  );
}

// The stored passage of each source, by source_id. A source without one is left out (an answer
// whose search is not stored returns none), and a marker that cites it stays a plain link.
function passagesBySource(sources: AnswerSource[]): Map<string, string> {
  const passages = new Map<string, string>();
  for (const source of sources) {
    if (source.excerpt) passages.set(source.source_id, source.excerpt);
  }
  return passages;
}
