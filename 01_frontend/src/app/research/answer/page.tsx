"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { DisclaimerBanner } from "../../components/disclaimer-banner";

// The types below are the parts of the response of POST /research/generate that the page
// reads; the whole schema is 02_backend/app/schemas/generation.py.

// One citation of a sentence, shown as the marker [citation_number] linking to its source.
type Citation = {
  citation_number: number; // in order of first appearance; a source cited again keeps its number
  source_id: string; // the source page is /sources/{source_id}
  // True when the server's checks (existence and support, 02_backend/app/services/generation.py)
  // passed for this citation.
  validated: boolean;
  citation: string; // for example "Ind. Code § 32-31-3-12"
  title: string; // the section's heading, or the case name
};

// One sentence of the answer with its citations, at least one each.
type Sentence = {
  sentence_id: string; // "sent_1", "sent_2", … in the answer's order
  text: string;
  citations: Citation[];
};

// The answer for one retrieval. With "insufficient_support" no sentence passed the checks:
// sentences is empty and message says so.
type Answer = {
  retrieval_id: string; // the search results the answer was written from
  status: "answered" | "insufficient_support";
  sentences: Sentence[];
  word_count: number; // counted by the server after the checks; the limit is 200
  message: string | null; // only with insufficient_support
  case_treatment_notice: string; // a fixed sentence about cited cases, shown under the sources
};

// The page is prerendered, and a prerendered page may read the address's query string only
// inside a Suspense boundary; the fallback shows until the browser renders with the real one.
export default function AnswerPage() {
  return (
    <Suspense fallback={<AnswerLoading />}>
      <AnswerForRetrieval />
    </Suspense>
  );
}

// The fallback: AnswerView's top, its heading and the disclaimer, above a loading line. A
// production build sends it as the page's first HTML, and every research view shows the
// disclaimer without scrolling.
function AnswerLoading() {
  return (
    <main className="mx-auto w-full max-w-3xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold">What the law says</h1>
      <DisclaimerBanner />
      <p role="status">Loading…</p>
    </main>
  );
}

// Another account or another retrieval id gets a fresh view: the key remounts AnswerView from
// empty state, so an earlier answer never stays on screen (Next keeps the page mounted when
// only the query string changes, and a sign-out only hides what is in state).
function AnswerForRetrieval() {
  const retrievalId = useSearchParams().get("retrieval_id");
  const { userId } = useAuth();
  return <AnswerView key={`${userId}:${retrievalId}`} retrievalId={retrievalId} />;
}

function AnswerView({ retrievalId }: { retrievalId: string | null }) {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  // attempt is a dependency only so that a "Try again" click re-runs the load.
  useEffect(() => {
    if (!isLoaded || !isSignedIn || !retrievalId) return;
    let active = true;
    async function load() {
      try {
        const token = await getToken();
        if (!active) return;
        const loaded: Answer = await apiRequest("/research/generate", token, {
          method: "POST",
          body: JSON.stringify({ retrieval_id: retrievalId }),
        });
        if (active) setAnswer(loaded);
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Unable to write an answer.");
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [attempt, getToken, isLoaded, isSignedIn, retrievalId]);

  return (
    <main className="mx-auto w-full max-w-3xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold">What the law says</h1>
      <DisclaimerBanner />
      {!isLoaded && <p role="status">Loading…</p>}
      {isLoaded && !isSignedIn && (
        <p>
          <Link className="underline" href="/authentication/sign-in">
            Sign in
          </Link>{" "}
          to see your answer.
        </p>
      )}
      {isSignedIn && !retrievalId && (
        <p>
          This page shows the answer for one search. Open it from your results,
          with a retrieval_id in the address.
        </p>
      )}
      {isSignedIn && error && (
        <>
          <p role="alert" className="text-red-700 dark:text-red-300">{error}</p>
          <div className="flex gap-4">
            <button
              type="button"
              className="underline"
              onClick={() => {
                setError("");
                setAttempt(attempt + 1);
              }}
            >
              Try again
            </button>
            <Link className="underline" href="/research/results">Your confirmed searches</Link>
          </div>
        </>
      )}
      {isSignedIn && retrievalId && !answer && !error && (
        <p role="status">Writing your answer…</p>
      )}
      {isSignedIn && answer && <AnswerReport answer={answer} />}
    </main>
  );
}

// The contract's citation link; the source page reads retrieval_id for its "← Back to the answer" link.
function sourceHref(citation: Citation, retrievalId: string) {
  return `/sources/${citation.source_id}?retrieval_id=${encodeURIComponent(retrievalId)}`;
}

// Each cited source once, for the list under the answer. The numbers are given in order of
// first appearance and a Map keeps insertion order, so the list below is already 1, 2, 3, …
// and matches the markers. A source cited by several sentences has a citation in each; its
// entry here counts as validated only when every one of them passed the server's checks.
function sources(answer: Answer): Citation[] {
  const byNumber = new Map<number, Citation>();
  for (const sentence of answer.sentences) {
    for (const citation of sentence.citations) {
      const listed = byNumber.get(citation.citation_number);
      byNumber.set(citation.citation_number, {
        ...citation,
        validated: (listed?.validated ?? true) && citation.validated,
      });
    }
  }
  return [...byNumber.values()];
}

// The answer: one paragraph with each sentence's numbered markers, its word count, then the
// sources by number and the case-treatment notice. An answer without support shows its message
// and nothing else.
function AnswerReport({ answer }: { answer: Answer }) {
  if (answer.status === "insufficient_support") return <p>{answer.message}</p>;
  return (
    <>
      <p className="text-lg leading-relaxed">
        {answer.sentences.map((sentence) => (
          <span key={sentence.sentence_id}>
            {sentence.text}
            {sentence.citations.map((citation) => (
              <Link
                key={citation.citation_number}
                href={sourceHref(citation, answer.retrieval_id)}
                className="ml-1 align-super text-sm underline"
                aria-label={`Source ${citation.citation_number}: ${citation.citation}`}
              >
                [{citation.citation_number}]
              </Link>
            ))}
            {" "}
          </span>
        ))}
      </p>
      <p className="text-sm text-right">{answer.word_count} words</p>
      <section aria-labelledby="sources" className="space-y-2">
        <h2 id="sources" className="text-xl font-bold">Sources</h2>
        <ol className="list-decimal pl-6">
          {sources(answer).map((citation) => (
            <li key={citation.citation_number}>
              <Link href={sourceHref(citation, answer.retrieval_id)} className="underline">
                {citation.citation}
              </Link>{" "}
              · {citation.title}
              {citation.validated && (
                <>
                  {" "}
                  <span className="text-sm text-green-700 dark:text-green-300">
                    Checked: supports the cited sentence
                  </span>
                </>
              )}
            </li>
          ))}
        </ol>
        <p className="text-sm">{answer.case_treatment_notice}</p>
      </section>
    </>
  );
}
