"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { CorpusStamp } from "../../components/corpus-stamp";
import { DisclaimerBanner } from "../../components/disclaimer-banner";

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

// How a "Run again" compared with the run before it.
type Comparison = { same: boolean; moved: Set<string> };

const SCOPES: Partial<Record<string, string>> = {
  "US-IN": "Indiana + federal law",
  "US-FED": "Federal law only",
};
const JURISDICTIONS: Partial<Record<string, string>> = { "US-IN": "IN", "US-FED": "Federal" };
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
    <Suspense fallback={<p role="status">Loading…</p>}>
      <ResultsForQuery />
    </Suspense>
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
      <Link href="/" className="font-bold">Jurix</Link>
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
  const [error, setError] = useState("");

  const retrieve = useCallback(async (): Promise<Retrieval> => {
    return apiRequest("/research/retrieve", await getToken(), {
      method: "POST",
      body: JSON.stringify({ query_id: queryId }),
    });
  }, [getToken, queryId]);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const loaded = await retrieve();
        if (active) setRetrieval(loaded);
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Unable to find sources.");
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [retrieve]);

  async function runAgain() {
    if (!retrieval || running) return;
    setRunning(true);
    setError("");
    try {
      const again = await retrieve();
      setComparison(compare(retrieval.hits, again.hits));
      setRetrieval(again);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to find sources.");
    } finally {
      setRunning(false);
    }
  }

  if (error) return <p role="alert" className="text-red-700 dark:text-red-300">{error}</p>;
  if (!retrieval) return <p role="status">Finding the most relevant law…</p>;

  const found = retrieval.status === "results_found";
  return (
    <>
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
        {comparison && <ComparisonNote comparison={comparison} count={retrieval.hits.length} />}
      </div>
      {found ? (
        <>
          <p className="text-sm">{retrieval.case_treatment_notice}</p>
          <ol className="space-y-4">
            {retrieval.hits.map((hit) => (
              <HitCard
                key={hit.source_id}
                hit={hit}
                retrievalId={retrieval.retrieval_id}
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
  return { same: moved.size === 0 && before.length === after.length, moved };
}

function ComparisonNote({ comparison, count }: { comparison: Comparison; count: number }) {
  if (comparison.same) {
    return (
      <p role="status" className="font-semibold text-green-700 dark:text-green-400">
        ✓ Same order as the last run ({count} of {count} hits)
      </p>
    );
  }
  return (
    <p role="status" className="font-semibold text-amber-700 dark:text-amber-400">
      ⚠ {comparison.moved.size} {comparison.moved.size === 1 ? "hit" : "hits"} changed position
    </p>
  );
}

// One hit: rank, title, citation, badges, score, how it was found, excerpt, source and date.
function HitCard({ hit, retrievalId, moved }: { hit: Hit; retrievalId: string; moved: boolean }) {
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
      <p className="text-sm">&ldquo;{excerpt}&rdquo;</p>
      <CorpusStamp
        corpus={{ source_name: hit.source_name, last_refreshed: hit.corpus_refreshed_at }}
      />
      <Link
        className="text-sm underline"
        href={`/sources/${hit.source_id}?retrieval_id=${encodeURIComponent(retrievalId)}`}
      >
        Open source →
      </Link>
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

// Lists the user's confirmed requests to open their results.
function QueryPicker() {
  const { getToken } = useAuth();
  const [queries, setQueries] = useState<ConfirmedQuery[] | null>(null);
  const [error, setError] = useState("");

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
        if (active) setError(e instanceof Error ? e.message : "Unable to load your searches.");
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken]);

  if (error) return <p role="alert" className="text-red-700 dark:text-red-300">{error}</p>;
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
            </Link>
            <p className="text-sm">{query.description}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
