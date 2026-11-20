"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import {
  noSupport,
  type CannotAnswer,
  type AvailableSource,
} from "@/lib/cannot-answer";
import { apiRequest, ApiError } from "@/lib/api";
import { CannotAnswerPanel } from "../../components/cannot-answer-panel";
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
import { ErrorNotice } from "../../components/error-notice";

type Citation = {
  citation_number: number;
  source_id: string;
  validated: boolean;
  support_check?: "passed" | null;
  independent_check?: "passed" | null;
  citation: string;
  title: string;
};

type Sentence = {
  sentence_id: string;
  text: string;
  citations: Citation[];
};

type Answer = {
  answer_id: string;
  query_id: string;
  retrieval_id: string;
  status: "answered" | "insufficient_support";
  sentences: Sentence[];
  word_count: number;
  message: string | null;
  cannot_answer?: CannotAnswer | null;
  available_sources?: AvailableSource[];
  case_treatment_notice: string;
  validation_version?: ValidationVersion;
  validation_report?: ValidationReport | null;
};

const ADVICE_FLAGGED_CODE = "advice_language_detected";

const RULE_LABELS: Record<string, string> = {
  second_person_directive: 'Tells the reader what they "should" or "must" do',
  recommendation: 'Gives a personal recommendation ("I recommend…")',
  best_course: 'Names a "best course of action"',
  legal_action_imperative: "Tells the reader to file a claim or sue",
  prohibition_imperative: 'Tells the reader what not to do ("do not sign…")',
};

type Flagged = {
  error: ApiError;
  message: string;
  rules: string[];
};

export default function AnswerPage() {
  return (
    <Suspense fallback={<AnswerLoading />}>
      <AnswerForRetrieval />
    </Suspense>
  );
}

function AnswerLoading() {
  return (
    <main className="mx-auto w-full max-w-3xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold">What the law says</h1>
      <DisclaimerBanner />
      <p role="status">Loading…</p>
    </main>
  );
}

function AnswerForRetrieval() {
  const retrievalId = useSearchParams().get("retrieval_id");
  const { userId } = useAuth();

  return (
    <AnswerView key={`${userId}:${retrievalId}`} retrievalId={retrievalId} />
  );
}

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
  const [error, setError] = useState<Error | null>(null);
  const [flagged, setFlagged] = useState<Flagged | null>(null);
  const [attempt, setAttempt] = useState(0);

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
      } catch (error) {
        if (!active) return;

        if (error instanceof ApiError && error.code === ADVICE_FLAGGED_CODE) {
          setFlagged({
            error,
            message: error.message,
            rules: error.rules,
          });
        } else {
          setError(
            error instanceof Error
              ? error
              : new Error(
                  "An answer could not be generated. Return to your search results.",
                ),
          );
        }
      }
    }

    load();

    return () => {
      active = false;
    };
  }, [attempt, getToken, isLoaded, isSignedIn, retrievalId]);

  function retry() {
    setAnswer(null);
    setError(null);
    setFlagged(null);
    setAttempt((value) => value + 1);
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
          aria-labelledby="flagged-title"
          className="space-y-3 rounded-lg border-2 border-amber-600 bg-amber-50 p-4 text-amber-950 dark:bg-amber-950 dark:text-amber-50"
        >
          <AdviceBadge status="held_back" />
          <ErrorNotice error={flagged.error} />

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
        <div className="space-y-3">
          <ErrorNotice error={error} onRetry={retry} />

          {error instanceof ApiError &&
            error.code === "terms_acceptance_required" && (
              <Link className="underline" href="/terms">
                Open the research terms
              </Link>
            )}

          <Link className="underline" href="/research/results">
            Your confirmed searches
          </Link>
        </div>
      )}

      {isSignedIn && retrievalId && !answer && !error && !flagged && (
        <p role="status">Writing your answer…</p>
      )}

      {isSignedIn && answer && answer.status === "answered" && (
        <AdviceBadge status="passed" />
      )}

      {isSignedIn && answer && <AnswerReport answer={answer} />}
    </main>
  );
}

function sourceHref(citation: Citation, retrievalId: string) {
  return `/sources/${citation.source_id}?retrieval_id=${encodeURIComponent(retrievalId)}`;
}

type ListedSource = Citation & {
  twoChecks: boolean;
};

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

function AnswerReport({ answer }: { answer: Answer }) {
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
        <CannotAnswerPanel
          key={answer.answer_id}
          outcome={answer.cannot_answer ?? noSupport()}
          queryId={answer.query_id}
          retrievalId={answer.retrieval_id}
          availableSources={answer.available_sources ?? []}
        />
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
