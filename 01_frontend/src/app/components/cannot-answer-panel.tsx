"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { apiRequest } from "@/lib/api";
import type { AvailableSource, CannotAnswer } from "@/lib/cannot-answer";

type Props = {
  outcome: CannotAnswer;
  queryId: string;
  retrievalId: string;
  availableSources?: AvailableSource[];
};

export function CannotAnswerPanel({
  outcome,
  queryId,
  retrievalId,
  availableSources = [],
}: Props) {
  const { getToken } = useAuth();
  const router = useRouter();
  const titleId = useId();

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | string | null>(null);

  const inFlight = useRef(false);
  const widenedQuery = useRef<string | null>(null);
  const active = useRef(true);

  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
    };
  }, []);

  async function broaden() {
    if (inFlight.current) return;

    inFlight.current = true;
    setBusy(true);
    setError("");

    try {
      const token = await getToken();
      if (!active.current) return;

      if (!widenedQuery.current) {
        const result = await apiRequest(
          `/intake/${encodeURIComponent(queryId)}/broaden`,
          token,
          { method: "POST" },
        );

        if (typeof result.query_id !== "string" || !result.query_id) {
          throw new Error("Unable to create the wider request.");
        }

        widenedQuery.current = result.query_id;
      }

      if (!active.current) return;

      const result = await apiRequest("/research/retrieve", token, {
        method: "POST",
        body: JSON.stringify({ query_id: widenedQuery.current }),
      });

      if (
        result.query_id !== widenedQuery.current ||
        typeof result.retrieval_id !== "string" ||
        !result.retrieval_id
      ) {
        throw new Error("Unable to read the wider search results.");
      }

      if (active.current) {
        router.push(
          `/research/results?query_id=${encodeURIComponent(widenedQuery.current!)}&retrieval_id=${encodeURIComponent(result.retrieval_id)}`,
        );
      }
    } catch (error) {
      if (active.current) {
        setError(
          error instanceof Error
            ? error
            : "Unable to run the wider search. Please try again. Reload the page or check your input.",
        );
      }
    } finally {
      inFlight.current = false;
      if (active.current) setBusy(false);
    }
  }

  return (
    <section
      role="status"
      aria-labelledby={titleId}
      className="jx-stack"
    >
      <h2 id={titleId}>Jurix cannot answer this yet</h2>

      <div className="jx-callout jx-callout-warning">
        <div>
          <strong>{outcome.message}</strong>
          <p>{outcome.reason}</p>
        </div>
      </div>

      {error && <ErrorNotice error={error} onRetry={broaden} retrying={busy} />}

      <div className="jx-form-actions">
        {outcome.actions.includes("broaden_scope") &&
          outcome.suggested_jurisdiction === "US-IN" && (
            <button
              type="button"
              disabled={busy}
              onClick={broaden}
              className="jx-btn jx-btn-primary"
            >
              {busy
                ? "Searching Indiana and federal law…"
                : "Search Indiana and federal law"}
            </button>
          )}

        {outcome.actions.includes("edit_details") && (
          <Link
            className="jx-btn"
            href={`/research/review/${encodeURIComponent(queryId)}`}
          >
            Edit the details
          </Link>
        )}
      </div>

      {availableSources.length > 0 && (
        <div className="jx-stack-sm">
          <h3>Available sources</h3>
          <p className="jx-small jx-muted">These sources did not support a validated answer.</p>
          <ul className="jx-list">
            {availableSources.map((source) => (
              <li key={source.source_id}>
                <Link
                  className="jx-link wrap-break-word"
                  href={`/sources/${encodeURIComponent(source.source_id)}?retrieval_id=${encodeURIComponent(retrievalId)}`}
                >
                  {source.citation} · {source.title}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
