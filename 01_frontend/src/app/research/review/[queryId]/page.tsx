"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { BackToHistory } from "../../../components/back-to-history";
import { DisclaimerBanner } from "../../../components/disclaimer-banner";
import { Card, EmptyState, Loading, PageHead, ResearchSteps } from "@/app/components/ui";

type Fact = {
  fact_id: string;
  text: string;
};

type Intake = {
  query_id: string;
  description: string;
  jurisdiction: string;
  facts_status?: string;
  facts: Fact[];
  clarifying_questions: string[];
};

type Extraction = {
  facts: Fact[];
  clarifying_questions: string[];
};

export default function ReviewPage() {
  const { queryId } = useParams<{ queryId: string }>();
  const { userId, isSignedIn, isLoaded } = useAuth();

  return (
    <div className="jx-read mx-auto">
      <BackToHistory />
      {isSignedIn && <ResearchSteps current={1} />}
      <PageHead
        title="Review your research details"
        description="Correct anything that's wrong in the facts Jurix pulled from your description; the search uses only what you confirm."
      />
      <div className="jx-stack">
        <DisclaimerBanner />

        {!isLoaded ? (
          <Loading label="Loading…" />
        ) : !isSignedIn ? (
          <EmptyState sentence="Sign in to review this request." action="Sign in" href="/authentication/sign-in" />
        ) : (
          <Review key={`${userId}:${queryId}`} queryId={queryId} />
        )}
      </div>
    </div>
  );
}

function Review({ queryId }: { queryId: string }) {
  const { getToken } = useAuth();

  const [intake, setIntake] = useState<Intake | null>(null);
  const [facts, setFacts] = useState<Fact[]>([]);
  const [error, setError] = useState<Error | string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [extracting, setExtracting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    let active = true;

    void (async () => {
      try {
        let result: Intake = await apiRequest(
          `/intake/${encodeURIComponent(queryId)}`,
          await getToken(),
        );

        if (result.facts_status === "not_extracted") {
          if (!active) return;
          setExtracting(true);
          const extraction: Extraction = await apiRequest(
            `/intake/${encodeURIComponent(queryId)}/extract`,
            await getToken(),
            { method: "POST" },
          );
          result = {
            ...result,
            facts: extraction.facts,
            clarifying_questions: extraction.clarifying_questions,
          };
        }

        if (active) {
          setIntake(result);
          setFacts(result.facts);
        }
      } catch (error) {
        if (active) {
          setError(
            error instanceof Error
              ? error
              : "Unable to load this request. Reload the page or check your input.",
          );
        }
      } finally {
        if (active) setExtracting(false);
      }
    })();

    return () => {
      active = false;
    };
  }, [getToken, queryId, attempt]);

  async function confirm() {
    if (saving || !facts.length || facts.some((fact) => !fact.text.trim())) {
      return;
    }

    setSaving(true);
    setError("");

    try {
      const result = await apiRequest(
        `/intake/${encodeURIComponent(queryId)}/facts`,
        await getToken(),
        {
          method: "PUT",
          body: JSON.stringify({ facts }),
        },
      );

      setFacts(result.facts);
      setSaved(true);
    } catch (error) {
      setError(
        error instanceof Error ? error : "Unable to save your facts. Reload the page or check your input.",
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      {error && <ErrorNotice error={error} retrying={saving} onRetry={() => {
        if (intake) void confirm();
        else { setError(null); setAttempt(value => value + 1); }
      }} />}

      {!intake && !error && (
        <Loading label={extracting ? "Finding the facts in your description…" : "Loading your saved request…"} />
      )}

      {intake && (
        <>
          <Card className="jx-stack-sm">
            <span className="jx-xs jx-muted">
              {intake.jurisdiction === "US-FED"
                ? "Federal law only"
                : "Indiana + federal law"}
            </span>
            <p className="jx-small whitespace-pre-wrap wrap-break-word">{intake.description}</p>
          </Card>

          <h2>Review extracted facts</h2>

          {facts.map((fact, index) => (
            <div key={fact.fact_id} className="jx-field">
              <div className="jx-spread">
                <label htmlFor={`review-${fact.fact_id}`} className="jx-label">
                  Fact {index + 1}
                </label>
                <button
                  type="button"
                  className="jx-btn jx-btn-sm jx-btn-ghost"
                  disabled={saving || saved}
                  aria-label={`Delete fact ${index + 1}`}
                  onClick={() => {
                    setFacts((current) =>
                      current.filter((row) => row.fact_id !== fact.fact_id),
                    );
                  }}
                >
                  Delete
                </button>
              </div>

              <textarea
                id={`review-${fact.fact_id}`}
                value={fact.text}
                maxLength={500}
                rows={2}
                disabled={saving || saved}
                className="jx-textarea min-h-0"
                onChange={(event) => {
                  setFacts((current) =>
                    current.map((row) =>
                      row.fact_id === fact.fact_id
                        ? { ...row, text: event.target.value }
                        : row,
                    ),
                  );
                }}
              />
            </div>
          ))}

          {intake.clarifying_questions.length > 0 && (
            <div className="jx-callout">
              <div className="jx-stack-sm">
                {intake.clarifying_questions.map((question, index) => (
                  <p key={index}>{question}</p>
                ))}
              </div>
            </div>
          )}

          {!facts.length && (
            <EmptyState sentence="No facts are available to confirm. Start a new request with more detail." />
          )}

          {saved && (
            <p role="status" className="jx-callout jx-callout-success">
              Reviewed facts saved.
            </p>
          )}
        </>
      )}

      <div className="jx-form-actions">
        <Link className="jx-btn jx-btn-ghost" href="/research">
          Start a new request
        </Link>
        {intake && !saved && (
          <button
            type="button"
            className="jx-btn jx-btn-primary"
            disabled={
              saving ||
              !facts.length ||
              facts.some((fact) => !fact.text.trim())
            }
            onClick={confirm}
          >
            {saving ? "Saving…" : "Confirm reviewed facts"}
          </button>
        )}
        {intake && saved && (
          <Link
            className="jx-btn jx-btn-primary"
            href={`/research/results?query_id=${encodeURIComponent(queryId)}`}
          >
            Search for relevant law →
          </Link>
        )}
      </div>
    </>
  );
}
