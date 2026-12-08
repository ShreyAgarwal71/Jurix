import { apiRequest } from "./api";

// Bluebook citations for statutes and opinions, built only from a source's stored fields, and the
// one list "Copy all sources" copies (US-07-F, T-113). The fields mirror SourceResponse in
// 02_backend/app/schemas/sources.py. A statute's year is the year its code was last read from
// the official site (the corpus's last refresh), so every page gives the same year.

export type CitableSource = {
  source_type: "statute" | "case_law";
  title: string;
  citation: string;
  jurisdiction: string;
  date: string | null;
  case_law: { court: string } | null;
  statute: { code_title: string; section: string } | null;
  corpus?: { last_refreshed: string | null } | null;
};

export type CitationKind = "statute" | "case";

export type SourceCitation = {
  kind: CitationKind;
  bluebook: string | null; // null when the stored fields can't give a reliable citation
  display: string; // the source's own citation, shown and copied when bluebook is null
  unread?: boolean; // true when the source itself couldn't be read
};

export const CITATION_UNAVAILABLE = "Formatted citation unavailable";
export const NO_SOURCES_TO_COPY = "No sources to copy";

// The abbreviations of the courts in 02_backend/app/ingestion/case_law/records.py, by id (as a
// source page gives the court) and by name (as a search hit gives it).
const COURTS: Record<string, string> = {
  ind: "Ind.",
  indctapp: "Ind. Ct. App.",
  "Indiana Supreme Court": "Ind.",
  "Indiana Court of Appeals": "Ind. Ct. App.",
};
const INDIANA = new Set(["US-IN", "IN"]);
// A stored citation with a docket number is already a full slip-opinion citation:
// "Aegean LLC v. Taggart, No. 24A-PL-2270 (Ind. Ct. App. May 30, 2025)".
const SLIP_OPINION = ", No. ";

// "Ind. Code § 32-31-3-12 (2026)", "15 U.S.C. § 1681 (2026)", or "Doe v. Roe, 113 N.E.3d 611
// (Ind. 2020)". A statute whose code has no refresh date is cited without a year.
export function bluebookCitation(source: CitableSource): string | null {
  if (source.source_type === "statute") {
    const section = source.statute?.section.trim();
    if (!section) return null;
    const refreshed = source.corpus?.last_refreshed?.match(/^\d{4}/)?.[0];
    const year = refreshed ? ` (${refreshed})` : "";
    if (INDIANA.has(source.jurisdiction)) return `Ind. Code § ${section}${year}`;
    const title = source.statute?.code_title.trim();
    return title ? `${title} U.S.C. § ${section}${year}` : null;
  }
  if (source.citation.includes(SLIP_OPINION)) return source.citation;
  const court = source.case_law ? COURTS[source.case_law.court] : undefined;
  const year = source.date?.match(/^\d{4}/)?.[0];
  const name = source.title.trim();
  const reporter = source.citation.trim();
  if (!court || !year || !name || !reporter) return null;
  return `${name}, ${reporter} (${court} ${year})`;
}

export function sourceCitation(source: CitableSource): SourceCitation {
  return {
    kind: source.source_type === "statute" ? "statute" : "case",
    bluebook: bluebookCitation(source),
    display: source.citation,
  };
}

// The text a "Copy citation" button copies.
export function copyText(citation: SourceCitation): string {
  return citation.bluebook ?? citation.display;
}

// One citation per line, each source once, statutes first and then cases, each group in the
// order the sources first appear (the first line found is the one kept). A statute's citation
// ends with the year of the corpus's refresh, so an answer saved before a refresh and the
// statute's own page can give one section with two years: statutes are compared without that
// year. A case's year is part of its citation, so cases are compared by their exact text. An
// empty string means there is nothing to copy.
export function copyAllList(citations: SourceCitation[]): string {
  const seen = new Set<string>();
  const statutes: string[] = [];
  const cases: string[] = [];
  for (const citation of citations) {
    const text = copyText(citation);
    const key = citation.kind === "statute" ? text.replace(/ \(\d{4}\)$/, "") : text;
    if (seen.has(key)) continue;
    seen.add(key);
    (citation.kind === "statute" ? statutes : cases).push(text);
  }
  return [...statutes, ...cases].join("\n");
}

// A search hit's fields (RetrievalHit in 02_backend/app/schemas/retrieval.py) as a source, so
// an answer's or a result's citations need no extra request.
export type CitableHit = {
  source_type: "case" | "statute";
  title: string;
  citation: string;
  jurisdiction: string;
  court: string | null;
  decision_date: string | null;
  code_title: string | null;
  section: string | null;
  corpus_refreshed_at?: string | null;
};

export function hitCitation(hit: CitableHit): SourceCitation {
  return sourceCitation({
    source_type: hit.source_type === "case" ? "case_law" : "statute",
    title: hit.title,
    citation: hit.citation,
    jurisdiction: hit.jurisdiction,
    date: hit.decision_date,
    case_law: hit.court ? { court: hit.court } : null,
    statute: hit.section ? { code_title: hit.code_title ?? "", section: hit.section } : null,
    corpus: { last_refreshed: hit.corpus_refreshed_at ?? null },
  });
}

// A citation known only by its display text, as an answer's sources are until their source is
// read: "§" marks a statute.
export function displayCitation(display: string): SourceCitation {
  return { kind: display.includes("§") ? "statute" : "case", bluebook: null, display, unread: true };
}

// A source's citation, from GET /sources/{id}.
export async function getSourceCitation(token: string | null, sourceId: string): Promise<SourceCitation> {
  const source = await apiRequest(`/sources/${encodeURIComponent(sourceId)}`, token);
  if (typeof source?.citation !== "string" || typeof source?.title !== "string") {
    throw new Error("The source could not be read.");
  }
  return sourceCitation(source as CitableSource);
}
