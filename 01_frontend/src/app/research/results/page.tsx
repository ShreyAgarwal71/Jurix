"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { noSources, type CannotAnswer } from "@/lib/cannot-answer";
import { ErrorNotice } from "../../components/error-notice";
import { ApiError, apiRequest } from "@/lib/api";
import { sourceHref } from "@/lib/sources";
import { CannotAnswerPanel } from "../../components/cannot-answer-panel";
import { AddToMatterButton } from "../../components/add-to-matter-button";
import { CorpusStamp } from "../../components/corpus-stamp";
import { DisclaimerBanner } from "../../components/disclaimer-banner";
import { SaveAsMatterButton } from "../../components/save-as-matter-button";
import { historyHref, type HistoryEntry } from "@/lib/research-history";
import {
  Badge,
  EmptyState,
  Loading,
  PageHead,
  ResearchSteps,
} from "@/app/components/ui";

type Hit = {
  rank: number;
  source_id: string;
  source_type: "case" | "statute";
  title: string;
  citation: string;
  jurisdiction: string;
  source_name: string;
  source_url: string;
  excerpt: string;
  court: string | null;
  decision_date: string | null;
  code_title: string | null;
  section: string | null;
  effective_date: string | null;
  corpus_refreshed_at: string | null;
  current_through?: string | null; // missing from retrievals stored before it existed
  score: number;
  vector_rank: number | null;
  keyword_rank: number | null;
  matched_by: ("vector" | "keyword")[];
};

type Retrieval = {
  retrieval_id: string;
  query_id: string;
  status: "results_found" | "no_relevant_results";
  jurisdiction: string;
  issue_category: string;
  hits: Hit[];
  message: string | null;
  case_treatment_notice: string;
  cannot_answer?: CannotAnswer | null;
};

type ConfirmedQuery = {
  query_id: string;
  jurisdiction: string;
  issue_category: string;
  description: string;
  created_at: string | null;
  answer_status?:
    | "not_requested"
    | "pending"
    | "answered"
    | "no_answer"
    | "failed";
  facts_status?: string;
  open_target?: HistoryEntry["open_target"];
  latest_retrieval_id?: string | null;
};

type Comparison = {
  before: number;
  after: number;
  moved: Set<string>;
};

type Failure = {
  error: Error;
  message: string;
  needsTerms: boolean;
};

const SCOPES: Partial<Record<string, string>> = {
  "US-IN": "Indiana + federal law",
  "US-FED": "Federal law only",
};

const JURISDICTIONS: Partial<Record<string, string>> = {
  "US-IN": "Indiana",
  "US-FED": "Federal",
};

const CATEGORIES: Partial<Record<string, string>> = {
  housing: "Housing",
  employment: "Employment",
  contracts: "Contracts",
  other: "Other",
};

const EXCERPT_CHARACTERS = 300;

export default function ResultsPage() {
  return (
    <Suspense fallback={<ResultsLoading />}>
      <ResultsForQuery />
    </Suspense>
  );
}

function ResultsLoading() {
  return (
    <div className="jx-read mx-auto">
      <PageHead title="Research results" />
      <div className="jx-stack">
        <DisclaimerBanner />
        <Loading label="Loading…" />
      </div>
    </div>
  );
}

function ResultsForQuery() {
  const search = useSearchParams();
  const queryId = search.get("query_id");
  const retrievalId = search.get("retrieval_id");
  const { userId } = useAuth();

  return (
    <ResultsView
      key={`${userId}:${queryId}:${retrievalId}`}
      queryId={queryId}
      retrievalId={retrievalId}
    />
  );
}

