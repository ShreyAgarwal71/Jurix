import Link from "next/link";
import { CorpusStamp, type Corpus } from "./corpus-stamp";

type SourceQuoteProps = {
  sourceId: number;
  citation: string;
  title: string;
  excerpt: string;
  corpus?: Corpus | null;
};

export function SourceQuote({
  sourceId,
  citation,
  title,
  excerpt,
  corpus,
}: SourceQuoteProps) {
  return (
    <figure className="jx-quote jx-stack-sm">
      <p className="jx-quote-head">
        Quoted from source · not AI-generated
      </p>
      <blockquote className="whitespace-pre-wrap">
        {excerpt}
      </blockquote>
      <figcaption className="jx-small">
        <cite className="font-semibold not-italic">{citation}</cite> · {title} ·{" "}
        <Link href={`/sources/${sourceId}`} className="jx-link">
          View full text
        </Link>
      </figcaption>
      <CorpusStamp corpus={corpus} />
    </figure>
  );
}
