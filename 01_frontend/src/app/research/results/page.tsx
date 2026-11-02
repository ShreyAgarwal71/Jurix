"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { ApiError, apiRequest } from "@/lib/api";
import { AddToMatterButton } from "../../components/add-to-matter-button";
import { CorpusStamp } from "../../components/corpus-stamp";
import { DisclaimerBanner } from "../../components/disclaimer-banner";
import { SaveAsMatterButton } from "../../components/save-as-matter-button";

// The results of one research request (US-04-D, T-26): POST /research/retrieve for the request
// in ?query_id=, shown hit by hit. Each acceptance criterion of US-04-D can be seen here:
//   1. Case and Statute badges, and how each hit was found (by meaning, by words, or both)
//   2. each hit's jurisdiction badge, and the scope in the heading
//   3. the "no relevant results" message instead of a list
//   4. "Run again", which says whether the order stayed the same
//   6. each hit's title, excerpt, type and score
// Without a query_id it lists the user's confirmed requests (GET /research/queries) to pick from.

// The types below mirror 02_backend/app/schemas/retrieval.py.

// One retrieved passage.
type Hit = {
  rank: number;
  source_id: string;
  source_type: "case" | "statute";
  title: string;
  citation: string;
  jurisdiction: string; // "US-IN" or "US-FED"
  source_name: string;
  source_url: string;
  excerpt: string; // the exact stored passage
  court: string | null;
  decision_date: string | null;
  code_title: string | null;
  section: string | null;
  effective_date: string | null;
  corpus_refreshed_at: string | null;
  score: number; // the fused ranking score, not a probability
  vector_rank: number | null; // rank in the search by meaning, null if it missed
  keyword_rank: number | null; // rank in the search by words, null if it missed
  matched_by: ("vector" | "keyword")[];
};

// The response of POST /research/retrieve.
type Retrieval = {
  retrieval_id: string;
  query_id: string;
  status: "results_found" | "no_relevant_results";
  jurisdiction: string;
  issue_category: string;
  hits: Hit[];
  message: string | null; // only with no_relevant_results
  case_treatment_notice: string;
};

// One of the user's confirmed requests, from GET /research/queries.
type ConfirmedQuery = {
  query_id: string;
  jurisdiction: string;
  issue_category: string;
  description: string;
  created_at: string | null;
};

// How a "Run again" compared with the run before it: how many hits each run found, and which
// hits are at a different rank.
type Comparison = { before: number; after: number; moved: Set<string> };

// A failed request, as its alert shows it.
type Failure = { message: string; needsTerms: boolean };

const SCOPES: Partial<Record<string, string>> = {
  "US-IN": "Indiana + federal law",
  "US-FED": "Federal law only",
};
// A hit's jurisdiction in the words its source page uses (JURISDICTIONS in
// src/app/sources/[id]/page.tsx). Retrieval returns only these two codes
// (02_backend/app/retrieval/scope.py).
const JURISDICTIONS: Partial<Record<string, string>> = { "US-IN": "Indiana", "US-FED": "Federal" };
const CATEGORIES: Partial<Record<string, string>> = {
  housing: "Housing",
  employment: "Employment",
  contracts: "Contracts",
  other: "Other",
};
const EXCERPT_CHARACTERS = 300;

// The page reads the query string, which a prerendered page may do only inside Suspense.
export default function ResultsPage() {
  return (
    <Suspense fallback={<ResultsLoading />}>
      <ResultsForQuery />
    </Suspense>
  );
}

// The fallback: ResultsView's top, its heading and the disclaimer, above a loading line. A
// production build sends it as the page's first HTML, and every research view shows the
// disclaimer without scrolling.
function ResultsLoading() {
  return (
    <main className="mx-auto w-full max-w-3xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold">Research results</h1>
      <DisclaimerBanner />
      <p role="status">Loading…</p>
    </main>
  );
}

// Another account or another query id gets a fresh view, as on the answer page.
function ResultsForQuery() {
  const queryId = useSearchParams().get("query_id");
  const { userId } = useAuth();
  return <ResultsView key={`${userId}:${queryId}`} queryId={queryId} />;
}

function ResultsView({ queryId }: { queryId: string | null }) {
  const { isLoaded, isSignedIn } = useAuth();
  return (
    <main className="mx-auto w-full max-w-3xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold">Research results</h1>
      <DisclaimerBanner />
      {!isLoaded && <p role="status">Loading…</p>}
      {isLoaded && !isSignedIn && (
        <p>
          <Link className="underline" href="/authentication/sign-in">Sign in</Link> to see your
          results.
        </p>
      )}
      {isSignedIn && (queryId ? <Results queryId={queryId} /> : <QueryPicker />)}
    </main>
  );
}

