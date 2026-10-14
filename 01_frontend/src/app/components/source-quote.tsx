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
    <figure className="space-y-2">
      <p className="text-xs font-bold uppercase tracking-wide">
        Quoted from source · not AI-generated
      </p>
      <blockquote className="whitespace-pre-wrap border-l-4 border-amber-600 bg-amber-50 p-4 font-serif text-base leading-relaxed text-amber-950 dark:bg-amber-950/30 dark:text-amber-50">
        {excerpt}
      </blockquote>
      <figcaption className="text-sm">
        <cite className="font-semibold not-italic">{citation}</cite> · {title} ·{" "}
        <Link href={`/sources/${sourceId}`} className="underline">
          View full text
        </Link>
      </figcaption>
      <CorpusStamp corpus={corpus} />
    </figure>
  );
}
