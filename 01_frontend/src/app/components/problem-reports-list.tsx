"use client";

import { useAuth } from "@clerk/nextjs";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  loadReports,
  REPORTS_CHANGED,
  resolveReport,
  type ProblemReport,
  type ReportFilter,
  type ReportPage,
} from "@/lib/problem-reports";
import { historyTime } from "@/lib/research-history";
import { ErrorNotice } from "./error-notice";
import { Badge, Loading } from "./ui";

export function ProblemReportsList({
  admin = false,
  status = "all",
}: {
  admin?: boolean;
  status?: ReportFilter;
}) {
  const { getToken } = useAuth();
  const [page, setPage] = useState<ReportPage | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [moreError, setMoreError] = useState<unknown>(null);
  const [actionError, setActionError] = useState<unknown>(null);
  const [attempt, setAttempt] = useState(0);
  const [loadingMore, setLoadingMore] = useState(false);
  const [resolving, setResolving] = useState<string | null>(null);
  const [notice, setNotice] = useState("");

  const mounted = useRef(false);
  const generation = useRef(0);
  const fetchingMore = useRef(false);
  const working = useRef(false);

  const reload = useCallback(() => {
    generation.current += 1;
    setPage(null);
    setError(null);
    setMoreError(null);
    setAttempt((value) => value + 1);
  }, []);

  // Read the first page again but keep the list on screen: a click that brings
  // the window to the front fires "focus" first and must still reach its button.
  const refresh = useCallback(() => {
    generation.current += 1;
    setAttempt((value) => value + 1);
  }, []);

  useEffect(() => {
    mounted.current = true;

    window.addEventListener(REPORTS_CHANGED, refresh);
    window.addEventListener("focus", refresh);

    return () => {
      mounted.current = false;
      window.removeEventListener(REPORTS_CHANGED, refresh);
      window.removeEventListener("focus", refresh);
    };
  }, [refresh]);

  useEffect(() => {
    let active = true;
    generation.current += 1;

    async function load() {
      try {
        const token = await getToken();

        if (!active) return;

        const result = await loadReports(token, admin, status);

        if (active) {
          setPage(result);
          setError(null);
        }
      } catch (value) {
        if (active) setError(value);
      }
    }

    void load();

    return () => {
      active = false;
    };
  }, [getToken, admin, status, attempt]);

  async function more() {
    if (!page?.next_cursor || fetchingMore.current || working.current) {
      return;
    }

    fetchingMore.current = true;
    setLoadingMore(true);
    setMoreError(null);

    const version = generation.current;

    try {
      const token = await getToken();

      if (!mounted.current || version !== generation.current) {
        return;
      }

      const result = await loadReports(token, admin, status, page.next_cursor);

      if (mounted.current && version === generation.current) {
        setPage((previous) =>
          previous
            ? {
                reports: [
                  ...new Map(
                    [...previous.reports, ...result.reports].map((row) => [
                      row.report_id,
                      row,
                    ]),
                  ).values(),
                ],
                next_cursor: result.next_cursor,
              }
            : previous,
        );
      }
    } catch (value) {
      if (mounted.current && version === generation.current) {
        setMoreError(value);
      }
    } finally {
      fetchingMore.current = false;

      if (mounted.current) setLoadingMore(false);
    }
  }

  async function resolve(row: ProblemReport) {
    if (!admin || working.current) return;

    working.current = true;
    setResolving(row.report_id);
    setActionError(null);

    try {
      const token = await getToken();

      if (!mounted.current) return;

      await resolveReport(token, row.report_id);

      if (!mounted.current) return;

      setNotice(`${row.reference} resolved.`);
      window.dispatchEvent(new Event(REPORTS_CHANGED));
    } catch (value) {
      if (mounted.current) setActionError(value);
    } finally {
      working.current = false;

      if (mounted.current) setResolving(null);
    }
  }

  return (
    <div className="jx-stack">
      {notice && <p role="status">{notice}</p>}

      <ErrorNotice error={error} onRetry={reload} />
      <ErrorNotice error={actionError} />

      {!page && !error && <Loading label="Loading problem reports…" />}

      {page && (
        <>
          {page.reports.length === 0 ? (
            <p>
              {admin
                ? "No reports match this status."
                : "You have not sent any problem reports yet."}
            </p>
          ) : (
            <ol className="jx-stack">
              {page.reports.map((row) => (
                <li key={row.report_id} className="jx-card jx-stack-sm">
                  <div className="jx-spread">
                    <h3>{row.reference}</h3>

                    <Badge tone={row.status === "open" ? "warning" : "success"}>
                      {row.status === "open" ? "Open" : "Resolved"}
                    </Badge>
                  </div>

                  <p className="jx-xs jx-muted">
                    Received{" "}
                    <time dateTime={row.received_at}>
                      {historyTime(row.received_at)}
                    </time>
                  </p>

                  <p className="whitespace-pre-wrap break-words">
                    {row.description}
                  </p>

                  {row.resolved_at && (
                    <p className="jx-small">
                      Resolved{" "}
                      <time dateTime={row.resolved_at}>
                        {historyTime(row.resolved_at)}
                      </time>
                    </p>
                  )}

                  {admin && (
                    <>
                      <dl className="jx-small jx-stack-sm">
                        <div>
                          <dt>Page address</dt>
                          <dd className="break-words">{row.page_address}</dd>
                        </div>

                        <div>
                          <dt>Client time</dt>
                          <dd>
                            <time dateTime={row.occurred_at}>
                              {historyTime(row.occurred_at ?? null)}
                            </time>
                          </dd>
                        </div>

                        <div>
                          <dt>Browser</dt>
                          <dd className="break-words">
                            {row.browser || "Unavailable"}
                          </dd>
                        </div>

                        <div>
                          <dt>Last failed request code</dt>
                          <dd>{row.last_failure?.code ?? "None recorded"}</dd>
                        </div>

                        <div>
                          <dt>Last failed request ID</dt>
                          <dd className="break-words">
                            {row.last_failure?.request_id ?? "None recorded"}
                          </dd>
                        </div>

                        <div>
                          <dt>Last failed request time</dt>
                          <dd>
                            {row.last_failure ? (
                              <time dateTime={row.last_failure.occurred_at}>
                                {historyTime(row.last_failure.occurred_at)}
                              </time>
                            ) : (
                              "None recorded"
                            )}
                          </dd>
                        </div>
                      </dl>

                      {row.status === "open" && (
                        <button
                          type="button"
                          className="jx-btn jx-btn-sm"
                          disabled={resolving !== null || loadingMore}
                          aria-label={`Mark ${row.reference} resolved`}
                          onClick={() => void resolve(row)}
                        >
                          {resolving === row.report_id
                            ? "Resolving…"
                            : "Resolved"}
                        </button>
                      )}
                    </>
                  )}
                </li>
              ))}
            </ol>
          )}

          {page.next_cursor && (
            <button
              type="button"
              className="jx-btn"
              disabled={loadingMore || resolving !== null}
              onClick={() => void more()}
            >
              {loadingMore ? "Loading more…" : "Load more reports"}
            </button>
          )}

          <ErrorNotice
            error={moreError}
            onRetry={() => void more()}
            retrying={loadingMore}
          />
        </>
      )}
    </div>
  );
}
