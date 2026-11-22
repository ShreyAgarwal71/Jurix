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
    <section aria-label="Law on this kind of clause" className="space-y-2">
      <h4 className="font-semibold">Law on this kind of clause</h4>
      <p className="text-sm">{scope}</p>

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
        <ul className="space-y-3">
          {lookup.sources.map((source) => (
            <li key={source.source_id}>
              <Link
                className="font-semibold underline"
                href={`/sources/${encodeURIComponent(source.source_id)}?retrieval_id=${encodeURIComponent(lookup.retrieval_id!)}&document_id=${encodeURIComponent(documentId)}`}
              >
                {source.citation || source.title}
              </Link>
              <p className="line-clamp-1 text-sm">{source.excerpt}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
