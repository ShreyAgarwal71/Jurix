"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { DisclaimerBanner } from "../../components/disclaimer-banner";
import { type RefreshDates, RefreshSchedule } from "../../components/refresh-schedule";
import { Loading, PageHead } from "../../components/ui";

// The types below mirror the response of GET /admin/statute-status, whose schema is
// 02_backend/app/schemas/statute_status.py. A time is a UTC string such as
// "2026-10-03T03:25:01Z", or null when no run has finished.

// One source of a jurisdiction's text, named after the site and the release it came from,
// as in "uscode.house.gov 119-102not101" or "iga.in.gov 2026".
type SourceStatus = {
  source_name: string;
  chunk_count: number;
  last_run_at: string | null; // the latest finish of the runs whose chunks are still stored
};

// What is stored for one jurisdiction, "US-FED" or "US-IN".
type JurisdictionStatus = {
  jurisdiction: string;
  section_count: number; // distinct sections; a section is stored as one or more chunks
  chunk_count: number;
  sources: SourceStatus[];
};

// A stored section, shown so the reader can see that real law is there.
type SampleSection = {
  source_id: string;
  jurisdiction: string;
  citation: string; // for example "50 U.S.C. § 4852"
  title: string; // the section's heading
};

// One statute run, from law.corpus_runs. A count is null when the run did not take it (runs
// made before the counts existed, or a run that failed first); the label is null when unknown.
type RefreshRun = {
  run_id: number;
  source_name: string;
  status: string; // "running", "succeeded" or "failed"
  started_at: string;
  finished_at: string | null; // null while running
  sections_added: number | null;
  sections_removed: number | null;
  current_through: string | null; // e.g. "release point 119-138 (November 3, 2026)"
  error: string | null; // why a failed run failed
};

// The whole response: the totals, one entry per jurisdiction, the sample sections, the runs and
// the refresh schedule.
type StatuteStatus = RefreshDates & {
  section_count: number;
  chunk_count: number;
  last_run_at: string | null; // the newest of the sources' last runs
  jurisdictions: JurisdictionStatus[];
  samples: SampleSection[];
  recent_runs?: RefreshRun[]; // the newest five, newest first; optional, as older APIs lack it
  disclaimer: string; // always "Research, not legal advice."
};

// What GET /auth/me says about the signed-in user; only the role matters here.
type Account = { role: string };

// Readable names for the jurisdiction codes. Partial, because a code missing from this list
// gives undefined, and the page then shows the code itself.
const JURISDICTION_NAMES: Partial<Record<string, string>> = {
  "US-FED": "Federal (United States Code)",
  "US-IN": "Indiana (Indiana Code)",
};

// Writes 126863 as 126,863. The locale is fixed so the counts read the same in every browser.
function formatCount(value: number) {
  return value.toLocaleString("en-US");
}

// A count the run never took shows as an em dash rather than 0.
function countOrDash(value: number | null | undefined) {
  return value == null ? "—" : formatCount(value);
}

// What a run's Outcome cell reads: "Succeeded", "Running" or "Failed: <error>".
function outcome(run: RefreshRun) {
  if (run.status === "succeeded") return "Succeeded";
  if (run.status === "running") return "Running";
  if (run.status === "failed") return run.error ? `Failed: ${run.error}` : "Failed";
  return run.status;
}

// The API writes times in UTC with a Z; the browser shows them in the reader's own time zone.
function RunTime({ at }: { at: string | null }) {
  if (!at) return <>not finished yet</>;
  return (
    <time dateTime={at}>{new Date(at).toLocaleString(undefined, { timeZoneName: "short" })}</time>
  );
}

