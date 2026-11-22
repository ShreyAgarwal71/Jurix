"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { DisclaimerBanner } from "../../../components/disclaimer-banner";

type Fact = {
  fact_id: string;
  text: string;
};

type Intake = {
  query_id: string;
  description: string;
  jurisdiction: string;
  facts: Fact[];
  clarifying_questions: string[];
};

export default function ReviewPage() {
  const { queryId } = useParams<{ queryId: string }>();
  const { userId, isSignedIn, isLoaded } = useAuth();

  return (
    <main className="mx-auto max-w-2xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold">Review your research details</h1>
      <DisclaimerBanner />

      {!isLoaded ? (
        <p role="status">Loading…</p>
      ) : !isSignedIn ? (
        <Link href="/authentication/sign-in">Sign in</Link>
      ) : (
        <Review key={`${userId}:${queryId}`} queryId={queryId} />
      )}
    </main>
  );
}

function Review({ queryId }: { queryId: string }) {
  const { getToken } = useAuth();

  const [intake, setIntake] = useState<Intake | null>(null);
  const [facts, setFacts] = useState<Fact[]>([]);
  const [error, setError] = useState<Error | string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    let active = true;

    void (async () => {
      try {
        const result: Intake = await apiRequest(
          `/intake/${encodeURIComponent(queryId)}`,
          await getToken(),
        );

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

      {!intake && !error && <p role="status">Loading your saved request…</p>}

      {intake && (
        <>
          <p>
            {intake.jurisdiction === "US-FED"
              ? "Federal law only"
              : "Indiana + federal law"}
          </p>

          <p>{intake.description}</p>
          <h2 className="text-xl font-semibold">Review extracted facts</h2>

          {facts.map((fact, index) => (
            <div key={fact.fact_id} className="space-y-2">
              <label htmlFor={`review-${fact.fact_id}`}>Fact {index + 1}</label>

              <textarea
                id={`review-${fact.fact_id}`}
                value={fact.text}
                maxLength={500}
                disabled={saving || saved}
                className="w-full rounded border p-3"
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

              <button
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
          ))}

          {intake.clarifying_questions.map((question, index) => (
            <p key={index}>{question}</p>
          ))}

          {!facts.length && (
            <p>
              No facts are available to confirm. Start a new request with more
              detail.
            </p>
          )}

          {!saved && (
            <button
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

          {saved && (
            <>
              <p role="status">Reviewed facts saved.</p>
              <Link
                className="underline"
                href={`/research/results?query_id=${encodeURIComponent(queryId)}`}
              >
                Search for relevant law →
              </Link>
            </>
          )}
        </>
      )}

      <div>
        <Link className="underline" href="/research">
          Start a new request
        </Link>
      </div>
    </>
  );
}
