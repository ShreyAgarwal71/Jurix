"use client";

import { ApiError } from "@/lib/api";
import { ErrorNotice } from "@/app/components/error-notice";
import { GlossaryText } from "@/app/components/glossary";
import { FeedbackRating } from "@/app/components/feedback-rating";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useRef, useState } from "react";
import { ClassificationControls } from "./classification-controls";
import { ClauseQuestions, useClauseQuestions } from "./clause-questions";
import { RiskLabel, RiskLegend } from "./risk-labels";
import { ClauseLaw } from "./clause-law";
import { currentJob } from "./current-job";

import {
  getJob,
  isJobEnvelope,
  startExplanations,
  type Clause,
  type DocumentDetail,
  type ExplanationProgress,
  type JobEnvelope,
} from "@/lib/documents";

// The plain-language explanations of a document's clauses (US-03-E, T-73): the button that
// starts them, the progress line while a job runs, and each explanation under its clause.
// The endpoints are in 03_documents/05 API Contract.md, sections 11 and 17.

// The progress of a document that was never explained; the page also uses it for a document
// that arrives without explanation_progress.
export const NOT_STARTED: ExplanationProgress = {
  status: "not_started",
  explained: 0,
  total: 0,
  job_id: null,
};

// How long to wait before reading a running job again: the contract's Retry-After: 2.
export const POLL_MS = 2000;

type Props = {
  document: DocumentDetail;
  progress: ExplanationProgress;
  // Re-fetches the document, which brings its stored explanations and its newest progress.
  onChanged: () => void;
};

