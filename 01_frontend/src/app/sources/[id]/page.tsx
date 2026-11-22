"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, apiRequest } from "@/lib/api";
import { sourceItemType } from "@/lib/matters";
import { sourceHref } from "@/lib/sources";
import { AddToMatterButton } from "../../components/add-to-matter-button";
import { DisclaimerBanner } from "../../components/disclaimer-banner";
import { CorpusStamp, type Corpus } from "../../components/corpus-stamp";
import { FullText, PassageSection, type PassageLocation } from "./cited-passage";

type Source = {
  id: number;
  source_type: "statute" | "case_law";
  title: string;
  citation: string;
  jurisdiction: string;
  source_url: string;
  date: string | null;
  date_kind: "decision_date" | "effective_date";
  full_text: string;
  chunk_count: number;
  case_law: { court: string; court_name: string; docket_number: string } | null;
  statute: {
    code_title: string;
    title_name: string;
    section: string;
    history: string;
  } | null;
  corpus?: Corpus | null;
  retrieval_id?: string | null;
  cited_passage?: string | null;
  full_text_available?: boolean;
  // The passage the search or clause question named in the address holds for this source.
  source_excerpt?: string | null;
  passage_location?: PassageLocation | null;
};

const JURISDICTIONS: Record<string, string> = {
  "US-FED": "Federal",
  US: "Federal",
  "US-IN": "Indiana",
  IN: "Indiana",
};

export default function SourcePage() {
  const { id } = useParams<{ id: string }>();
  // Where the link came from (lib/sources.ts builds it). Read as strings, so the effect below
  // runs again only when they change; a page opened directly has none of them.
  const search = useSearchParams();
  const retrievalId = search.get("retrieval_id");
  const queryId = search.get("query_id");
  const questionId = search.get("question_id");
  const documentId = search.get("document_id");
  const cited = search.get("cited") === "1";
  const [jumps, setJumps] = useState(0);
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [source, setSource] = useState<Source | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | string | null>(null);
  const [loadRetry, setLoadRetry] = useState(0);

  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;
    let active = true;
    async function load() {
      setLoading(true);
      setSource(null);
      setError("");
      setNotFound(false);
      try {
        // The API's address has this page's shape: /sources/<id> with the stored search's id
        // and the clause question's. The API picks the passage (the search's when both are
        // given); without either id the request is /sources/<id>, as before.
        const data = await apiRequest(
          sourceHref(id, { retrievalId, questionId }),
          await getToken(),
        );
        if (active) setSource(data);
      } catch (e) {
        if (!active) return;
        // 404: no such source. 422: the id isn't a number. Both mean "not found" to the reader.
        if (e instanceof ApiError && (e.status === 404 || e.status === 422)) {
          setNotFound(true);
          setError(e);
        } else
          setError(
            e instanceof Error
              ? e
              : "Unable to load this source. Reload the page or check your input.",
          );
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken, id, isLoaded, isSignedIn, loadRetry, retrievalId, questionId]);

  const dateLabel =
    source?.date_kind === "decision_date" ? "Decided" : "Effective";

  return (
    <main className="mx-auto w-full max-w-3xl space-y-6 px-6 py-10">
      <BackLink
        retrievalId={retrievalId}
        queryId={queryId}
        documentId={documentId}
      />
      <DisclaimerBanner />
      {error && (
        <ErrorNotice
          error={error}
          onRetry={() => {
            setError(null);
            setLoadRetry((n) => n + 1);
          }}
        />
      )}
      {!isLoaded && <p role="status">Loading…</p>}
      {isLoaded && !isSignedIn && (
        <p>
          <Link className="underline" href="/authentication/sign-in">
            Sign in
          </Link>{" "}
          to read this source.
        </p>
      )}
      {isSignedIn && loading && !error && <p role="status">Loading source…</p>}

      {notFound && (
        <section className="space-y-3 rounded-lg border p-5">
          <h1 className="text-2xl font-bold">Source not found</h1>
          <p>
            We couldn&apos;t find a source with this ID. The link may be wrong,
            or the source may have been removed from the corpus.
          </p>
          <Link href="/research" className="underline">
            Back to research
          </Link>
        </section>
      )}

      {source && (
        <article className="space-y-5">
          <header className="space-y-2">
            <p className="text-sm font-bold uppercase tracking-wide">
              {source.source_type === "statute" ? "Statute" : "Court opinion"} ·{" "}
              {JURISDICTIONS[source.jurisdiction] ?? source.jurisdiction}
            </p>
            <h1 className="text-3xl font-bold">{source.title}</h1>
            <p className="text-lg font-semibold">{source.citation}</p>
            <p className="text-sm">
              {source.case_law && (
                <>
                  {source.case_law.court_name}
                  {source.case_law.docket_number && (
                    <> · No. {source.case_law.docket_number}</>
                  )}{" "}
                  ·{" "}
                </>
              )}
              {source.statute && (
                <>
                  Title {source.statute.code_title} ({source.statute.title_name}
                  ) · Section {source.statute.section} ·{" "}
                </>
              )}
              {source.date
                ? `${dateLabel} ${source.date}`
                : "No effective date stated by the source"}
            </p>
            <CorpusStamp corpus={source.corpus} />
            <AddToMatterButton
              itemType={sourceItemType(source.source_type)}
              itemId={String(source.id)}
            />
          </header>

          {(source.source_excerpt || source.cited_passage) && (
            <PassageSection
              excerpt={source.source_excerpt || source.cited_passage!}
              location={source.passage_location ?? null}
              cited={cited || Boolean(source.cited_passage)}
              onJump={() => setJumps((count) => count + 1)}
            />
          )}
          {source.full_text_available !== false ? (
            <>
              <p className="text-xs font-bold uppercase tracking-wide">Full text · not AI-generated</p>
              <FullText text={source.full_text} location={source.passage_location ?? null} jumps={jumps} />
            </>
          ) : (
            <p>The full text is no longer available in the corpus. The saved cited passage is shown above.</p>
          )}
          <p className="text-sm">
            <a
              href={source.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="underline"
            >
              Open the full{" "}
              {source.source_type === "statute" ? "statute section" : "opinion"}{" "}
              at its original source
            </a>
          </p>

          {source.statute?.history && (
            <section className="space-y-1">
              <h2 className="font-semibold">History</h2>
              <p className="text-sm">{source.statute.history}</p>
            </section>
          )}
        </article>
      )}
    </main>
  );
}

// Back to the page the link came from: the document, the stored results, or the answer.
function BackLink({
  retrievalId,
  queryId,
  documentId,
}: {
  retrievalId: string | null;
  queryId: string | null;
  documentId: string | null;
}) {
  if (documentId) {
    return (
      <Link className="underline" href={`/documents/${encodeURIComponent(documentId)}`}>
        ← Back to the document
      </Link>
    );
  }
  if (queryId) {
    // The stored search, not a new one: retrieval_id names it when the link carries it.
    const results = new URLSearchParams({ query_id: queryId });
    if (retrievalId) results.set("retrieval_id", retrievalId);
    return (
      <Link className="underline" href={`/research/results?${results}`}>
        ← Back to the results
      </Link>
    );
  }
  if (retrievalId) {
    return (
      <Link
        className="underline"
        href={`/research/answer?retrieval_id=${encodeURIComponent(retrievalId)}`}
      >
        ← Back to the answer
      </Link>
    );
  }
  return null;
}