function ResultsView({
  queryId,
  retrievalId,
}: {
  queryId: string | null;
  retrievalId: string | null;
}) {
  const { isLoaded, isSignedIn } = useAuth();

  return (
    <div className="jx-read mx-auto">
      {isSignedIn && queryId && <ResearchSteps current={2} />}
      <PageHead
        title="Research results"
        description={
          queryId
            ? "The sources that best match your confirmed facts, ranked by how closely they match. Open one to read its full text, or get an answer written from them."
            : "Choose one of your confirmed searches to see the law Jurix found for it."
        }
        actions={
          isSignedIn && (
            <Link href="/research/history" className="jx-btn jx-btn-ghost">
              Past searches
            </Link>
          )
        }
      />
      <div className="jx-stack">
        <DisclaimerBanner />

        {!isLoaded && <Loading label="Loading…" />}

        {isLoaded && !isSignedIn && (
          <EmptyState sentence="Sign in to see your results." action="Sign in" href="/authentication/sign-in" />
        )}

        {isSignedIn &&
          (queryId ? (
            <Results queryId={queryId} retrievalId={retrievalId} />
          ) : (
            <QueryPicker />
          ))}
      </div>
    </div>
  );
}

// A deleted request takes its results with it: then say the request is gone,
// rather than pointing the user back at it to run the search again.
async function storedSearch(
  retrievalId: string,
  queryId: string,
  token: string | null,
): Promise<Retrieval> {
  try {
    return await apiRequest(
      `/research/retrievals/${encodeURIComponent(retrievalId)}`,
      token,
    );
  } catch (error) {
    if (!(error instanceof ApiError) || error.code !== "retrieval_not_found") {
      throw error;
    }

    const request = await apiRequest(
      `/intake/${encodeURIComponent(queryId)}`,
      token,
    ).then(
      () => null,
      (value: unknown) => value,
    );

    throw request instanceof ApiError && request.status === 404
      ? request
      : error;
  }
}

function Results({
  queryId,
  retrievalId,
}: {
  queryId: string;
  retrievalId: string | null;
}) {
  const { getToken } = useAuth();

  const [retrieval, setRetrieval] = useState<Retrieval | null>(null);
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [running, setRunning] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [loadRetry, setLoadRetry] = useState(0);

  const retrieve = useCallback(
    async (token: string | null): Promise<Retrieval> => {
      return apiRequest("/research/retrieve", token, {
        method: "POST",
        body: JSON.stringify({ query_id: queryId }),
      });
    },
    [queryId],
  );

  useEffect(() => {
    let active = true;

    async function load() {
      try {
        const token = await getToken();

        // Prevent Strict Mode's discarded effect from creating a retrieval.
        if (!active) return;

        const loaded: Retrieval = retrievalId
          ? await storedSearch(retrievalId, queryId, token)
          : await retrieve(token);

        if (loaded.query_id !== queryId) {
          throw new Error(
            "This search does not belong to the selected request.",
          );
        }

        if (active) setRetrieval(loaded);
      } catch (error) {
        if (active) {
          setFailure(toFailure(error, "Unable to find sources."));
        }
      }
    }

    load();

    return () => {
      active = false;
    };
  }, [getToken, retrieve, retrievalId, queryId, loadRetry]);

  function retryLoading() {
    setFailure(null);
    setLoadRetry((previous) => previous + 1);
  }

  async function runAgain() {
    if (running) return;

    setRunning(true);
    setFailure(null);

    try {
      const again = await retrieve(await getToken());

      if (retrieval) {
        setComparison(compare(retrieval.hits, again.hits));
      }

      setRetrieval(again);
    } catch (error) {
      setFailure(toFailure(error, "Unable to find sources."));
    } finally {
      setRunning(false);
    }
  }

  if (!retrieval) {
    if (!failure) {
      return <Loading label="Finding the most relevant law…" />;
    }

    return (
      <>
        <FailureAlert failure={failure} onRetry={retryLoading} />
        <div className="jx-form-actions">
          <Link className="jx-btn jx-btn-ghost" href="/research/results">
            Your confirmed searches
          </Link>
        </div>
      </>
    );
  }

  const found = retrieval.status === "results_found";

  return (
    <>
      {failure && <FailureAlert failure={failure} onRetry={runAgain} retrying={running} />}

      <div className="jx-spread">
        <p className="jx-label">
          {SCOPES[retrieval.jurisdiction] ?? retrieval.jurisdiction} ·{" "}
          {CATEGORIES[retrieval.issue_category] ?? retrieval.issue_category}
        </p>
        <div className="jx-actions">
          {comparison && <ComparisonNote comparison={comparison} />}
          <button
            type="button"
            className="jx-btn jx-btn-sm"
            onClick={runAgain}
            disabled={running}
          >
            {running ? "Running…" : "↻ Run again"}
          </button>
        </div>
      </div>

      {found ? (
        <>
          <p className="jx-small jx-muted">{retrieval.case_treatment_notice}</p>

          <ol className="jx-stack">
            {retrieval.hits.map((hit) => (
              <HitCard
                key={hit.source_id}
                hit={hit}
                moved={comparison?.moved.has(hit.source_id) ?? false}
                retrievalId={retrieval.retrieval_id}
                queryId={retrieval.query_id}
              />
            ))}
          </ol>

          <div className="jx-form-actions">
            {queryId && (
              <Link className="jx-btn jx-btn-ghost" href={`/research/review/${encodeURIComponent(queryId)}`}>
                Edit facts
              </Link>
            )}
            <SaveAsMatterButton queryId={retrieval.query_id} />
            <Link
              className="jx-btn jx-btn-primary"
              href={`/research/answer?retrieval_id=${encodeURIComponent(retrieval.retrieval_id)}`}
            >
              Get an answer →
            </Link>
          </div>
        </>
      ) : (
        <CannotAnswerPanel
          key={retrieval.retrieval_id}
          outcome={retrieval.cannot_answer ?? noSources(retrieval.jurisdiction)}
          queryId={retrieval.query_id}
          retrievalId={retrieval.retrieval_id}
        />
      )}
    </>
  );
}

