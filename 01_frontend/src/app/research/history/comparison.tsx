import Link from "next/link";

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
      className="min-w-0 space-y-3 rounded-lg border p-4"
    >
      <h3 className="text-xl font-semibold">{title}</h3>

      {!retrieval ? (
        <p>No earlier results were stored for this request.</p>
      ) : (
        <>
          <p>
            {scopeLabel(
              retrieval.jurisdiction,
              retrieval.issue_category,
            )}
          </p>

          <Link
            className="underline"
            href={resultsHref(
              retrieval.query_id,
              retrieval.retrieval_id,
            )}
          >
            Open {title.toLowerCase()}
          </Link>

          {retrieval.hits.length === 0 ? (
            <p>
              {retrieval.cannot_answer?.message ??
                "No relevant sources were found."}
            </p>
          ) : (
            <ol className="space-y-5">
              {retrieval.hits.map((hit) => (
                <li
                  key={hit.source_id}
                  className="space-y-2 break-words"
                >
                  <h4 className="font-semibold">
                    #{hit.rank} · {hit.title}
                  </h4>

                  <Link
                    className="underline"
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
                        className="w-fit rounded border px-2 py-1 text-sm font-semibold"
                      >
                        {changeLabel(change)}
                      </p>
                    ))}

                  <blockquote className="whitespace-pre-wrap border-l-2 pl-3">
                    {hit.excerpt}
                  </blockquote>
                </li>
              ))}
            </ol>
          )}

          <p className="text-sm">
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
}: {
  result: HistoryRerun;
  description: string;
}) {
  return (
    <section
      aria-labelledby="comparison-title"
      className="space-y-4"
      tabIndex={-1}
    >
      <h2
        id="comparison-title"
        className="text-2xl font-bold"
      >
        Compare search results
      </h2>

      <p className="whitespace-pre-wrap break-words">
        {description}
      </p>

      <p role="status">
        {result.comparison.unchanged
          ? "Same results as the original run"
          : "The new run is shown beside the original. Changes are marked below."}
      </p>

      <div className="grid gap-4 md:grid-cols-2">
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

      <p className="text-sm">
        The original results and answer remain saved.
        Running again does not generate a new answer.
      </p>
    </section>
  );
}   