// The document's clause view, with explanation controls and an optional full-text view.
export function ClauseList({ document, progress, onChanged }: Props) {
  const [showFullText, setShowFullText] = useState(false);
  const [selectedClause, setSelectedClause] = useState<Clause | null>(null);

  const [flaggedOnly, setFlaggedOnly] = useState(false);
  // Held here, not in a card, so that a question under way survives the cards leaving.
  const clauseQuestions = useClauseQuestions(document.document_id);

  const visibleClauses = flaggedOnly
    ? document.clauses.filter((clause) => Boolean(clause.risk))
    : document.clauses;

  const flaggedCount = document.clauses.filter((clause) =>
    Boolean(clause.risk),
  ).length;

  const hasClassification =
    document.classification_progress !== undefined &&
    document.classification_progress.status !== "not_started";

  function openClause(clause: Clause) {
    setSelectedClause(clause);
    setShowFullText(true);
  }

  return (
    <section aria-labelledby="clauses" className="jx-stack">
      <div className="jx-section-head">
        <h2 id="clauses" className="jx-section-title">
          Clauses ({document.clause_count})
        </h2>

        <button
          type="button"
          aria-pressed={showFullText}
          aria-controls="document-content"
          onClick={() => setShowFullText((previous) => !previous)}
          className="jx-btn"
        >
          {showFullText ? "Show clauses" : "Full text"}
        </button>
      </div>

      <ExplainClauses
        document={document}
        progress={progress}
        onChanged={onChanged}
      />

      <ClassificationControls
        key={document.document_id}
        document={document}
        onChanged={onChanged}
      />

      {hasClassification && (
        <p className="jx-label">
          {flaggedCount} of {document.clause_count} clauses flagged
        </p>
      )}

      <RiskLegend />

      {!showFullText && (
        <label className="jx-check">
          <input
            type="checkbox"
            checked={flaggedOnly}
            onChange={(event) => setFlaggedOnly(event.target.checked)}
          />
          Flagged clauses only
        </label>
      )}

      <div id="document-content">
        {showFullText ? (
          <FullDocumentText
            text={document.text}
            selectedClause={selectedClause}
          />
        ) : (
          <div className="jx-clause-list">
            {document.clauses.length === 0 && (
              <p>No saved clauses are available for this document.</p>
            )}

            {flaggedOnly &&
              visibleClauses.length === 0 &&
              document.clauses.length > 0 && (
                <p>
                  {document.classification_progress?.status === "completed"
                    ? "No clauses were flagged."
                    : "No flagged clauses are available yet."}
                </p>
              )}

            {visibleClauses.map((clause) => (
              <article
                id={`clause-${clause.clause_id}`}
                key={clause.clause_id}
                className="jx-clause-card"
              >
                <div className="jx-clause-top">
                  <h3 className="jx-clause-title">
                    <button
                      type="button"
                      onClick={() => openClause(clause)}
                      title="Show this clause in full text"
                    >
                      Clause {clause.position}
                    </button>
                  </h3>
                  <span className="jx-clause-num">
                    § {clause.position}
                  </span>
                </div>

                <div className="jx-clause-columns">
                  <div className="jx-clause-col">
                    <p className="jx-clause-col-label">Original clause</p>
                    <ClauseText clause={clause} />
                  </div>

                  <div className="jx-clause-col jx-clause-col-plain">
                    <ClauseExplanation clause={clause} progress={progress} />
                    <RiskLabel risk={clause.risk} />
                    {clause.risk && (
                      <ClauseLaw
                        lookup={clause.law_lookup}
                        documentId={document.document_id}
                      />
                    )}
                    <div className="jx-clause-ask">
                      <ClauseQuestions clause={clause} state={clauseQuestions} />
                    </div>
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}

function FullDocumentText({
  text,
  selectedClause,
}: {
  text: string;
  selectedClause: Clause | null;
}) {
  const highlightedText = useRef<HTMLElement>(null);
  const characters = Array.from(text);

  const validSelection =
    selectedClause !== null &&
    selectedClause.start_char >= 0 &&
    selectedClause.end_char > selectedClause.start_char &&
    selectedClause.end_char <= characters.length;

  useEffect(() => {
    if (!validSelection) return;

    highlightedText.current?.scrollIntoView({
      block: "center",
    });
    highlightedText.current?.focus({ preventScroll: true });
  }, [selectedClause, validSelection]);

  return (
    <div className="jx-card jx-full-document">
      {validSelection && selectedClause ? (
        <>
          {characters.slice(0, selectedClause.start_char).join("")}
          <mark
            ref={highlightedText}
            tabIndex={-1}
            aria-label={`Clause ${selectedClause.position}`}
            className="scroll-mt-24 outline-offset-4"
          >
            {characters
              .slice(selectedClause.start_char, selectedClause.end_char)
              .join("")}
          </mark>
          {characters.slice(selectedClause.end_char).join("")}
        </>
      ) : (
        text
      )}
    </div>
  );
}

function ClauseText({ clause }: { clause: Clause }) {
  const [expanded, setExpanded] = useState(false);

  const characters = Array.from(clause.text);
  const isLong = characters.length > 1500;
  const visibleText =
    isLong && !expanded ? characters.slice(0, 1500).join("") : clause.text;

  const textId = `clause-text-${clause.clause_id}`;

  return (
    <div className="jx-stack-sm">
      <div id={textId} className="whitespace-pre-wrap break-words">
        {visibleText}
        {isLong && !expanded && "…"}
      </div>

      {isLong && (
        <button
          type="button"
          className="jx-btn jx-btn-sm jx-btn-ghost self-start"
          aria-expanded={expanded}
          aria-controls={textId}
          onClick={() => setExpanded((previous) => !previous)}
        >
          {expanded ? "Show less" : "Show more"}
        </button>
      )}
    </div>
  );
}

// A job is still going while it is queued or running; completed and failed are final.
function active(status: string) {
  return status === "queued" || status === "running";
}

// The "Explain clauses" button and the lines that follow a job until it ends.
export function ExplainClauses({ document, progress, onChanged }: Props) {
  const { getToken } = useAuth();
  const [keptJob, setKeptJob] = useState<JobEnvelope | null>(null); // the envelope being followed
  const [message, setMessage] = useState<Error | string | null>(null); // the error of a failed start or poll
  const [stopped, setStopped] = useState(false); // a poll failed: no following until a click
  // The kept envelope while it is still the document's current job.
  const job = currentJob(keptJob, progress.job_id);

  // The id of the job to poll, or null when no job is going or a poll failed. Before this
  // page starts a job, it follows the document's own queued or running one, so a page opened
  // while a job runs keeps up without a click.
  const followed = job ?? progress;
  const followedJobId =
    !stopped && active(followed.status) ? followed.job_id : null;

  // One poll, POLL_MS after each new envelope: setKeptJob stores the reply, which runs this
  // effect again for the next poll, until the job ends and followedJobId becomes null. job is a
  // dependency only for that. A job that ends re-fetches the document, which brings the
  // stored explanations and the final status; a failed envelope stays kept, so its message
  // shows below while it is still the document's current job. A failed poll shows its error
  // and stops the following, which enables the button again.
  useEffect(() => {
    if (followedJobId === null) return;

    let live = true;

    const timer = setTimeout(async () => {
      try {
        const next = await getJob(await getToken(), followedJobId);

        if (!live) return;

        setKeptJob(next);

        if (!active(next.status)) {
          onChanged();
        }
      } catch (e) {
        if (live) {
          setMessage(
            e instanceof Error
              ? e
              : "Unable to check the explanations. Reload the page or check your input.",
          );
          setStopped(true);
        }
      }
    }, POLL_MS);

    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [job, followedJobId, getToken, onChanged]);

  // The server answers with a job to follow, or with the document itself when every clause
  // already has an explanation; then the page only re-fetches the document. A start while a
  // job is going answers with that same job, so a click after a failed poll follows it again.
  // After a started job the page also re-fetches the document, so its stage line turns to
  // "Explaining clauses" and follows the job without a reload.
  async function start() {
    setStopped(false);
    setMessage("");

    try {
      const body = await startExplanations(
        await getToken(),
        document.document_id,
      );

      if (isJobEnvelope(body)) {
        setKeptJob(body);
      }
      onChanged();
    } catch (e) {
      setMessage(
        e instanceof Error
          ? e
          : "Unable to start the explanations. Reload the page or check your input.",
      );
    }
  }

  // The envelope's count once there is one; the document's own until the first poll.
  const completed = job?.progress?.completed ?? progress.explained;
  const total = job?.progress?.total ?? progress.total;
  const waitSeconds = job?.wait_seconds ?? 0;

  // The newest error first: a failed start or poll, else the failed job's own message (only
  // a failed job has one).
  const error =
    message ||
    (job?.error
      ? new ApiError(job.error.message, 0, job.error.code, [], {
          retryable: job.error.retryable,
        })
      : null);

  const allExplained = progress.explained === progress.total;

  return (
    <div className="jx-stack-sm">
      {!(allExplained && followedJobId === null) && (
        <button
          type="button"
          onClick={start}
          disabled={followedJobId !== null}
          className="jx-btn jx-btn-primary self-start"
        >
          {progress.status === "failed"
            ? "Continue explaining"
            : "Explain clauses"}
        </button>
      )}

      {followedJobId !== null && (
        <p role="status">
          Explained {completed} of {total} clauses
        </p>
      )}

      {waitSeconds > 0 && (
        <p>
          Waiting for the shared AI service — about {waitSeconds}{" "}
          {waitSeconds === 1 ? "second" : "seconds"}
        </p>
      )}

      {error && <ErrorNotice error={error} onRetry={start} />}
    </div>
  );
}

// A clause's explanation, set apart from the clause's text by a left border. The server
// stores an explanation only after its advice check passed, so each one shown carries the
// check's line. Once explaining has started, a clause without one says so.
export function ClauseExplanation({
  clause,
  progress,
}: {
  clause: Clause;
  progress: ExplanationProgress;
}) {
  if (clause.explanation) {
    return (
      <div className="jx-stack-sm">
        <p className="jx-clause-col-label">Plain-language explanation (AI-written)</p>
        <p className="relative">
          <GlossaryText text={clause.explanation.text} />
        </p>
        <p className="jx-clause-col-meta">{clause.explanation.word_count} words</p>
        <p className="jx-clause-col-meta">✓ Advice check: not flagged</p>
        {clause.explanation.explanation_id && (
          <FeedbackRating
            targetType="explanation"
            targetId={clause.explanation.explanation_id}
            initial={clause.explanation.my_feedback}
          />
        )}
      </div>
    );
  }

  if (progress.status !== "not_started") {
    return (
      <>
        <p className="jx-clause-col-label">Plain language</p>
        <p className="jx-small">Not explained yet</p>
      </>
    );
  }

  return <p className="jx-clause-col-label">Plain language</p>;
}
