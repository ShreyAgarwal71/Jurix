"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import {
  freshnessSentence,
  READABILITY,
  RUN_STATUS,
  shortCommit,
  type AnswerScores,
  type RunDetail,
  type RunList,
  type RunSummary,
} from "@/lib/evaluation";
import { DisclaimerBanner } from "../../components/disclaimer-banner";
import { RunDetailView } from "./run-detail";
import { Loading, PageHead } from "../../components/ui";

// The stored evaluation runs (US-07-H, T-90, acceptance criteria 59 to 64): every run of the
// command `python -m app.eval`, newest first, with its scores, and under the list the run that
// "Open" loads (run-detail.tsx). The command makes the runs; this page only reads them.
// Same admin check as admin/retrieval-benchmark/page.tsx. The endpoints are in
// 03_documents/05 API Contract.md, section 18.

// What GET /auth/me says about the signed-in user; only the role matters here.
type Account = { role: string };

// The list's address: 100 runs a page, starting after the run named by cursor when there is
// one. lib/documents.ts builds the documents list's address the same way.
function runsPath(cursor?: string) {
  const query = new URLSearchParams({ limit: "100" });
  if (cursor !== undefined) query.set("cursor", cursor);
  return `/admin/evaluation?${query.toString()}`;
}

export default function EvaluationPage() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [role, setRole] = useState<string | null>(null);
  const [list, setList] = useState<RunList | null>(null);
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [failedRunId, setFailedRunId] = useState<string | null>(null);
  const [loadRetry, setLoadRetry] = useState(0);
  const [error, setError] = useState<Error | string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [moreError, setMoreError] = useState<Error | string | null>(null);

  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;
    let active = true;
    async function load() {
      try {
        const token = await getToken();
        if (!active) return;
        setRole(null);
        setList(null);
        setDetail(null);
        setError("");
        setMoreError("");
        const account: Account = await apiRequest("/auth/me", token);
        if (!active) return;
        setRole(account.role);
        if (account.role !== "admin") return;
        const loaded: RunList = await apiRequest(runsPath(), token);
        if (active) setList(loaded);
      } catch (e) {
        if (active) {
          setError(e instanceof Error ? e : "Unable to load the evaluation runs. Reload the page or check your input.");
        }
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken, isLoaded, isSignedIn, loadRetry]);

  // "Show older runs": the next page, added under the runs listed, as the documents page loads
  // more. A second click while one is loading does nothing, a run already listed is not added
  // twice, and a failure gets its own line so the list stays usable.
  async function loadMore() {
    const cursor = list?.next_cursor;
    if (!cursor || loadingMore) return;
    setLoadingMore(true);
    setMoreError("");
    try {
      const token = await getToken();
      if (!token) {
        throw new Error("Sign in again to see older runs.");
      }
      const older: RunList = await apiRequest(runsPath(cursor), token);
      setList((current) => {
        if (!current || current.next_cursor !== cursor) {
          return current;
        }
        const listed = new Set(current.runs.map((run) => run.run_id));
        // current_commit stays the first page's: the newest run's freshness was worked out
        // against it.
        return {
          ...current,
          next_cursor: older.next_cursor,
          runs: [...current.runs, ...older.runs.filter((run) => !listed.has(run.run_id))],
        };
      });
    } catch (e) {
      setMoreError(e instanceof Error ? e : "Unable to load older runs. Reload the page or check your input.");
    } finally {
      setLoadingMore(false);
    }
  }

  // "Open": one run's detail, shown under the list. A failure shows in the alert, as a failed
  // run does on the benchmark page.
  async function openRun(runId: string) {
    setFailedRunId(runId);
    setError("");
    try {
      setDetail(
        await apiRequest(`/admin/evaluation/${encodeURIComponent(runId)}`, await getToken()),
      );
    } catch (e) {
      setError(e instanceof Error ? e : "Unable to open the evaluation run. Reload the page or check your input.");
    }
  }

  return (
    <>
      <PageHead
        title="Evaluation runs"
        description="Each run of the answer evaluation suite and how its answers scored. Open a run to see every question."
      />
      <div className="jx-stack">
        <DisclaimerBanner />
        {!isLoaded && <Loading label="Loading…" />}
        {isLoaded && !isSignedIn && (
          <p>
            <Link className="jx-link" href="/authentication/sign-in">Sign in</Link> as an
            administrator to see this page.
          </p>
        )}
        {isSignedIn && (
          <>
            {error && <ErrorNotice error={error} onRetry={() => { if (failedRunId) void openRun(failedRunId); else { setError(null); setLoadRetry(n => n + 1); } }} />}
            {role === null && !error && <Loading label="Checking your account…" />}
            {role !== null && role !== "admin" && <p>This page is for Jurix administrators.</p>}
            {role === "admin" && !list && !error && (
              <Loading label="Loading the evaluation runs…" />
            )}
            {role === "admin" && list && (
              <>
                {/* Acceptance criterion 63: how the newest run's commit relates to the app's. */}
                <div className={list.runs.length > 0 ? "jx-callout" : "jx-empty"}>
                  <div className="jx-stack-sm">
                    <p className="jx-label">
                      {list.runs.length > 0
                        ? freshnessSentence(list.runs[0], list.current_commit)
                        : "No evaluation run stored yet"}
                    </p>
                    <p className="jx-small">
                      A run is made by the command <code>python -m app.eval</code> in 02_backend: the
                      10 benchmark questions, the 8 answer cases and the 2 sample contracts through
                      the whole pipeline. Open a run to see each question and case.
                    </p>
                  </div>
                </div>
                {list.runs.length > 0 && <RunsTable runs={list.runs} onOpen={openRun} />}
                {moreError && (
                  <ErrorNotice error={moreError} onRetry={loadMore} retrying={loadingMore} />
                )}
                {list.next_cursor && !moreError && (
                  <button
                    type="button"
                    className="jx-btn"
                    onClick={loadMore}
                    disabled={loadingMore}
                  >
                    {loadingMore ? "Loading older runs…" : "Show older runs"}
                  </button>
                )}
                {detail && <RunDetailView detail={detail} />}
              </>
            )}
          </>
        )}
      </div>
    </>
  );
}

