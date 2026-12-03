"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { apiRequest } from "@/lib/api";
import { DisclaimerBanner } from "../../components/disclaimer-banner";
import { type RefreshDates, RefreshSchedule } from "../../components/refresh-schedule";
import { Loading, PageHead } from "../../components/ui";

// The admin page for the case-law corpus (US-01-D, T-20). It has the same structure as
// admin/statute-status/page.tsx, so the two admin pages behave the same way.
// Below the report it has the page's demo tools, one per acceptance criterion a report alone
// can't show: the recent runs (criteria 3 and 6), the test query (criterion 5) and the
// ingestion check (criterion 2).

// The types below mirror the response of GET /admin/case-law-status, whose schema is
// 02_backend/app/schemas/case_law_status.py. A time is a UTC string such as
// "2026-10-03T03:25:01Z", or null when no run has finished. A date is "YYYY-MM-DD".

// What's stored for one court.
type CourtStatus = {
  court: string; // CourtListener's id, e.g. "indctapp"
  court_name: string; // "Indiana Court of Appeals"
  opinion_count: number;
  chunk_count: number;
  last_run_at: string | null; // the latest finish of the runs whose chunks are still stored
};

// What's stored for one jurisdiction, "US-IN" or "US-FED".
type JurisdictionStatus = {
  jurisdiction: string;
  opinion_count: number; // distinct opinions; an opinion is stored as one or more chunks
  chunk_count: number;
  courts: CourtStatus[];
};

// A stored opinion, shown so the reader can see that real cases are there.
type SampleCase = {
  source_id: string;
  jurisdiction: string;
  title: string; // the case name
  citation: string; // "113 N.E.3d 611", or the docket-number fallback for newer opinions
  court_name: string;
  decision_date: string; // "2025-05-30"
  source_url: string; // the opinion on courtlistener.com
};

// One ingestion run of the case-law corpus, from law.corpus_runs.
type RecentRun = {
  run_id: number;
  corpus_type: string; // "case_law"
  source_name: string;
  status: string; // "running", "succeeded" or "failed"
  started_at: string | null;
  finished_at: string | null; // null while running
  records_added: number; // opinions saved, re-saved ones included
  records_skipped: number; // documents skipped as malformed, without text...
  // The four fields below are optional, as older APIs lack them. A count is null when the run
  // did not take it; for case law a "section" is an opinion, and none is ever removed.
  sections_added?: number | null; // opinions not stored before
  sections_removed?: number | null;
  current_through?: string | null; // e.g. "October 14, 2026, the newest opinion's date"
  error?: string | null; // why a failed run failed
};

// The whole response: the totals, one entry per jurisdiction, the newest opinions, the runs and
// the refresh schedule.
type CaseLawStatus = RefreshDates & {
  opinion_count: number;
  chunk_count: number;
  last_run_at: string | null; // the newest of the courts' last runs
  jurisdictions: JurisdictionStatus[];
  samples: SampleCase[];
  recent_runs: RecentRun[]; // newest first
  disclaimer: string; // always "Research, not legal advice."
  case_treatment_notice: string; // required wherever cases are shown (API contract)
};

// What GET /auth/me says about the signed-in user; only the role matters here.
type Account = { role: string };

// Readable names for the jurisdiction codes. Partial, so a code missing from this list gives
// undefined and the page shows the code itself.
const JURISDICTION_NAMES: Partial<Record<string, string>> = {
  "US-FED": "Federal courts",
  "US-IN": "Indiana courts",
};

// Writes 126863 as 126,863. The locale is fixed so the counts read the same in every browser.
function formatCount(value: number) {
  return value.toLocaleString("en-US");
}

// A count the run never took shows as an em dash rather than 0.
function countOrDash(value: number | null | undefined) {
  return value == null ? "—" : formatCount(value);
}

// "1 opinion" / "2 opinions".
function opinions(count: number) {
  return `${formatCount(count)} ${count === 1 ? "opinion" : "opinions"}`;
}

// The API writes times in UTC with a Z; the browser shows them in the reader's own time zone.
function RunTime({ at }: { at: string | null }) {
  if (!at) return <>not finished yet</>;
  return (
    <time dateTime={at}>{new Date(at).toLocaleString(undefined, { timeZoneName: "short" })}</time>
  );
}

