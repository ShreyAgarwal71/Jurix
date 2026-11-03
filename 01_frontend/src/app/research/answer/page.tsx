"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { apiRequest, ApiError } from "@/lib/api";
import { AddToMatterButton } from "../../components/add-to-matter-button";
import { DisclaimerBanner } from "../../components/disclaimer-banner";
import { SaveAsMatterButton } from "../../components/save-as-matter-button";
import {
  CheckedLine,
  RemovedList,
  type ValidationReport,
  type ValidationVersion,
} from "../../components/validation-report";
import { SavedUrgencyBanner } from "../../components/urgency-banner";

// The types below are the parts of the response of POST /research/generate that the page
// reads; the whole schema is 02_backend/app/schemas/generation.py.

// One citation of a sentence, shown as the marker [citation_number] linking to its source.
type Citation = {
  citation_number: number; // in order of first appearance; a source cited again keeps its number
  source_id: string; // the source page is /sources/{source_id}
  // True when the server's checks (existence and support, 02_backend/app/services/generation.py)
  // passed for this citation.
  validated: boolean;
  // "passed" on an answer finished by both checks: the support check of this citation's
  // passage and the second, independent check of its sentence. Null or missing on a legacy
  // answer, stored before the second check existed.
  support_check?: "passed" | null;
  independent_check?: "passed" | null;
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
  answer_id: string;
  query_id: string; // the research request the answer belongs to
  retrieval_id: string; // the search results the answer was written from
  status: "answered" | "insufficient_support";
  sentences: Sentence[];
  word_count: number; // counted by the server after the checks; the limit is 200
  message: string | null; // only with insufficient_support
  case_treatment_notice: string; // a fixed sentence about cited cases, shown under the sources
  // How the answer was checked (contract, section 16): "two_check_v1" with the report of what
  // the checks removed, or "legacy", stored before the second check, with no report.
  validation_version?: ValidationVersion;
  validation_report?: ValidationReport | null;
};

// The advice-language check (02_backend/app/middleware) holds a flagged answer back with a 502
// and error.code "advice_language_detected"; rules are its rule names.
const ADVICE_FLAGGED_CODE = "advice_language_detected";

// The rule names the server sends, in words a reader can follow.
const RULE_LABELS: Record<string, string> = {
  second_person_directive: 'Tells the reader what they "should" or "must" do',
  recommendation: 'Gives a personal recommendation ("I recommend…")',
  best_course: 'Names a "best course of action"',
  legal_action_imperative: "Tells the reader to file a claim or sue",
  prohibition_imperative: 'Tells the reader what not to do ("do not sign…")',
};

type Flagged = { message: string; rules: string[] };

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
  return (
    <AnswerView key={`${userId}:${retrievalId}`} retrievalId={retrievalId} />
  );
}

// Whether the advice check passed or held the answer back.
function AdviceBadge({ status }: { status: "passed" | "held_back" }) {
  return status === "passed" ? (
    <p
      role="status"
      className="inline-block rounded-lg border border-green-700 px-3 py-1 text-sm text-green-800 dark:text-green-300"
    >
      ✓ Advice check: not flagged
    </p>
  ) : (
    <p
      role="status"
      className="inline-block rounded-lg border border-amber-600 px-3 py-1 text-sm text-amber-900 dark:text-amber-200"
    >
      ⚠ Advice check: flagged and held back
    </p>
  );
}

function AnswerView({ retrievalId }: { retrievalId: string | null }) {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [error, setError] = useState("");
  const [flagged, setFlagged] = useState<Flagged | null>(null);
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
        if (!active) return;
        if (e instanceof ApiError && e.code === ADVICE_FLAGGED_CODE) {
          setFlagged({ message: e.message, rules: e.rules });
        } else {
          setError(
            e instanceof Error ? e.message : "Unable to write an answer.",
          );
        }
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [attempt, getToken, isLoaded, isSignedIn, retrievalId]);

  // Clears the last result and writes the answer again.
  function retry() {
    setAnswer(null);
    setError("");
    setFlagged(null);
    setAttempt((n) => n + 1);
  }

  return (
    <main className="mx-auto w-full max-w-3xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold">What the law says</h1>
      <DisclaimerBanner />
      {isSignedIn && answer && (
        <SavedUrgencyBanner key={answer.query_id} queryId={answer.query_id} />
      )}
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
      {isSignedIn && flagged && (
        <section
          role="alert"
          aria-labelledby="flagged-title"
          className="space-y-3 rounded-lg border-2 border-amber-600 bg-amber-50 p-4 text-amber-950 dark:bg-amber-950 dark:text-amber-50"
        >
          <AdviceBadge status="held_back" />
          <h2 id="flagged-title" className="text-xl font-bold">
            Answer held back
          </h2>
          <p>
            The draft answer used advice-style wording, so it was not shown.
            This tool explains what the law says; it does not tell you what to
            do.
          </p>
          {flagged.rules.length > 0 && (
            <div>
              <p className="font-semibold">Why it was flagged:</p>
              <ul className="list-disc pl-5">
                {flagged.rules.map((rule) => (
                  <li key={rule}>{RULE_LABELS[rule] ?? rule}</li>
                ))}
              </ul>
            </div>
          )}
          <div className="flex gap-4">
            <button type="button" className="underline" onClick={retry}>
              Generate again
            </button>
            <Link className="underline" href="/research/results">
              Your confirmed searches
            </Link>
          </div>
        </section>
      )}
      {isSignedIn && error && (
        <>
          <p role="alert" className="text-red-700 dark:text-red-300">
            {error}
          </p>
          <div className="flex gap-4">
            <button type="button" className="underline" onClick={retry}>
              Try again
            </button>
            <Link className="underline" href="/research/results">
              Your confirmed searches
            </Link>
          </div>
        </>
      )}
      {isSignedIn && retrievalId && !answer && !error && !flagged && (
        <p role="status">Writing your answer…</p>
      )}
      {/* The server returns an answer only when its advice check passed. */}
      {isSignedIn && answer && answer.status === "answered" && (
        <AdviceBadge status="passed" />
      )}
      {isSignedIn && answer && <AnswerReport answer={answer} />}
    </main>
  );
}

