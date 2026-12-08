"use client";

import { ApiError } from "@/lib/api";
import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useRef, useState } from "react";

import {
  getJob,
  isJobEnvelope,
  startClassification,
  type DocumentDetail,
  type JobEnvelope,
} from "@/lib/documents";
import { getSettings, type Jurisdiction } from "@/lib/settings";
import { currentJob } from "./current-job";

function active(status: string) {
  return status === "queued" || status === "running";
}

type Props = {
  document: DocumentDetail;
  onChanged: () => void;
};

export function ClassificationControls({ document, onChanged }: Props) {
  const { getToken } = useAuth();
  const progress = document.classification_progress;
  const [jurisdiction, setJurisdiction] = useState<Jurisdiction | "">(
    progress?.jurisdiction ?? "",
  );
  const [keptJob, setKeptJob] = useState<JobEnvelope | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [pollPaused, setPollPaused] = useState(false);
  const [message, setMessage] = useState<Error | string | null>(null);
  const [settingsError, setSettingsError] = useState("");
  const touched = useRef(false);
  const starting = useRef(false);
  // The kept envelope while it is still the document's current job.
  const job = currentJob(keptJob, progress?.job_id);

  const status = job?.status ?? progress?.status ?? "not_started";
  const processing = active(status);
  const jobId = job?.job_id ?? progress?.job_id ?? null;
  const followedJobId = processing && !pollPaused ? jobId : null;
  const labelled = job?.progress?.completed ?? progress?.labelled ?? 0;
  const total = progress?.total ?? document.clause_count;
  const lawCompleted = progress?.law_completed ?? 0;
  const lawTotal = progress?.law_total ?? 0;
  const scopeChanged = Boolean(
    progress?.jurisdiction && jurisdiction !== progress.jurisdiction,
  );
  const complete =
    total > 0 &&
    labelled === total &&
    lawCompleted === lawTotal &&
    status === "completed" &&
    !scopeChanged;
  const explaining =
    document.explanation_progress?.status === "queued" ||
    document.explanation_progress?.status === "running";

  useEffect(() => {
    if (progress?.jurisdiction) return;

    let live = true;

    async function loadDefault() {
      try {
        const settings = await getSettings(await getToken());
        if (live && !touched.current) {
          setJurisdiction(settings.default_jurisdiction ?? "");
        }
      } catch {
        if (live) {
          setSettingsError(
            "Your saved jurisdiction could not be loaded. Choose one below.",
          );
        }
      }
    }

    void loadDefault();

    return () => {
      live = false;
    };
  }, [getToken, progress?.jurisdiction]);

  useEffect(() => {
    if (!followedJobId) return;

    let live = true;

    const timer = setTimeout(async () => {
      try {
        const next = await getJob(await getToken(), followedJobId);
        if (!live) return;

        setKeptJob(next);
        onChanged();
      } catch (error) {
        if (!live) return;

        setMessage(
          error instanceof Error
            ? error
            : "Labelling progress could not be checked. Try again.",
        );
        setPollPaused(true);
      }
    }, 2000);

    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [followedJobId, job, getToken, onChanged]);

  async function start() {
    if (!jurisdiction || starting.current) return;

    starting.current = true;
    setSubmitting(true);
    setMessage("");

    try {
      const result = await startClassification(
        await getToken(),
        document.document_id,
        jurisdiction,
      );

      setPollPaused(false);

      if (isJobEnvelope(result)) {
        setKeptJob(result);
      } else {
        setKeptJob(null);
      }

      onChanged();
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error
          : "Clause labelling could not start. Try again.",
      );
    } finally {
      starting.current = false;
      setSubmitting(false);
    }
  }

  const error =
    message ||
    (job?.error
      ? new ApiError(job.error.message, 0, job.error.code, [], {
          retryable: job.error.retryable,
        })
      : null) ||
    (status === "failed"
      ? "Clause labelling did not finish. Label the rest to continue."
      : "");

  return (
    <section aria-labelledby="risk-controls-heading" className="jx-stack">
      <h3 id="risk-controls-heading">
        Risk labels
      </h3>

      <p className="jx-small">
        Labels identify clause types, not whether they are enforceable.
      </p>

      {settingsError && <p role="status">{settingsError}</p>}

      <div className="jx-actions items-end">
        <label className="flex flex-col gap-1" htmlFor="risk-jurisdiction">
          Jurisdiction
          <select
            id="risk-jurisdiction"
            value={jurisdiction}
            disabled={processing || submitting}
            onChange={(event) => {
              touched.current = true;
              setJurisdiction(event.target.value as Jurisdiction | "");
            }}
            className="jx-select"
          >
            <option value="">Choose a jurisdiction</option>
            <option value="US-IN">Indiana + federal law</option>
            <option value="US-FED">Federal law only</option>
          </select>
        </label>

        {!complete && (
          <button
            type="button"
            onClick={start}
            disabled={
              !jurisdiction ||
              submitting ||
              explaining ||
              (processing && !pollPaused)
            }
            className="jx-btn jx-btn-danger jx-btn-solid"
          >
            {submitting
              ? "Starting…"
              : scopeChanged
                ? "Find law in selected jurisdiction"
                : pollPaused
                  ? "Resume checking progress"
                  : status === "failed"
                    ? "Label the rest"
                    : "Label risky clauses"}
          </button>
        )}
      </div>

      {explaining && (
        <p>Wait for clause explanations to finish before starting labelling.</p>
      )}

      {processing && (
        <p role="status">
          Labelled {labelled} of {total} clauses
        </p>
      )}

      {lawTotal > 0 && (
        <p role="status">
          Law lookups completed: {lawCompleted} of {lawTotal} flagged clauses
          {progress?.jurisdiction === "US-IN"
            ? " — Indiana + federal law"
            : " — Federal law only"}
        </p>
      )}

      {(job?.wait_seconds ?? 0) > 0 && (
        <p>
          Waiting for the shared AI service — about {job?.wait_seconds} seconds.
        </p>
      )}

      {complete && <p role="status">All {total} clauses checked.</p>}

      {error && <ErrorNotice error={error} onRetry={start} />}
    </section>
  );
}
