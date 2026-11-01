"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useState } from "react";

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

// A stand-in clause list until Shrey's clause view (T-69) replaces it; that view keeps
// ExplainClauses under its heading and ClauseExplanation under each clause.
export function ClauseList({ document, progress, onChanged }: Props) {
  return (
    <section aria-labelledby="clauses" className="space-y-3">
      <h2 id="clauses" className="text-xl font-semibold">
        Clauses ({document.clause_count})
      </h2>
      <ExplainClauses
        document={document}
        progress={progress}
        onChanged={onChanged}
      />
      {document.clauses.map((clause) => (
        <article
          key={clause.clause_id}
          className="space-y-3 rounded-lg border p-4"
        >
          {/* A clause's heading is its own first line and already part of its text, so only
              its number is shown here. */}
          <h3 className="font-semibold">Clause {clause.position}</h3>
          <div className="whitespace-pre-wrap break-words">{clause.text}</div>
          <ClauseExplanation clause={clause} progress={progress} />
        </article>
      ))}
    </section>
  );
}

// A job is still going while it is queued or running; completed and failed are final.
function active(status: string) {
  return status === "queued" || status === "running";
}

// The "Explain clauses" button and the lines that follow a job until it ends.
export function ExplainClauses({ document, progress, onChanged }: Props) {
  const { getToken } = useAuth();
  const [job, setJob] = useState<JobEnvelope | null>(null); // the envelope being followed
  const [message, setMessage] = useState(""); // the error of a failed start or poll
  const [stopped, setStopped] = useState(false); // a poll failed: no following until a click

  // The id of the job to poll, or null when no job is going or a poll failed. Before this
  // page starts a job, it follows the document's own queued or running one, so a page opened
  // while a job runs keeps up without a click.
  const followed = job ?? progress;
  const followedJobId =
    !stopped && active(followed.status) ? followed.job_id : null;

  // One poll, POLL_MS after each new envelope: setJob stores the reply, which runs this effect
  // again for the next poll, until the job ends and followedJobId becomes null. job is a
  // dependency only for that. A job that ends re-fetches the document, which brings the
  // stored explanations and the final status; a failed envelope stays in job, so its message
  // shows below. A failed poll shows its error and stops the following, which enables the
  // button again.
  useEffect(() => {
    if (followedJobId === null) return;

    let live = true;

    const timer = setTimeout(async () => {
      try {
        const next = await getJob(await getToken(), followedJobId);

        if (!live) return;

        setJob(next);

        if (!active(next.status)) {
          onChanged();
        }
      } catch (e) {
        if (live) {
          setMessage(
            e instanceof Error ? e.message : "Unable to check the explanations.",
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
  async function start() {
    setStopped(false);
    setMessage("");

    try {
      const body = await startExplanations(
        await getToken(),
        document.document_id,
      );

      if (isJobEnvelope(body)) {
        setJob(body);
      } else {
        onChanged();
      }
    } catch (e) {
      setMessage(
        e instanceof Error ? e.message : "Unable to start the explanations.",
      );
    }
  }

  // The envelope's count once there is one; the document's own until the first poll.
  const completed = job?.progress?.completed ?? progress.explained;
  const total = job?.progress?.total ?? progress.total;
  const waitSeconds = job?.wait_seconds ?? 0;

  // The newest error first: a failed start or poll, else the failed job's own message (only
  // a failed job has one).
  const error = message || job?.error?.message;

  const allExplained = progress.explained === progress.total;

  return (
    <div className="space-y-2">
      {!(allExplained && followedJobId === null) && (
        <button
          type="button"
          onClick={start}
          disabled={followedJobId !== null}
          className="rounded-lg border px-4 py-2 font-semibold disabled:opacity-50"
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

      {error && (
        <p role="alert" className="text-red-700 dark:text-red-300">
          {error}
        </p>
      )}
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
      <div className="space-y-1 border-l-4 pl-4">
        <p className="font-semibold">Plain-language explanation (AI-written)</p>
        <p>{clause.explanation.text}</p>
        <p className="text-sm">{clause.explanation.word_count} words</p>
        <p className="text-sm">✓ Advice check: not flagged</p>
      </div>
    );
  }

  if (progress.status !== "not_started") {
    return <p className="text-sm">Not explained yet</p>;
  }

  return null;
}