// Retrieves once on load, and again on "Run again", comparing the two orders.
function Results({ queryId }: { queryId: string }) {
  const { getToken } = useAuth();
  const [retrieval, setRetrieval] = useState<Retrieval | null>(null);
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [running, setRunning] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);

  const retrieve = useCallback(async (token: string | null): Promise<Retrieval> => {
    return apiRequest("/research/retrieve", token, {
      method: "POST",
      body: JSON.stringify({ query_id: queryId }),
    });
  }, [queryId]);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const token = await getToken();
        // Checked before the POST, not only after it: development's Strict Mode runs this
        // effect twice, and one visit must store one retrieval.
        if (!active) return;
        const loaded = await retrieve(token);
        if (active) setRetrieval(loaded);
      } catch (e) {
        if (active) setFailure(toFailure(e, "Unable to find sources."));
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken, retrieve]);

  // "Run again" beside the results, and "Try again" after a failed first load: one POST per
  // click. A failure leaves the results on screen under its alert, so Run again stays usable.
  async function runAgain() {
    if (running) return;
    setRunning(true);
    setFailure(null);
    try {
      const again = await retrieve(await getToken());
      if (retrieval) setComparison(compare(retrieval.hits, again.hits));
      setRetrieval(again);
    } catch (e) {
      setFailure(toFailure(e, "Unable to find sources."));
    } finally {
      setRunning(false);
    }
  }

  if (!retrieval) {
    if (!failure) return <p role="status">Finding the most relevant law…</p>;
    // Nothing loaded, so the alert alone would be a dead end: retry, or open another search.
    return (
      <>
        <FailureAlert failure={failure} />
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            className="rounded border px-3 py-1 font-semibold"
            onClick={runAgain}
          >
            Try again
          </button>
          <Link className="underline" href="/research/results">Your confirmed searches</Link>
        </div>
      </>
    );
  }

  const found = retrieval.status === "results_found";
  return (
    <>
      {failure && <FailureAlert failure={failure} />}
      <p className="text-lg">
        {SCOPES[retrieval.jurisdiction] ?? retrieval.jurisdiction} ·{" "}
        {CATEGORIES[retrieval.issue_category] ?? retrieval.issue_category}
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          className="rounded border px-3 py-1 font-semibold"
          onClick={runAgain}
          disabled={running}
        >
          {running ? "Running…" : "↻ Run again"}
        </button>
        {found && <SaveAsMatterButton queryId={retrieval.query_id} />}
        {comparison && <ComparisonNote comparison={comparison} />}
      </div>
      {found ? (
        <>
          <p className="text-sm">{retrieval.case_treatment_notice}</p>
          <ol className="space-y-4">
            {retrieval.hits.map((hit) => (
              <HitCard
                key={hit.source_id}
                hit={hit}
                moved={comparison?.moved.has(hit.source_id) ?? false}
              />
            ))}
          </ol>
          <Link
            className="inline-block rounded border px-4 py-2 font-semibold"
            href={`/research/answer?retrieval_id=${encodeURIComponent(retrieval.retrieval_id)}`}
          >
            Get an answer →
          </Link>
        </>
      ) : (
        <div role="status" className="rounded border p-6 text-center">
          {retrieval.message}
        </div>
      )}
    </>
  );
}

// Which hits are at a different rank than in the run before ("Run again").
function compare(before: Hit[], after: Hit[]): Comparison {
  const rankBefore = new Map(before.map((hit) => [hit.source_id, hit.rank]));
  const moved = new Set(
    after.filter((hit) => rankBefore.get(hit.source_id) !== hit.rank).map((hit) => hit.source_id),
  );
  return { before: before.length, after: after.length, moved };
}

function ComparisonNote({ comparison }: { comparison: Comparison }) {
  const { before, after, moved } = comparison;
  const amber = "text-amber-700 dark:text-amber-400";
  let text: string;
  let tone = "";
  if (before === 0 && after === 0) {
    // Both runs found nothing, so there is no order to compare.
    text = "No relevant results either time";
  } else if (moved.size > 0) {
    text = `⚠ ${moved.size} ${moved.size === 1 ? "hit" : "hits"} changed position`;
    tone = amber;
  } else if (before !== after) {
    // No hit moved, but the last ones dropped out: "0 hits changed position" would hide that.
    text = `⚠ The number of hits changed (${before} → ${after})`;
    tone = amber;
  } else {
    text = `✓ Same order as the last run (${after} of ${after} hits)`;
    tone = "text-green-700 dark:text-green-400";
  }
  return (
    <p role="status" className={`font-semibold ${tone}`.trim()}>
      {text}
    </p>
  );
}

