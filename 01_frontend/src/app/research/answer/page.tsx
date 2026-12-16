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
import type { Matter } from "@/lib/matters";
import { sourceHref } from "@/lib/sources";
import { AnswerSentences } from "../../components/answer-sentences";
import { AnswerStyleLine } from "../../components/answer-style-line";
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
import {
  CitationCopy,
  CopyAllSources,
} from "../../components/source-citations";
import { displayCitation, hitCitation, type CitableHit } from "@/lib/citations";
import {
  AiWritten,
  EmptyState,
  Loading,
  PageHead,
  ResearchSteps,
} from "@/app/components/ui";
import { FeedbackRating } from "@/app/components/feedback-rating";
import type { Feedback } from "@/lib/feedback";
import type { AnswerStyle } from "@/lib/settings";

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
  my_feedback?: Feedback | null;
  query_id: string;
  retrieval_id: string;
  status: "answered" | "insufficient_support";
  sentences: Sentence[];
  word_count: number;
  answer_style?: AnswerStyle | null;
  longest_sentence_words?: number | null;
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
    <div className="jx-read mx-auto">
      <PageHead title="What the law says" />
      <div className="jx-stack">
        <DisclaimerBanner />
        <Loading label="Loading…" />
      </div>
    </div>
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
    <p role="status" className="jx-badge jx-badge-success self-start">
      ✓ Advice check: not flagged
    </p>
  ) : (
    <p role="status" className="jx-badge jx-badge-warning self-start">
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
    <div className="jx-read mx-auto">
      {isSignedIn && retrievalId && <ResearchSteps current={3} />}
      <PageHead
        title="What the law says"
        description="A plain-language answer written only from your sources. Every sentence is cited: open a marker to read the passage it came from."
      />
      <div className="jx-stack">
        <DisclaimerBanner />

        {isSignedIn && answer && (
          <SavedUrgencyBanner key={answer.query_id} queryId={answer.query_id} />
        )}

        {!isLoaded && <Loading label="Loading…" />}

        {isLoaded && !isSignedIn && (
          <EmptyState
            sentence="Sign in to see your answer."
            action="Sign in"
            href="/authentication/sign-in"
          />
        )}

        {isSignedIn && !retrievalId && (
          <EmptyState
            sentence="This page shows the answer for one search. Open it from your results, with a retrieval_id in the address."
            action="Your confirmed searches"
            href="/research/results"
          />
        )}

        {isSignedIn && flagged && (
          <section
            aria-labelledby="flagged-title"
            className="jx-callout jx-callout-warning"
          >
            <div className="jx-stack-sm">
              <AdviceBadge status="held_back" />
              <ErrorNotice error={flagged.error} />

              <h2 id="flagged-title">Answer held back</h2>

              <p>
                The draft answer used advice-style wording, so it was not shown.
                This tool explains what the law says; it does not tell you what
                to do.
              </p>

              {flagged.rules.length > 0 && (
                <div>
                  <p className="jx-label">Why it was flagged:</p>
                  <ul className="jx-bullets">
                    {flagged.rules.map((rule) => (
                      <li key={rule}>{RULE_LABELS[rule] ?? rule}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="jx-actions">
                <Link className="jx-btn jx-btn-ghost" href="/research/results">
                  Your confirmed searches
                </Link>
                <button
                  type="button"
                  className="jx-btn jx-btn-primary"
                  onClick={retry}
                >
                  Generate again
                </button>
              </div>
            </div>
          </section>
        )}

        {isSignedIn && error && (
          <div className="jx-stack-sm">
            <ErrorNotice error={error} onRetry={retry} />

            <div className="jx-actions">
              <Link className="jx-btn jx-btn-ghost" href="/research/results">
                Your confirmed searches
              </Link>
              {error instanceof ApiError &&
                error.code === "terms_acceptance_required" && (
                  <Link className="jx-btn jx-btn-primary" href="/terms">
                    Open the research terms
                  </Link>
                )}
            </div>
          </div>
        )}

        {isSignedIn && retrievalId && !answer && !error && !flagged && (
          <Loading label="Writing your answer…" />
        )}

        {isSignedIn && answer && answer.status === "answered" && (
          <AdviceBadge status="passed" />
        )}

        {isSignedIn && answer && <AnswerReport answer={answer} />}
      </div>
    </div>
  );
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
  const [addedMatter, setAddedMatter] = useState<Matter | null>(null);
  // The "Checked" line, the style line under it (T-141) and what the checks removed. A result
  // without an answer has no words to count, so its line names the style alone.
  const checks = (
    <>
      <CheckedLine
        report={answer.validation_report}
        version={answer.validation_version}
      />
      <AnswerStyleLine
        style={answer.answer_style}
        wordCount={answer.status === "answered" ? answer.word_count : null}
        longestSentenceWords={answer.longest_sentence_words}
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

  // Every link to a source carries this answer's search and says that the answer cited it.
  const hrefFor = (sourceId: string) =>
    sourceHref(sourceId, { retrievalId: answer.retrieval_id, cited: true });

  return (
    <>
      <AiWritten label="Answer (AI-written, every sentence cited)">
        {/* An answered answer comes with the stored hits it cites; one whose search is not
            stored comes with none, and its markers stay plain links. */}
        <AnswerSentences
          sentences={answer.sentences}
          sources={answer.available_sources ?? []}
          hrefFor={hrefFor}
        />
      </AiWritten>

      <div className="jx-stack-sm">{checks}</div>

      <AnswerSources answer={answer} hrefFor={hrefFor} />
      <FeedbackRating
        targetType="answer"
        targetId={answer.answer_id}
        initial={answer.my_feedback}
      />

      <div className="jx-form-actions">
        {addedMatter && (
          <Link
            className="jx-btn jx-btn-ghost max-w-64"
            href={`/matters/${encodeURIComponent(addedMatter.id)}`}
            title={addedMatter.name}
          >
            <span className="truncate">Open {addedMatter.name}</span>
          </Link>
        )}
        <Link
          className="jx-btn jx-btn-ghost"
          href={`/research/results?query_id=${encodeURIComponent(answer.query_id)}&retrieval_id=${encodeURIComponent(answer.retrieval_id)}`}
        >
          Back to results
        </Link>
        <Link className="jx-btn" href="/research">
          New research
        </Link>
        <AddToMatterButton
          itemType="answer"
          itemId={answer.answer_id}
          label="this answer"
          small={false}
          onAdded={setAddedMatter}
        />
        <SaveAsMatterButton queryId={answer.query_id} answerId={answer.answer_id} primary />
      </div>
    </>
  );
}

function AnswerSources({
  answer,
  hrefFor,
}: {
  answer: Answer;
  hrefFor: (sourceId: string) => string;
}) {
  const listed = sources(answer);
  const hits = new Map(
    (answer.available_sources ?? []).map(
      (hit) => [hit.source_id, hit] as const,
    ),
  );
  const citationOf = (citation: ListedSource) => {
    const hit = hits.get(citation.source_id);
    return hit && "source_type" in hit
      ? hitCitation(hit as unknown as CitableHit)
      : displayCitation(citation.citation);
  };

  return (
    <section aria-labelledby="sources" className="jx-section jx-stack-sm">
      <div className="jx-spread">
        <h2 id="sources">Sources</h2>
        <CopyAllSources citations={listed.map(citationOf)} />
      </div>

      <ol className="jx-list jx-numbered">
        {listed.map((citation) => (
          <li
            key={citation.citation_number}
            data-n={citation.citation_number}
            className="jx-stack-sm"
          >
            <div>
              <Link
                href={hrefFor(citation.source_id)}
                className="jx-link font-semibold"
              >
                {citation.citation}
              </Link>{" "}
              · {citation.title}
              {(citation.twoChecks || citation.validated) && (
                <>
                  {" "}
                  <span
                    className="jx-xs"
                    style={{ color: "var(--jx-success)" }}
                  >
                    {citation.twoChecks
                      ? "Checked by two independent checks: supports the cited sentence"
                      : "Checked: supports the cited sentence"}
                  </span>
                </>
              )}
            </div>
            <div className="jx-row">
              <CitationCopy citation={citationOf(citation)} />
              <AddToMatterButton
                itemId={citation.source_id}
                label={citation.citation}
              />
            </div>
          </li>
        ))}
      </ol>

      <p className="jx-xs jx-muted">{answer.case_treatment_notice}</p>
    </section>
  );
}
