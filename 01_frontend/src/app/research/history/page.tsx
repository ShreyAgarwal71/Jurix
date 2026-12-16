"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { ApiError } from "@/lib/api";
import {
  HISTORY_DELETED,
  historyHref,
  historyTime,
  loadHistory,
  OUTCOMES,
  rerunHistory,
  scopeLabel,
  type HistoryEntry,
  type HistoryRerun,
} from "@/lib/research-history";

import { rememberHistoryOpen } from "../../components/back-to-history";
import { ErrorNotice } from "../../components/error-notice";
import { HistoryComparison } from "./comparison";
import { HistoryControls } from "./history-controls";
import { HistoryFilter } from "./history-filter";
import { Badge, EmptyState, Loading, PageHead } from "@/app/components/ui";

function Failure({ error, retry }: { error: Error; retry?: () => void }) {
  const terms =
    error instanceof ApiError && error.code === "terms_acceptance_required";

  return (
    <div className="jx-stack-sm">
      <ErrorNotice error={error} onRetry={retry} />

      {terms && (
        <Link href="/terms" className="jx-btn jx-btn-sm self-start">
          Open the research terms
        </Link>
      )}
    </div>
  );
}

function failure(value: unknown) {
  return value instanceof Error
    ? value
    : new Error("Unable to load your past searches. Try again.");
}

const STEPS = ["Step 2: Review facts", "Step 3: Results"];

const FILTERS = [
  { label: "Outcome", options: Object.values(OUTCOMES) },
  { label: "Step", options: STEPS },
];

function matches(row: HistoryEntry, filters: string[]) {
  const outcomes = filters.filter((item) => !STEPS.includes(item));
  const steps = filters.filter((item) => STEPS.includes(item));

  return (
    (outcomes.length === 0 || outcomes.includes(OUTCOMES[row.outcome])) &&
    (steps.length === 0 ||
      (row.outcome === "not_finished" && steps.includes(stoppedAt(row)[0])))
  );
}

function stoppedAt(row: HistoryEntry): [string, string] {
  if (row.facts_status === "not_extracted") {
    return [
      "Step 2: Review facts",
      "The facts were never pulled from your description, so there are none to confirm yet.",
    ];
  }

  if (row.facts_status === "needs_detail") {
    return [
      "Step 2: Review facts",
      "Your description needs more detail before its facts can be confirmed.",
    ];
  }

  if (row.facts_status !== "confirmed") {
    return [
      "Step 2: Review facts",
      "The facts are waiting for you to confirm them.",
    ];
  }

  if (!row.latest_retrieval_id) {
    return ["Step 3: Results", "The search for sources didn't finish."];
  }

  return [
    "Step 3: Results",
    "No answer has been written from the results yet.",
  ];
}

export default function HistoryPage() {
  const { isLoaded, isSignedIn, userId } = useAuth();
  const [refresh, setRefresh] = useState(0);
  const [rerunning, setRerunning] = useState(false);
  const [notice, setNotice] = useState<{
    userId: string | null | undefined;
    text: string;
  } | null>(null);

  return (
    <>
      {!rerunning && (
        <PageHead
          title="Past searches"
          description="Every research request you've made, newest first. Open one to pick up where you left off, or run it again to see whether the law Jurix finds has changed."
          actions={
            <Link href="/research" className="jx-btn jx-btn-primary">
              New research
            </Link>
          }
        />
      )}

      <div className="jx-stack">
        {!isLoaded ? (
          <Loading label="Loading…" />
        ) : !isSignedIn ? (
          <Link
            href="/authentication/sign-in"
            className="jx-btn jx-btn-primary self-start"
          >
            Sign in to see your past searches
          </Link>
        ) : (
          <>
            {notice?.userId === userId && notice && (
              <p role="status">{notice.text}</p>
            )}

            <History
              key={`${userId ?? "signed-in"}:${refresh}`}
              onRerunView={setRerunning}
              onDeleted={(text) => {
                setNotice({ userId, text });
                setRerunning(false);
                setRefresh((value) => value + 1);
              }}
            />
          </>
        )}
      </div>
    </>
  );
}

