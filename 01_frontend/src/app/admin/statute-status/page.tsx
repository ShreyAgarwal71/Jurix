"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { DisclaimerBanner } from "../../components/disclaimer-banner";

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

// The whole response: the totals, one entry per jurisdiction, and the sample sections.
type StatuteStatus = {
  section_count: number;
  chunk_count: number;
  last_run_at: string | null; // the newest of the sources' last runs
  jurisdictions: JurisdictionStatus[];
  samples: SampleSection[];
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
        // The API refuses anyone else anyway (403, sent as request_failed until the shared
        // error helper knows admin_required), so the page stops here with its own message.
        if (account.role !== "admin") return;
        const loaded: StatuteStatus = await apiRequest("/admin/statute-status", token);
        if (active) setStatus(loaded);
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Unable to load the statute status.");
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
      <h1 className="text-3xl font-bold">Statute corpus status</h1>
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
            <p role="status">Loading the statute status…</p>
          )}
          {status && <StatusReport status={status} />}
        </>
      )}
    </main>
  );
}

// The report: the totals, one section per jurisdiction with its sources, and the samples.
function StatusReport({ status }: { status: StatuteStatus }) {
  const codes = status.jurisdictions.map((entry) => entry.jurisdiction);
  return (
    <>
      <section aria-labelledby="totals" className="space-y-2">
        <h2 id="totals" className="text-xl font-bold">Totals</h2>
        <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1">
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
          <section key={code} aria-labelledby={`jurisdiction-${code}`} className="space-y-2">
            <h2 id={`jurisdiction-${code}`} className="text-xl font-bold">
              {JURISDICTION_NAMES[code] ?? code}
            </h2>
            <p>
              {formatCount(entry.section_count)} sections in{" "}
              {formatCount(entry.chunk_count)} chunks.
            </p>
            <ul className="list-disc pl-6">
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
      <section aria-labelledby="samples" className="space-y-2">
        <h2 id="samples" className="text-xl font-bold">Sample sections</h2>
        {status.samples.length === 0 ? (
          <p>No sections stored yet.</p>
        ) : (
          <ol className="list-decimal pl-6">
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