export default function StatuteStatusPage() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [role, setRole] = useState<string | null>(null); // from /auth/me, once signed in
  const [status, setStatus] = useState<StatuteStatus | null>(null);
  const [loadRetry, setLoadRetry] = useState(0);
  const [error, setError] = useState<Error | string | null>(null);

  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;
    let active = true;
    async function load() {
      try {
        const token = await getToken();
        if (!active) return;
        // Start clean: a sign-in after a sign-out must not keep the earlier account's role,
        // report or error on the screen while the new one is checked.
        setRole(null);
        setStatus(null);
        setError("");
        const account: Account = await apiRequest("/auth/me", token);
        if (!active) return;
        setRole(account.role);
        // The API refuses anyone else anyway (403, sent as request_failed until the shared
        // error helper knows admin_required), so the page stops here with its own message.
        if (account.role !== "admin") return;
        const loaded: StatuteStatus = await apiRequest("/admin/statute-status", token);
        if (active) setStatus(loaded);
      } catch (e) {
        if (active) setError(e instanceof Error ? e : "Unable to load the statute status. Reload the page or check your input.");
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken, isLoaded, isSignedIn, loadRetry]);

  // Everything after sign-in is shown only while signed in: Clerk ends the session in every
  // tab at once, and a stale report must not stay next to the sign-in link.
  return (
    <>
      <PageHead
        title="Statute corpus status"
        description="Which Indiana Code and U.S. Code titles are loaded, and when each was last refreshed."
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
            {error && <ErrorNotice error={error} onRetry={() => { setError(null); setLoadRetry(n => n + 1); }} />}
            {role === null && !error && <Loading label="Checking your account…" />}
            {role !== null && role !== "admin" && <p>This page is for Jurix administrators.</p>}
            {role === "admin" && !status && !error && (
              <Loading label="Loading the statute status…" />
            )}
            {status && (
              <>
                <StatusReport status={status} />
                <RefreshRuns runs={status.recent_runs ?? []} dates={status} />
              </>
            )}
          </>
        )}
      </div>
    </>
  );
}

// The report: the totals, one section per jurisdiction with its sources, and the samples.
function StatusReport({ status }: { status: StatuteStatus }) {
  const codes = status.jurisdictions.map((entry) => entry.jurisdiction);
  return (
    <>
      <section aria-labelledby="totals" className="jx-card jx-stack-sm">
        <h2 id="totals">Totals</h2>
        <dl className="jx-dl">
          <dt>Sections</dt>
          <dd>{formatCount(status.section_count)}</dd>
          <dt>Chunks</dt>
          <dd>{formatCount(status.chunk_count)}</dd>
          <dt>Jurisdictions</dt>
          <dd>{codes.length > 0 ? codes.join(", ") : "None yet"}</dd>
          <dt>Last run</dt>
          <dd><RunTime at={status.last_run_at} /></dd>
        </dl>
      </section>
      {status.jurisdictions.map((entry) => {
        const code = entry.jurisdiction;
        return (
          <section key={code} aria-labelledby={`jurisdiction-${code}`} className="jx-card jx-stack-sm">
            <h2 id={`jurisdiction-${code}`}>
              {JURISDICTION_NAMES[code] ?? code}
            </h2>
            <p>
              {formatCount(entry.section_count)} sections in{" "}
              {formatCount(entry.chunk_count)} chunks.
            </p>
            <ul className="jx-bullets">
              {entry.sources.map((source) => (
                <li key={source.source_name}>
                  {source.source_name}: {formatCount(source.chunk_count)} chunks, last run{" "}
                  <RunTime at={source.last_run_at} />
                </li>
              ))}
            </ul>
          </section>
        );
      })}
      <section aria-labelledby="samples" className="jx-card jx-stack-sm">
        <h2 id="samples">Sample sections</h2>
        {status.samples.length === 0 ? (
          <p>No sections stored yet.</p>
        ) : (
          <ol>
            {status.samples.map((sample) => (
              <li key={sample.source_id}>
                {sample.citation} ({sample.jurisdiction}): {sample.title}
              </li>
            ))}
          </ol>
        )}
      </section>
    </>
  );
}

// The newest statute runs: when each started, what it added and removed, what its text is
// current through, and why a failed run failed.
function RefreshRuns({ runs, dates }: { runs: RefreshRun[]; dates: RefreshDates }) {
  return (
    <section aria-labelledby="runs" className="jx-card jx-stack-sm">
      <h2 id="runs">Refresh runs</h2>
      <RefreshSchedule dates={dates} />
      {runs.length === 0 ? (
        <p>No runs recorded yet.</p>
      ) : (
        <div className="overflow-x-auto">
          <div className="jx-table-wrap" role="region" tabIndex={0} aria-label="Refresh runs">
            <table className="jx-table">
            <thead>
              <tr>
                <th>Started</th>
                <th>Source</th>
                <th>Outcome</th>
                <th>Added</th>
                <th>Removed</th>
                <th>Current through</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.run_id}>
                  <td><RunTime at={run.started_at} /></td>
                  <td>{run.source_name}</td>
                  <td>{outcome(run)}</td>
                  <td>{countOrDash(run.sections_added)}</td>
                  <td>{countOrDash(run.sections_removed)}</td>
                  <td>{run.current_through ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </div>
      )}
    </section>
  );
}