// "9 of 10", or a dash while a run has no score to show.
function outOf(count: number | undefined, total: number | undefined) {
  return count === undefined || total === undefined ? "—" : `${count} of ${total}`;
}

// "15.5 (above target)", or "not measured" when no case had sentences to grade.
function averageGrade(answers: AnswerScores) {
  if (answers.average_grade === null) return "not measured";
  return `${answers.average_grade} (${READABILITY[answers.readability_status]})`;
}

// Acceptance criterion 59: the runs, newest first, in the order the API sends them. Only a
// completed run has scores, so a running or failed one shows a dash in each score cell.
function RunsTable({ runs, onOpen }: { runs: RunSummary[]; onOpen: (runId: string) => void }) {
  return (
    <div className="overflow-x-auto">
      <div className="jx-table-wrap" role="region" tabIndex={0} aria-label="Evaluation runs">
        <table className="jx-table">
        <thead>
          <tr>
            <th>Date</th>
            <th>Commit</th>
            <th>Status</th>
            <th>Found in the top 5</th>
            <th>Every sentence cited</th>
            <th>Within 200 words</th>
            <th>Not flagged by the advice check</th>
            <th>Average readability grade</th>
            <th>Contracts passed</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => {
            const completed = run.status === "completed";
            const retrieval = completed ? run.retrieval : null;
            const answers = completed ? run.answers : null;
            const contracts = completed ? run.contracts : null;
            return (
              <tr key={run.run_id} className="align-top">
                <td>
                  {new Date(run.created_at).toLocaleString(undefined, { timeZoneName: "short" })}
                </td>
                <td>
                  {shortCommit(run.git_commit) +
                    (run.working_tree_dirty ? " (uncommitted changes)" : "")}
                </td>
                <td>{RUN_STATUS[run.status]}</td>
                <td>{outOf(retrieval?.passed, retrieval?.total)}</td>
                <td>{outOf(answers?.all_sentences_cited, answers?.total)}</td>
                <td>{outOf(answers?.within_200_words, answers?.total)}</td>
                <td>{outOf(answers?.advice_not_flagged, answers?.total)}</td>
                <td>{answers ? averageGrade(answers) : "—"}</td>
                <td>{outOf(contracts?.passed, contracts?.total)}</td>
                <td>
                  <button
                    type="button"
                    className="jx-btn jx-btn-sm"
                    onClick={() => onOpen(run.run_id)}
                  >
                    Open
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
          </div>
    </div>
  );
}
