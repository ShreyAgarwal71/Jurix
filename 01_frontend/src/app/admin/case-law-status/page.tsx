"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { DisclaimerBanner } from "../../components/disclaimer-banner";

// The admin page for the case-law corpus (US-01-D, T-20). It has the same structure as
// admin/statute-status/page.tsx, so the two admin pages behave the same way.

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
};

// The whole response: the totals, one entry per jurisdiction, and the newest opinions.
type CaseLawStatus = {
  opinion_count: number;
  chunk_count: number;
  last_run_at: string | null; // the newest of the courts' last runs
  jurisdictions: JurisdictionStatus[];
  samples: SampleCase[];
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

export default function CaseLawStatusPage() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [role, setRole] = useState<string | null>(null); // from /auth/me, once signed in
  const [status, setStatus] = useState<CaseLawStatus | null>(null);
  const [error, setError] = useState("");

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
        if (active) setError(e instanceof Error ? e.message : "Unable to load the case-law status.");
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken, isLoaded, isSignedIn]);

  // Everything after sign-in is shown only while signed in: Clerk ends the session in every
  // tab at once, and a stale report must not stay next to the sign-in link.
  return (
    <main className="mx-auto w-full max-w-3xl space-y-6 px-6 py-10">
      <Link href="/" className="font-bold">Jurix</Link>
      <h1 className="text-3xl font-bold">Case-law corpus status</h1>
      <DisclaimerBanner />
      {!isLoaded && <p role="status">Loading…</p>}
      {isLoaded && !isSignedIn && (
        <p>
          <Link className="underline" href="/authentication/sign-in">Sign in</Link> as an
          administrator to see this page.
        </p>
      )}
      {isSignedIn && (
        <>
          {error && <p role="alert" className="text-red-700 dark:text-red-300">{error}</p>}
          {role === null && !error && <p role="status">Checking your account…</p>}
          {role !== null && role !== "admin" && <p>This page is for Jurix administrators.</p>}
          {role === "admin" && !status && !error && (
            <p role="status">Loading the case-law status…</p>
          )}
          {status && <StatusReport status={status} />}
        </>
      )}
    </main>
  );
}

// The report: the notice, the totals, one section per jurisdiction with its courts, and the
// sample cases.
function StatusReport({ status }: { status: CaseLawStatus }) {
  const codes = status.jurisdictions.map((entry) => entry.jurisdiction);
  return (
    <>
      <p className="text-sm">{status.case_treatment_notice}</p>
      <section aria-labelledby="totals" className="space-y-2">
        <h2 id="totals" className="text-xl font-bold">Totals</h2>
        <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1">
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
          <section key={code} aria-labelledby={`jurisdiction-${code}`} className="space-y-2">
            <h2 id={`jurisdiction-${code}`} className="text-xl font-bold">
              {JURISDICTION_NAMES[code] ?? code}
            </h2>
            <p>
              {opinions(entry.opinion_count)} in {formatCount(entry.chunk_count)} chunks.
            </p>
            <ul className="list-disc pl-6">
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
      <section aria-labelledby="samples" className="space-y-2">
        <h2 id="samples" className="text-xl font-bold">Sample cases</h2>
        {status.samples.length === 0 ? (
          <p>No cases stored yet.</p>
        ) : (
          <ol className="list-decimal pl-6">
            {status.samples.map((sample) => (
              <li key={sample.source_id}>
                <span className="font-semibold">{sample.title}</span>, {sample.citation} (
                {sample.court_name}, <DecisionDate date={sample.decision_date} />)
              </li>
            ))}
          </ol>
        )}
      </section>
    </>
  );
}