// Writes "2026-10-02" as "Oct 2, 2026". A date-only string is read as UTC midnight, so it's
// also formatted in UTC: in the reader's time zone, Indiana included, it would show a day early.
function DecisionDate({ date }: { date: string }) {
  const shown = new Date(date).toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
  return <time dateTime={date}>{shown}</time>;
}

// A newer opinion's stored citation is the docket-number form, which already begins with the
// case name ("Aegean LLC v. Taggart, No. 24A-PL-2270 (…)"). Printed after the name, it would
// repeat it, so the name is cut off the front; a reporter citation is returned as it is.
function citationAfterName(citation: string, name: string | null): string {
  return name && citation.startsWith(`${name}, `) ? citation.slice(name.length + 2) : citation;
}

export default function CaseLawStatusPage() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [role, setRole] = useState<string | null>(null); // from /auth/me, once signed in
  const [status, setStatus] = useState<CaseLawStatus | null>(null);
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
        // The API refuses anyone else anyway (403 admin_required), so the page stops here
        // with its own message instead of asking.
        if (account.role !== "admin") return;
        const loaded: CaseLawStatus = await apiRequest("/admin/case-law-status", token);
        if (active) setStatus(loaded);
      } catch (e) {
        if (active) setError(e instanceof Error ? e : "Unable to load the case-law status. Reload the page or check your input.");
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
        title="Case-law corpus status"
        description="Which Indiana opinions are loaded, when the corpus last refreshed, and whether its ingestion checks pass."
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
              <Loading label="Loading the case-law status…" />
            )}
            {status && (
              <>
                <StatusReport status={status} />
                <RecentRuns runs={status.recent_runs ?? []} dates={status} />
                <TestQuery getToken={getToken} />
                <IngestionCheck getToken={getToken} />
              </>
            )}
          </>
        )}
      </div>
    </>
  );
}

// The report: the notice, the totals, one section per jurisdiction with its courts, and the
// sample cases.
function StatusReport({ status }: { status: CaseLawStatus }) {
  const codes = status.jurisdictions.map((entry) => entry.jurisdiction);
  return (
    <>
      <p className="jx-small">{status.case_treatment_notice}</p>
      <section aria-labelledby="totals" className="jx-card jx-stack-sm">
        <h2 id="totals">Totals</h2>
        <dl className="jx-dl">
          <dt>Opinions</dt>
          <dd>{formatCount(status.opinion_count)}</dd>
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
              {opinions(entry.opinion_count)} in {formatCount(entry.chunk_count)} chunks.
            </p>
            <ul className="jx-bullets">
              {entry.courts.map((court) => (
                <li key={court.court}>
                  {court.court_name}: {opinions(court.opinion_count)}, last run{" "}
                  <RunTime at={court.last_run_at} />
                </li>
              ))}
            </ul>
          </section>
        );
      })}
      <section aria-labelledby="samples" className="jx-card jx-stack-sm">
        <h2 id="samples">Sample cases</h2>
        {status.samples.length === 0 ? (
          <p>No cases stored yet.</p>
        ) : (
          <ol>
            {status.samples.map((sample) => (
              <li key={sample.source_id}>
                <span className="jx-label">{sample.title}</span>,{" "}
                {citationAfterName(sample.citation, sample.title)} (
                {sample.court_name}, <DecisionDate date={sample.decision_date} />,{" "}
                {sample.jurisdiction})
                {sample.source_url && (
                  <>
                    {" "}
                    <a className="jx-link" href={sample.source_url} target="_blank" rel="noreferrer">
                      CourtListener ↗
                    </a>
                  </>
                )}
              </li>
            ))}
          </ol>
        )}
      </section>
    </>
  );
}

// Clerk's getToken, handed to the tools so each can call the API on its own.
type GetToken = () => Promise<string | null>;

