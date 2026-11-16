import { CitationMarker } from "./citation-marker";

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

export function AnswerSentences({
  sentences,
  passages,
  hrefFor,
}: {
  sentences: AnswerSentence[];
  passages: ReadonlyMap<string, string>; // source_id → the passage the stored search holds
  hrefFor: (sourceId: string) => string; // the source page's address for a citation
}) {
  // `relative` makes each marker's popover span the answer's width, right under its line.
  return (
    <p className="jx-answer relative">
      {sentences.map((sentence) => (
        <span key={sentence.sentence_id}>
          {sentence.text}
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