// The contract's citation link; the source page reads retrieval_id for its "← Back to the answer" link.
function sourceHref(citation: Citation, retrievalId: string) {
  return `/sources/${citation.source_id}?retrieval_id=${encodeURIComponent(retrievalId)}`;
}

// A source in the list under the answer, with twoChecks beside validated.
type ListedSource = Citation & { twoChecks: boolean };

// Each cited source once, for the list under the answer. The numbers are given in order of
// first appearance and a Map keeps insertion order, so the list below is already 1, 2, 3, …
// and matches the markers. A source cited by several sentences has a citation in each; its
// entry here counts as validated only when every one of them passed the server's checks,
// and as checked twice only when every one of them passed both checks.
function sources(answer: Answer): ListedSource[] {
  const byNumber = new Map<number, ListedSource>();
  for (const sentence of answer.sentences) {
    for (const citation of sentence.citations) {
      const listed = byNumber.get(citation.citation_number);
      byNumber.set(citation.citation_number, {
        ...citation,
        validated: (listed?.validated ?? true) && citation.validated,
        twoChecks:
          (listed?.twoChecks ?? true) &&
          citation.support_check === "passed" &&
          citation.independent_check === "passed",
      });
    }
  }
  return [...byNumber.values()];
}

// The answer: one paragraph with each sentence's numbered markers, its word count, the
// "Checked" line with what the checks removed, then the sources by number and the
// case-treatment notice. An answer without support shows its message, the line and the list:
// a two-check answer without support carries a report too, and there the removed sentences
// are all the reader learns of the draft.
function AnswerReport({ answer }: { answer: Answer }) {
  // The "Checked" line and the list of what was removed, shown under either kind of answer.
  const checks = (
    <>
      <CheckedLine
        report={answer.validation_report}
        version={answer.validation_version}
      />
      <RemovedList report={answer.validation_report} />
    </>
  );
  if (answer.status === "insufficient_support") {
    return (
      <>
        <p>{answer.message}</p>
        {checks}
      </>
    );
  }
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
            ))}{" "}
          </span>
        ))}
      </p>
      <p className="text-sm text-right">{answer.word_count} words</p>
      {checks}
      <div className="flex flex-wrap items-start gap-3">
        <SaveAsMatterButton queryId={answer.query_id} />
        <AddToMatterButton
          itemType="answer"
          itemId={answer.answer_id}
          label="this answer"
        />
      </div>
      <section aria-labelledby="sources" className="space-y-2">
        <h2 id="sources" className="text-xl font-bold">
          Sources
        </h2>
        <ol className="list-decimal pl-6">
          {sources(answer).map((citation) => (
            <li key={citation.citation_number}>
              <Link
                href={sourceHref(citation, answer.retrieval_id)}
                className="underline"
              >
                {citation.citation}
              </Link>{" "}
              · {citation.title}
              {(citation.twoChecks || citation.validated) && (
                <>
                  {" "}
                  <span className="text-sm text-green-700 dark:text-green-300">
                    {/* A legacy answer had one check: its label must not claim two. */}
                    {citation.twoChecks
                      ? "Checked by two independent checks: supports the cited sentence"
                      : "Checked: supports the cited sentence"}
                  </span>
                </>
              )}
              <div className="mt-1">
                <AddToMatterButton
                  itemId={citation.source_id}
                  label={citation.citation}
                />
              </div>
            </li>
          ))}
        </ol>
        <p className="text-sm">{answer.case_treatment_notice}</p>
      </section>
    </>
  );
}