// The latest case-law runs (acceptance criteria 3 and 6): when each ran, what it saved and what
// it skipped, the opinions it added, what the corpus is current through, and why a run failed.
// A re-run of opinions already stored shows here as a new row while the opinion count above
// stays the same.
function RecentRuns({ runs, dates }: { runs: RecentRun[]; dates: RefreshDates }) {
  return (
    <section aria-labelledby="runs" className="jx-card jx-stack-sm">
      <h2 id="runs">Recent ingestion runs</h2>
      <RefreshSchedule dates={dates} />
      {runs.length === 0 ? (
        <p>No runs recorded yet.</p>
      ) : (
        <div className="overflow-x-auto">
          <div className="jx-table-wrap" role="region" tabIndex={0} aria-label="Recent ingestion runs">
            <table className="jx-table">
            <thead>
              <tr>
                <th>Run</th>
                <th>Finished</th>
                <th>Type</th>
                <th>Status</th>
                <th>Saved</th>
                <th>Skipped</th>
                <th>Added</th>
                <th>Removed</th>
                <th>Current through</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.run_id}>
                  <td>#{run.run_id}</td>
                  <td><RunTime at={run.finished_at} /></td>
                  <td>{run.corpus_type}</td>
                  <td>
                    {run.status}
                    {run.status === "failed" && run.error ? `: ${run.error}` : ""}
                  </td>
                  <td>{formatCount(run.records_added)}</td>
                  <td>{formatCount(run.records_skipped)}</td>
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

// One opinion the test query found (GET /admin/case-law-status/search).
type SearchHit = {
  source_id: string;
  title: string;
  citation: string;
  court_name: string;
  decision_date: string;
  source_url: string;
  words_matched: number;
  excerpt: string;
};

// The test query (acceptance criterion 5): a keyword search run directly on the case-law table,
// listing each opinion it finds with its citation.
function TestQuery({ getToken }: { getToken: GetToken }) {
  const formRef = useRef<HTMLFormElement>(null);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<Error | string | null>(null);

  async function search(e: React.FormEvent) {
    e.preventDefault();
    if (!query.trim() || searching) return;
    setSearching(true);
    setError("");
    try {
      const token = await getToken();
      const result: { hits: SearchHit[] } = await apiRequest(
        `/admin/case-law-status/search?q=${encodeURIComponent(query.trim())}`,
        token,
      );
      setHits(result.hits);
    } catch (e) {
      setHits(null);
      setError(e instanceof Error ? e : "Unable to search the case law. Reload the page or check your input.");
    } finally {
      setSearching(false);
    }
  }

  return (
    <section aria-labelledby="test-query" className="jx-card jx-stack-sm">
      <h2 id="test-query">Test a query (case law only)</h2>
      <form ref={formRef} onSubmit={search} className="flex gap-2">
        <label htmlFor="case-law-query" className="sr-only">Words to search for</label>
        <input
          id="case-law-query"
          className="jx-input flex-1"
          value={query}
          maxLength={500}
          placeholder="e.g. debt collection apartment rent"
          onChange={(e) => setQuery(e.target.value)}
        />
        <button type="submit" className="jx-btn jx-btn-sm" disabled={searching || !query.trim()}>
          {searching ? "Searching…" : "Search"}
        </button>
      </form>
      {error && <ErrorNotice error={error} onRetry={() => formRef.current?.requestSubmit()} retrying={searching} />}
      {hits && hits.length === 0 && <p>No stored opinion contains those words.</p>}
      {hits && hits.length > 0 && (
        <ol className="jx-stack-sm">
          {hits.map((hit) => (
            <li key={hit.source_id}>
              <span className="jx-label">{hit.title}</span>
              <br />
              <span className="jx-small">
                {citationAfterName(hit.citation, hit.title)} · {hit.court_name} · <DecisionDate date={hit.decision_date} /> ·{" "}
                {hit.words_matched} {hit.words_matched === 1 ? "word" : "words"} matched ·{" "}
                <a className="jx-link" href={hit.source_url} target="_blank" rel="noreferrer">
                  CourtListener ↗
                </a>
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

// A stored sample opinion of the ingestion check.
type CheckSample = { id: string; label: string };

// One chunk a real run would save.
type ChunkPreview = {
  chunk_index: number;
  tokens: number;
  jurisdiction: string;
  court_name: string;
  decision_date: string;
  citation: string;
  source_url: string;
  preview: string;
};

// What a real run would do with one sample (GET /admin/case-law-status/check).
type CheckResult = {
  sample_id: string;
  label: string;
  status: "skipped" | "would_save";
  reason: string | null;
  detail: string | null;
  case_name: string | null;
  chunks: ChunkPreview[];
};

// Every sample checked in order (GET /admin/case-law-status/check-all).
type CheckAll = {
  results: CheckResult[];
  checked: number;
  skipped: number;
  would_save: number;
};

// The ingestion check (acceptance criterion 2): runs stored sample opinions through the real
// parser and chunker without saving anything, so a skip can be seen happening.
function IngestionCheck({ getToken }: { getToken: GetToken }) {
  const [loadRetry, setLoadRetry] = useState(0);
  const lastCheck = useRef<(() => void) | null>(null);
  const [samples, setSamples] = useState<CheckSample[]>([]);
  const [sampleId, setSampleId] = useState("");
  const [result, setResult] = useState<CheckResult | null>(null);
  const [all, setAll] = useState<CheckAll | null>(null);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<Error | string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const loaded: { samples: CheckSample[] } = await apiRequest(
          "/admin/case-law-status/check-samples",
          await getToken(),
        );
        if (!active) return;
        setSamples(loaded.samples);
        setSampleId(loaded.samples[0]?.id ?? "");
      } catch (e) {
        if (active) setError(e instanceof Error ? e : "Unable to load the samples. Reload the page or check your input.");
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken, loadRetry]);

  async function run<T>(path: string, show: (body: T) => void) {
    if (checking) return;
    lastCheck.current = () => { void run(path, show); };
    setChecking(true);
    setError("");
    try {
      show((await apiRequest(path, await getToken())) as T);
    } catch (e) {
      setError(e instanceof Error ? e : "Unable to run the check. Reload the page or check your input.");
    } finally {
      setChecking(false);
    }
  }

  function checkOne() {
    if (!sampleId) return;
    run<CheckResult>(`/admin/case-law-status/check?sample_id=${encodeURIComponent(sampleId)}`, (body) => {
      setAll(null);
      setResult(body);
    });
  }

  function checkAll() {
    run<CheckAll>("/admin/case-law-status/check-all", (body) => {
      setResult(null);
      setAll(body);
    });
  }

  return (
    <section aria-labelledby="ingestion-check" className="jx-stack">
      <h2 id="ingestion-check">Ingestion check (nothing is saved)</h2>
      <p className="jx-small">
        Runs a stored sample opinion through the same parsing and chunking a real ingestion run
        uses, and shows what the run would do with it.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor="check-sample" className="jx-label">Sample opinion</label>
        <select
          id="check-sample"
          className="jx-select"
          value={sampleId}
          onChange={(e) => setSampleId(e.target.value)}
        >
          {samples.map((sample) => (
            <option key={sample.id} value={sample.id}>{sample.label}</option>
          ))}
        </select>
        <button type="button" className="jx-btn jx-btn-sm" onClick={checkOne} disabled={checking || !sampleId}>
          Check
        </button>
        <button type="button" className="jx-btn jx-btn-sm" onClick={checkAll} disabled={checking || samples.length === 0}>
          Check all samples
        </button>
      </div>
      {error && <ErrorNotice error={error} retrying={checking} onRetry={() => { if (lastCheck.current) lastCheck.current(); else { setError(null); setLoadRetry(n => n + 1); } }} />}
      {result && <CheckOutcome result={result} />}
      {all && (
        <div className="jx-stack">
          <p className="jx-label">
            {all.checked} checked · {all.skipped} skipped · {all.would_save} would be saved
          </p>
          {all.results.map((each) => (
            <CheckOutcome key={each.sample_id} result={each} />
          ))}
        </div>
      )}
    </section>
  );
}

// One sample's outcome: the skip and its reason, or the chunks with their metadata.
function CheckOutcome({ result }: { result: CheckResult }) {
  if (result.status === "skipped") {
    return (
      <div className="jx-card">
        <p className="jx-small">{result.label}</p>
        <p className="jx-label">
          ✗ Skipped: {result.reason} ({result.detail})
        </p>
        <p className="jx-small">Logged and skipped; the rest of the run continues.</p>
      </div>
    );
  }
  return (
    <div className="jx-card">
      <p className="jx-small">{result.label}</p>
      <p className="jx-label">
        ✓ Would save {result.chunks.length} {result.chunks.length === 1 ? "chunk" : "chunks"} of{" "}
        {result.case_name}
      </p>
      <ol className="jx-stack-sm jx-small">
        {result.chunks.map((chunk) => (
          <li key={chunk.chunk_index}>
            #{chunk.chunk_index} · {chunk.tokens} tokens · {chunk.court_name} ·{" "}
            <DecisionDate date={chunk.decision_date} /> · {chunk.jurisdiction} · {chunk.citation} ·{" "}
            <a className="jx-link" href={chunk.source_url} target="_blank" rel="noreferrer">
              CourtListener ↗
            </a>
          </li>
        ))}
      </ol>
    </div>
  );
}
