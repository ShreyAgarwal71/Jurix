"use client";

import Link from "next/link";

import type { ClauseLawLookup } from "@/lib/documents";

export function ClauseLaw({
  lookup,
  documentId,
}: {
  lookup: ClauseLawLookup | null | undefined;
  documentId: string;
}) {
  if (!lookup) return null;

  const scope =
    lookup.jurisdiction === "US-IN"
      ? "Indiana + federal law"
      : "Federal law only";

  return (
    <section aria-label="Law on this kind of clause" className="jx-stack-sm">
      <h4>Law on this kind of clause</h4>
      <p className="jx-small">{scope}</p>

      {lookup.status === "no_relevant_results" && (
        <p>No law found in your jurisdiction for this clause type.</p>
      )}

      {(lookup.status === "pending" || lookup.status === "running") && (
        <p role="status">Law lookup is not finished yet.</p>
      )}

      {lookup.status === "failed" && (
        <p>
          The law lookup could not finish. Try again using the document
          controls.
        </p>
      )}

      {lookup.status === "results_found" && lookup.retrieval_id && (
        <ul className="jx-stack">
          {lookup.sources.map((source) => (
            // The excerpt is cut to one line; the full passage is on the source page.
            <li key={source.source_id}>
              <Link
                className="jx-link"
                href={`/sources/${encodeURIComponent(source.source_id)}?retrieval_id=${encodeURIComponent(lookup.retrieval_id!)}&document_id=${encodeURIComponent(documentId)}`}
              >
                {source.citation || source.title}
              </Link>
              <p className="jx-small line-clamp-1">{source.excerpt}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