function History({
  onDeleted,
  onRerunView,
}: {
  onDeleted: (message: string) => void;
  onRerunView: (shown: boolean) => void;
}) {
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

  const [focus, setFocus] = useState<HistoryEntry | null>(null);
  const [filters, setFilters] = useState<string[]>([]);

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

  useEffect(() => {
    function removed(event: Event) {
      const queryId = (event as CustomEvent<string>).detail;
      setEntries((previous) => previous.filter((row) => row.query_id !== queryId));
    }

    window.addEventListener(HISTORY_DELETED, removed);

    return () => {
      window.removeEventListener(HISTORY_DELETED, removed);
    };
  }, []);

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
      if (mounted.current) setMoreError(failure(value));
    } finally {
      fetchingMore.current = false;

      if (mounted.current) setLoadingMore(false);
    }
  }

  async function rerun(row: HistoryEntry) {
    if (running.current || row.facts_status !== "confirmed") return;

    running.current = true;
    setBusyId(row.query_id);
    setRerunError(null);
    setComparison(null);
    setFocus(row);
    onRerunView(true);
    window.scrollTo?.({ top: 0 });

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

      if (mounted.current) setBusyId(null);
    }
  }

  function card(row: HistoryEntry) {
    return (
      <li key={row.query_id} className="jx-card jx-card-click jx-stack-sm">
        <div className="jx-spread flex-nowrap items-start">
          <div className="jx-stack-sm min-w-0">
            <h2 className="wrap-break-word whitespace-pre-wrap jx-card-title">
              <Link
                href={historyHref(row)}
                className="jx-card-open"
                onClick={() => rememberHistoryOpen(historyHref(row))}
                aria-label={`Open: ${row.description_first_line}`}
              >
                {row.description_first_line}
              </Link>
            </h2>

            <p className="jx-xs jx-muted">
              <span>{scopeLabel(row.jurisdiction, row.issue_category)}</span> ·{" "}
              {row.created_at ? (
                <time dateTime={row.created_at}>
                  {historyTime(row.created_at)}
                </time>
              ) : (
                "Date unavailable"
              )}
            </p>
          </div>

          <div className="jx-history-tags">
            <Badge
              tone={
                row.outcome === "answered"
                  ? "success"
                  : row.outcome === "no_answer"
                    ? "warning"
                    : "neutral"
              }
            >
              {OUTCOMES[row.outcome]}
            </Badge>
            {row.outcome === "not_finished" && (
              <Badge tone="info">{stoppedAt(row)[0]}</Badge>
            )}
          </div>
        </div>

        {row.saved_in_matters.map((matter) => (
          <p key={matter.matter_id} className="jx-small">
            Saved in{" "}
            <Link
              className="jx-link"
              href={`/matters/${encodeURIComponent(matter.matter_id)}`}
            >
              {matter.name}
            </Link>
          </p>
        ))}

        <div className="jx-actions">
          <button
            type="button"
            onClick={() => rerun(row)}
            aria-label={`Run again: ${row.description_first_line}`}
            disabled={busyId !== null || row.facts_status !== "confirmed"}
            className="jx-btn jx-btn-sm"
          >
            {busyId === row.query_id ? "Running again…" : "Run again"}
          </button>

          <HistoryControls
            query={row}
            disabled={busyId !== null || loadingMore}
            onDeleted={onDeleted}
          />
        </div>

        {row.outcome === "not_finished" && (
          <p className="jx-small">{stoppedAt(row)[1]}</p>
        )}

        {row.facts_status !== "confirmed" &&
          row.facts_status !== "not_extracted" && (
            <p className="jx-hint">
              Open this request and confirm its facts before running again.
            </p>
          )}
      </li>
    );
  }

  function leave() {
    setFocus(null);
    onRerunView(false);
    setComparison(null);
    setRerunError(null);
  }

  if (loading) {
    return <Loading label="Loading your past searches…" />;
  }

  if (error) {
    return <Failure error={error} retry={retry} />;
  }

  if (focus) {
    return (
      <section aria-label="Run again">
        <button
          type="button"
          className="jx-link jx-back-link"
          disabled={busyId !== null}
          onClick={leave}
        >
          ← Back to past searches
        </button>

        <PageHead
          title="Run again"
          description="The same request searched again, compared with the results it found before."
        />

        <div className="jx-stack">
          <ol className="jx-stack" aria-label="Past research requests">
            {card(
              entries.find((row) => row.query_id === focus.query_id) ?? focus,
            )}
          </ol>

          {busyId && <Loading label="Running your search again…" />}

          {rerunError && (
            <Failure
              error={rerunError.error}
              retry={() => rerun(rerunError.row)}
            />
          )}

          {comparison && (
            <HistoryComparison
              result={comparison.result}
              description={comparison.description}
              action={
                comparison.result.new_retrieval.status === "results_found" && (
                  <Link
                    className="jx-btn jx-btn-primary"
                    href={`/research/answer?retrieval_id=${encodeURIComponent(comparison.result.new_retrieval.retrieval_id)}`}
                  >
                    Get an answer →
                  </Link>
                )
              }
            />
          )}

          {comparison?.result.new_retrieval.status === "results_found" && (
            <div className="jx-form-actions">
              <Link
                className="jx-btn jx-btn-primary"
                href={`/research/answer?retrieval_id=${encodeURIComponent(comparison.result.new_retrieval.retrieval_id)}`}
              >
                Get an answer →
              </Link>
            </div>
          )}
        </div>
      </section>
    );
  }

  const shown = entries.filter((row) => matches(row, filters));

  return (
    <>
      <div className="jx-spread">
        <HistoryControls
          disabled={busyId !== null || loadingMore}
          onDeleted={onDeleted}
        />

        {entries.length > 0 && (
          <HistoryFilter
            groups={FILTERS}
            value={filters}
            onChange={setFilters}
          />
        )}
      </div>

      {entries.length === 0 ? (
        <EmptyState
          sentence="You have no past searches yet."
          action="Start a new research request"
          href="/research"
        />
      ) : (
        <>
          {shown.length === 0 ? (
            <p className="jx-small">
              No past searches match these filters.{" "}
              <button
                type="button"
                className="jx-link"
                onClick={() => setFilters([])}
              >
                Clear filters
              </button>
            </p>
          ) : (
            <ol className="jx-stack" aria-label="Past research requests">
              {shown.map(card)}
            </ol>
          )}

          {cursor && (
            <button
              type="button"
              disabled={loadingMore}
              onClick={more}
              className="jx-btn self-start"
            >
              {loadingMore ? "Loading more…" : "Load more searches"}
            </button>
          )}

          {moreError && <Failure error={moreError} retry={more} />}
        </>
      )}
    </>
  );
}