function compare(before: Hit[], after: Hit[]): Comparison {
  const rankBefore = new Map(before.map((hit) => [hit.source_id, hit.rank]));

  const moved = new Set(
    after
      .filter((hit) => rankBefore.get(hit.source_id) !== hit.rank)
      .map((hit) => hit.source_id),
  );

  return {
    before: before.length,
    after: after.length,
    moved,
  };
}

function ComparisonNote({ comparison }: { comparison: Comparison }) {
  const { before, after, moved } = comparison;
  let text: string;
  let tone: "neutral" | "warning" | "success" = "neutral";

  if (before === 0 && after === 0) {
    text = "No relevant results either time";
  } else if (moved.size > 0) {
    text = `⚠ ${moved.size} ${moved.size === 1 ? "hit" : "hits"} changed position`;
    tone = "warning";
  } else if (before !== after) {
    text = `⚠ The number of hits changed (${before} → ${after})`;
    tone = "warning";
  } else {
    text = `✓ Same order as the last run (${after} of ${after} hits)`;
    tone = "success";
  }

  return (
    <p role="status">
      <Badge tone={tone}>{text}</Badge>
    </p>
  );
}

// The loaded search's ids come from the page's state, not its address: after a new search the
// address names no search, and the source page needs this one to show the matched passage.
function HitCard({
  hit,
  moved,
  retrievalId,
  queryId,
}: {
  hit: Hit;
  moved: boolean;
  retrievalId: string;
  queryId: string;
}) {
  const excerpt =
    hit.excerpt.length > EXCERPT_CHARACTERS
      ? `${hit.excerpt.slice(0, EXCERPT_CHARACTERS).trimEnd()}…`
      : hit.excerpt;

  return (
    <li
      className="jx-card jx-stack-sm"
      style={moved ? { borderColor: "var(--jx-warning)", background: "var(--jx-warning-soft)" } : undefined}
    >
      <div className="jx-spread">
        <div className="jx-row">
          <span className="jx-clause-num">{hit.rank}</span>
          <Badge tone="info">{hit.source_type === "case" ? "Case" : "Statute"}</Badge>
          <Badge>{JURISDICTIONS[hit.jurisdiction] ?? hit.jurisdiction}</Badge>
        </div>
        <span className="jx-xs jx-muted">Score {hit.score.toFixed(4)}</span>
      </div>

      <h2>
        <Link className="jx-link" href={sourceHref(hit.source_id, { retrievalId, queryId })}>
          {hit.title}
        </Link>
      </h2>

      <p className="jx-small jx-muted">{hit.citation}</p>

      <FoundBy hit={hit} />

      <figure className="jx-quote">
        <blockquote className="jx-small wrap-break-word">&ldquo;{excerpt}&rdquo;</blockquote>
      </figure>

      <CorpusStamp
        corpus={{
          source_name: hit.source_name,
          last_refreshed: hit.corpus_refreshed_at,
          current_through: hit.current_through,
        }}
      />

      <div className="jx-row">
        <Link
          className="jx-btn jx-btn-sm"
          href={sourceHref(hit.source_id, { retrievalId, queryId })}
        >
          Open source →
        </Link>
        <AddToMatterButton
          itemType={hit.source_type}
          itemId={hit.source_id}
          label={hit.title}
        />
      </div>
    </li>
  );
}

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
    <p className="jx-xs jx-muted">
      Found by: {ranks.join(" · ")}{" "}
      <span className="jx-label">{label}</span>
    </p>
  );
}