// One hit: rank, title, citation, badges, score, how it was found, excerpt, source and date.
function HitCard({ hit, moved }: { hit: Hit; moved: boolean }) {
  const excerpt =
    hit.excerpt.length > EXCERPT_CHARACTERS
      ? `${hit.excerpt.slice(0, EXCERPT_CHARACTERS).trimEnd()}…`
      : hit.excerpt;
  return (
    <li
      className={`space-y-2 rounded border p-4 ${moved ? "border-amber-500 bg-amber-50 dark:bg-amber-950" : ""}`}
    >
      <div className="flex flex-wrap items-baseline gap-2">
        <span className="text-lg font-bold">{hit.rank}</span>
        <h2 className="text-lg font-semibold">{hit.title}</h2>
      </div>
      <p className="text-sm">{hit.citation}</p>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge>{hit.source_type === "case" ? "Case" : "Statute"}</Badge>
        <Badge>{JURISDICTIONS[hit.jurisdiction] ?? hit.jurisdiction}</Badge>
        <span>Score {hit.score.toFixed(4)}</span>
      </div>
      <FoundBy hit={hit} />
      {/* A URL in an opinion is one long word; without the break it widens a phone screen. */}
      <p className="text-sm wrap-break-word">&ldquo;{excerpt}&rdquo;</p>
      <CorpusStamp
        corpus={{ source_name: hit.source_name, last_refreshed: hit.corpus_refreshed_at }}
      />
      <Link
        className="text-sm underline"
        href={`/sources/${hit.source_id}`}
      >
        Open source →
      </Link>
      <AddToMatterButton
        itemType={hit.source_type}
        itemId={hit.source_id}
        label={hit.title}
      />
    </li>
  );
}

function Badge({ children }: { children: React.ReactNode }) {
  return <span className="rounded border px-2 py-0.5 text-xs font-semibold">{children}</span>;
}

// How fusion found the hit: its rank in each search, and which searches found it.
function FoundBy({ hit }: { hit: Hit }) {
  const ranks = [
    hit.vector_rank !== null ? `meaning #${hit.vector_rank}` : null,
    hit.keyword_rank !== null ? `words #${hit.keyword_rank}` : null,
  ].filter(Boolean);
  const label =
    hit.matched_by.length === 2
      ? "◆ both"
      : hit.matched_by[0] === "vector"
        ? "● meaning only"
        : "▲ words only";
  return (
    <p className="text-sm">
      Found by: {ranks.join(" · ")} <span className="font-semibold">{label}</span>
    </p>
  );
}

// The API refuses a research request from a user who has not accepted the current terms with
// the code terms_acceptance_required (02_backend/app/core/auth.py); the alert then links to them.
function toFailure(e: unknown, fallback: string): Failure {
  return {
    message: e instanceof Error ? e.message : fallback,
    needsTerms: e instanceof ApiError && e.code === "terms_acceptance_required",
  };
}

function FailureAlert({ failure }: { failure: Failure }) {
  return (
    <p role="alert" className="text-red-700 dark:text-red-300">
      {failure.message}
      {failure.needsTerms && (
        <>
          {" "}
          <Link className="underline" href="/terms">Open the research terms</Link>
        </>
      )}
    </p>
  );
}

// Lists the user's confirmed requests to open their results.
function QueryPicker() {
  const { getToken } = useAuth();
  const [queries, setQueries] = useState<ConfirmedQuery[] | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const loaded: { queries: ConfirmedQuery[] } = await apiRequest(
          "/research/queries",
          await getToken(),
        );
        if (active) setQueries(loaded.queries);
      } catch (e) {
        if (active) setFailure(toFailure(e, "Unable to load your searches."));
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken]);

  if (failure) return <FailureAlert failure={failure} />;
  if (!queries) return <p role="status">Loading your searches…</p>;
  if (queries.length === 0) {
    return (
      <p>
        No confirmed searches yet.{" "}
        <Link className="underline" href="/research">Start your research</Link> and confirm the
        facts first.
      </p>
    );
  }
  return (
    <section aria-labelledby="your-searches" className="space-y-2">
      <h2 id="your-searches" className="text-xl font-bold">Your confirmed searches</h2>
      <ul className="space-y-2">
        {queries.map((query) => (
          <li key={query.query_id}>
            <Link
              className="underline"
              href={`/research/results?query_id=${encodeURIComponent(query.query_id)}`}
            >
              {SCOPES[query.jurisdiction] ?? query.jurisdiction} ·{" "}
              {CATEGORIES[query.issue_category] ?? query.issue_category}
              {/* The date tells apart a user's several searches with the same scope. */}
              {query.created_at && (
                <>
                  {" "}
                  · <time dateTime={query.created_at}>{localTime(query.created_at)}</time>
                </>
              )}
            </Link>
            <p className="text-sm">{query.description}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

// The API sends times in UTC; the reader sees them in their own time zone, as
// components/corpus-stamp.tsx and the admin status pages show them.
function localTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { timeZoneName: "short" });
}
