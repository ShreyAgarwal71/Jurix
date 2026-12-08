"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";

import {
  resultsHref,
  scopeLabel,
  type HistoryChange,
  type HistoryRetrieval,
  type HistoryRerun,
} from "@/lib/research-history";

function changeLabel(change: HistoryChange) {
  switch (change.kind) {
    case "moved":
      return `Moved: #${change.old_rank} → #${change.new_rank}`;
    case "appeared":
      return "Appeared";
    case "disappeared":
      return "Disappeared";
    case "changed":
      return "Passage changed";
  }
}

function Column({
  title,
  retrieval,
  changes,
}: {
  title: string;
  retrieval: HistoryRetrieval | null;
  changes: HistoryChange[];
}) {
  return (
    <section
      aria-label={title}
      className="jx-card jx-stack-sm min-w-0"
    >
      <h3>{title}</h3>

      {!retrieval ? (
        <p className="jx-small jx-muted">No earlier results were stored for this request.</p>
      ) : (
        <>
          <p className="jx-xs jx-muted">
            {scopeLabel(
              retrieval.jurisdiction,
              retrieval.issue_category,
            )}
          </p>

          <Link
            className="jx-link jx-small"
            href={resultsHref(
              retrieval.query_id,
              retrieval.retrieval_id,
            )}
          >
            Open {title.toLowerCase()}
          </Link>

          {retrieval.hits.length === 0 ? (
            <p className="jx-small">
              {retrieval.cannot_answer?.message ??
                "No relevant sources were found."}
            </p>
          ) : (
            <ol className="jx-stack">
              {retrieval.hits.map((hit) => (
                <li
                  key={hit.source_id}
                  className="jx-stack-sm wrap-break-word"
                >
                  <h4 className="jx-label">
                    #{hit.rank} · {hit.title}
                  </h4>

                  <Link
                    className="jx-link jx-small"
                    href={`/sources/${encodeURIComponent(
                      hit.source_id,
                    )}?retrieval_id=${encodeURIComponent(
                      retrieval.retrieval_id,
                    )}`}
                  >
                    {hit.citation}
                  </Link>

                  {changes
                    .filter(
                      (change) =>
                        change.source_id === hit.source_id,
                    )
                    .map((change) => (
                      <p
                        key={change.kind}
                        className="jx-badge jx-badge-warning w-fit"
                      >
                        {changeLabel(change)}
                      </p>
                    ))}

                  <blockquote className="jx-quote jx-small whitespace-pre-wrap">
                    {hit.excerpt}
                  </blockquote>
                </li>
              ))}
            </ol>
          )}

          <p className="jx-xs jx-muted">
            {retrieval.case_treatment_notice}
          </p>
        </>
      )}
    </section>
  );
}

export function HistoryComparison({
  result,
  description,
  action,
}: {
  result: HistoryRerun;
  description: string;
  action?: React.ReactNode;
}) {
  const section = useRef<HTMLElement>(null);

  // The comparison renders below a possibly long list: show it and move focus to it.
  useEffect(() => {
    section.current?.scrollIntoView({ block: "start" });
    section.current?.focus({ preventScroll: true });
  }, [result]);

  return (
    <section
      ref={section}
      aria-labelledby="comparison-title"
      className="jx-section jx-stack scroll-mt-24"
      tabIndex={-1}
    >
      <div className="jx-spread flex-nowrap items-start">
        <div className="jx-stack-sm min-w-0">
          <h2 id="comparison-title">
            Compare search results
          </h2>

          <p className="jx-small whitespace-pre-wrap wrap-break-word">
            {description}
          </p>
        </div>

        {action && <div className="shrink-0">{action}</div>}
      </div>

      <p role="status" className="jx-callout">
        {result.comparison.unchanged
          ? "Same results as the original run"
          : "The new run is shown beside the original. Changes are marked below."}
      </p>

      <div className="jx-grid jx-grid-2">
        <Column
          title="Original results"
          retrieval={result.original_retrieval}
          changes={result.comparison.changes}
        />
        <Column
          title="New results"
          retrieval={result.new_retrieval}
          changes={result.comparison.changes}
        />
      </div>

      <p className="jx-xs jx-muted">
        The original results and answer remain saved.
        Running again does not generate a new answer.
      </p>
    </section>
  );
}   