function toFailure(error: unknown, fallback: string): Failure {
  const preserved = error instanceof Error ? error : new Error(fallback);
  return {
    error: preserved,
    message: preserved.message,
    needsTerms: preserved instanceof ApiError && preserved.code === "terms_acceptance_required",
  };
}

function FailureAlert({failure, onRetry, retrying = false}: {
  failure: Failure;
  onRetry?: () => void;
  retrying?: boolean;
}) {
  return (
    <div className="jx-stack-sm">
      <ErrorNotice error={failure.error} onRetry={onRetry} retrying={retrying} />
      {failure.needsTerms && (
        <Link className="jx-btn jx-btn-primary" href="/terms">Open the research terms</Link>
      )}
    </div>
  );
}

function QueryPicker() {
  const { getToken } = useAuth();
  const [queries, setQueries] = useState<ConfirmedQuery[] | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [loadRetry, setLoadRetry] = useState(0);

  useEffect(() => {
    let active = true;

    async function load() {
      try {
        const loaded: { queries: ConfirmedQuery[] } = await apiRequest(
          "/research/queries",
          await getToken(),
        );

        if (active) {
          setQueries(
            loaded.queries.filter(
              (query) =>
                !query.facts_status || query.facts_status === "confirmed",
            ),
          );
        }
      } catch (error) {
        if (active) {
          setFailure(toFailure(error, "Unable to load your searches."));
        }
      }
    }

    load();

    return () => {
      active = false;
    };
  }, [getToken, loadRetry]);

  if (failure) return <FailureAlert failure={failure} onRetry={() => {
    setFailure(null);
    setLoadRetry((previous) => previous + 1);
  }} />;
  if (!queries) return <Loading label="Loading your searches…" />;

  if (queries.length === 0) {
    return (
      <EmptyState
        sentence="No confirmed searches on this page. Start your research and confirm the facts first."
        action="Start your research"
        href="/research"
      />
    );
  }

  return (
    <section aria-labelledby="your-searches" className="jx-stack-sm">
      <h2 id="your-searches">Your confirmed searches</h2>

      <ul className="jx-list">
        {queries.map((query) => (
          <li key={query.query_id} className="jx-stack-sm">
            <Link className="jx-link font-semibold" href={historyHref(query)}>
              {SCOPES[query.jurisdiction] ?? query.jurisdiction} ·{" "}
              {CATEGORIES[query.issue_category] ?? query.issue_category}
              {query.created_at && (
                <>
                  {" "}
                  ·{" "}
                  <time dateTime={query.created_at}>
                    {localTime(query.created_at)}
                  </time>
                </>
              )}
            </Link>

            {query.answer_status === "no_answer" && (
              <span className="ml-2 align-middle">
                <Badge tone="warning">No answer</Badge>
              </span>
            )}

            <p className="jx-small jx-muted">{query.description}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

function localTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    timeZoneName: "short",
  });
}
