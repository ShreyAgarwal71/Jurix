"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { ApiError } from "@/lib/api";
import {
  historyHref,
  historyTime,
  loadHistory,
  OUTCOMES,
  rerunHistory,
  scopeLabel,
  type HistoryEntry,
  type HistoryRerun,
} from "@/lib/research-history";

import { DisclaimerBanner } from "../../components/disclaimer-banner";
import { HistoryComparison } from "./comparison";

function Failure({ error, retry }: { error: Error; retry?: () => void }) {
  const terms =
    error instanceof ApiError && error.code === "terms_acceptance_required";

  return (
    <div className="space-y-2">
      <p role="alert">{error.message}</p>

      {terms ? (
        <Link href="/terms" className="underline">
          Open the research terms
        </Link>
      ) : (
        retry && (
          <button
            type="button"
            className="rounded border px-4 py-2"
            onClick={retry}
          >
            Try again
          </button>
        )
      )}
    </div>
  );
}

function failure(value: unknown) {
  return value instanceof Error
    ? value
    : new Error("Unable to load your past searches. Try again.");
}

export default function HistoryPage() {
  const { isLoaded, isSignedIn, userId } = useAuth();

  return (
    <main className="mx-auto w-full max-w-5xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold">Past searches</h1>

      <DisclaimerBanner />

      {!isLoaded ? (
        <p role="status">Loading…</p>
      ) : !isSignedIn ? (
        <Link href="/authentication/sign-in" className="underline">
          Sign in to see your past searches
        </Link>
      ) : (
        <History key={userId ?? "signed-in"} />
      )}
    </main>
  );
}

function History() {
  const { getToken } = useAuth();

  const [entries, setEntries] = useState<HistoryEntry[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [moreError, setMoreError] = useState<Error | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [busyId, setBusyId] = useState<string | null>(null);

  const [rerunError, setRerunError] = useState<{
    row: HistoryEntry;
    error: Error;
  } | null>(null);

  const [comparison, setComparison] = useState<{
    result: HistoryRerun;
    description: string;
  } | null>(null);

  const mounted = useRef(false);
  const fetchingMore = useRef(false);
  const running = useRef(false);

  useEffect(() => {
    mounted.current = true;

    return () => {
      mounted.current = false;
    };
  }, []);

  useEffect(() => {
    let active = true;

    async function load() {
      try {
        const page = await loadHistory(await getToken());

        if (!active) return;

        setEntries(page.queries);
        setCursor(page.next_cursor);
        setError(null);
      } catch (value) {
        if (active) setError(failure(value));
      } finally {
        if (active) setLoading(false);
      }
    }

    void load();

    return () => {
      active = false;
    };
  }, [getToken, attempt]);

  function retry() {
    setLoading(true);
    setError(null);
    setAttempt((value) => value + 1);
  }

  async function more() {
    if (!cursor || fetchingMore.current) return;

    fetchingMore.current = true;
    setLoadingMore(true);
    setMoreError(null);

    try {
      const page = await loadHistory(await getToken(), cursor);

      if (!mounted.current) return;

      setEntries((previous) => [
        ...new Map(
          [...previous, ...page.queries].map((row) => [row.query_id, row]),
        ).values(),
      ]);

      setCursor(page.next_cursor);
    } catch (value) {
      if (mounted.current) {
        setMoreError(failure(value));
      }
    } finally {
      fetchingMore.current = false;

      if (mounted.current) {
        setLoadingMore(false);
      }
    }
  }

  async function rerun(row: HistoryEntry) {
    if (running.current || row.facts_status !== "confirmed") {
      return;
    }

    running.current = true;
    setBusyId(row.query_id);
    setRerunError(null);

    try {
      const result = await rerunHistory(row.query_id, await getToken());

      if (mounted.current) {
        setComparison({
          result,
          description: row.description_first_line,
        });
      }
    } catch (value) {
      if (mounted.current) {
        setRerunError({
          row,
          error: failure(value),
        });
      }
    } finally {
      running.current = false;

      if (mounted.current) {
        setBusyId(null);
      }
    }
  }

  if (loading) {
    return <p role="status">Loading your past searches…</p>;
  }

  if (error) {
    return <Failure error={error} retry={retry} />;
  }

  return (
    <>
      {entries.length === 0 ? (
        <div className="space-y-3">
          <p>You have no past searches yet.</p>

          <Link
            href="/research"
            className="inline-block rounded bg-blue-700 px-5 py-3 text-white"
          >
            Start a new research request
          </Link>
        </div>
      ) : (
        <>
          <ol className="space-y-4" aria-label="Past research requests">
            {entries.map((row) => (
              <li
                key={row.query_id}
                className="space-y-3 rounded-lg border p-4"
              >
                <h2 className="break-words whitespace-pre-wrap text-lg font-semibold">
                  {row.description_first_line}
                </h2>

                <p>{scopeLabel(row.jurisdiction, row.issue_category)}</p>

                <p>
                  {row.created_at ? (
                    <time dateTime={row.created_at}>
                      {historyTime(row.created_at)}
                    </time>
                  ) : (
                    "Date unavailable"
                  )}
                </p>

                <p className="font-semibold">{OUTCOMES[row.outcome]}</p>

                {row.saved_in_matters.map((matter) => (
                  <p key={matter.matter_id}>
                    Saved in{" "}
                    <Link
                      className="underline"
                      href={`/matters/${encodeURIComponent(matter.matter_id)}`}
                    >
                      {matter.name}
                    </Link>
                  </p>
                ))}

                <div className="flex flex-wrap gap-3">
                  <Link
                    href={historyHref(row)}
                    className="rounded border px-4 py-2"
                    aria-label={`Open: ${row.description_first_line}`}
                  >
                    Open
                  </Link>

                  <button
                    type="button"
                    onClick={() => rerun(row)}
                    aria-label={`Run again: ${row.description_first_line}`}
                    disabled={
                      busyId !== null || row.facts_status !== "confirmed"
                    }
                    className="rounded border px-4 py-2 disabled:opacity-50"
                  >
                    {busyId === row.query_id ? "Running again…" : "Run again"}
                  </button>
                </div>

                {row.facts_status !== "confirmed" && (
                  <p className="text-sm">
                    Open this request and confirm its facts before running
                    again.
                  </p>
                )}
              </li>
            ))}
          </ol>

          {cursor && (
            <button
              type="button"
              disabled={loadingMore}
              onClick={more}
              className="rounded border px-4 py-2 disabled:opacity-50"
            >
              {loadingMore ? "Loading more…" : "Load more searches"}
            </button>
          )}

          {moreError && <Failure error={moreError} retry={more} />}
        </>
      )}

      {busyId && <p role="status">Running your search again…</p>}

      {rerunError && (
        <Failure error={rerunError.error} retry={() => rerun(rerunError.row)} />
      )}

      {comparison && (
        <HistoryComparison
          result={comparison.result}
          description={comparison.description}
        />
      )}
    </>
  );
}
