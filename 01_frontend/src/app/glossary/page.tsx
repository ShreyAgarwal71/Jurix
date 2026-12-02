"use client";

import { useEffect, useState } from "react";

import { ErrorNotice } from "@/app/components/error-notice";
import { EmptyState, Field, Input, Loading, PageHead, TextLink } from "@/app/components/ui";
import { getGlossary, type GlossaryTerm } from "@/lib/glossary";

// The glossary page (US-01-I, T-138): every term with its plain-language meaning, in the API's
// order, and a search that narrows the list as the reader types. It is public, like the API.

const SEARCH_ID = "glossary-search";

// The id of a term's <dt>, which "See also" links point at: "Statute of limitations" becomes
// "term-statute-of-limitations", "Attorney's fees" becomes "term-attorney-s-fees".
function termAnchor(term: string): string {
  return `term-${term.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
}

// Whether an entry's term or definition holds the typed text, ignoring case. The text is
// already trimmed and in lower case.
function matches(entry: GlossaryTerm, needle: string): boolean {
  return (
    entry.term.toLowerCase().includes(needle) || entry.definition.toLowerCase().includes(needle)
  );
}

export default function GlossaryPage() {
  const [terms, setTerms] = useState<GlossaryTerm[] | null>(null); // null until loaded
  const [error, setError] = useState<unknown>(null);
  const [attempt, setAttempt] = useState(0); // "Try again" counts up, which loads again
  const [query, setQuery] = useState("");

  useEffect(() => {
    let active = true; // a response that arrives after the page has gone is dropped
    getGlossary().then(
      (loaded) => {
        if (active) setTerms(loaded);
      },
      (failure: unknown) => {
        if (active) setError(failure);
      },
    );
    return () => {
      active = false;
    };
  }, [attempt]);

  function retry() {
    setError(null);
    setAttempt((count) => count + 1);
  }

  const needle = query.trim().toLowerCase();
  const shown = terms ? terms.filter((entry) => matches(entry, needle)) : [];

  return (
    <div className="jx-read mx-auto">
      <PageHead
        title="Glossary"
        description="Plain-language meanings of legal terms that appear in Jurix. They are general information, not legal advice."
      />

      {error ? (
        <ErrorNotice error={error} onRetry={retry} />
      ) : terms === null ? (
        <Loading label="Loading the glossary…" />
      ) : terms.length === 0 ? (
        <EmptyState sentence="The glossary has no terms yet." />
      ) : (
        <div className="jx-stack">
          <Field id={SEARCH_ID} label="Search the glossary">
            <Input
              id={SEARCH_ID}
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </Field>

          <p className="jx-xs jx-muted" aria-live="polite">
            Showing {shown.length} of {terms.length} terms
          </p>

          {shown.length === 0 ? (
            <p>No term matches “{query.trim()}”.</p>
          ) : (
            <dl className="jx-stack">
              {shown.map((entry) => (
                <div key={entry.term}>
                  {/* scroll-mt: a "See also" jump lands below the sticky site header. */}
                  <dt id={termAnchor(entry.term)} className="scroll-mt-24">
                    <strong>{entry.term}</strong>
                  </dt>
                  <dd>{entry.definition}</dd>
                  {entry.see_also.length > 0 && (
                    <dd className="jx-xs">
                      See also:{" "}
                      {entry.see_also.map((other, index) => (
                        <span key={other}>
                          {index > 0 && ", "}
                          {/* The search is cleared so that the linked term is on the page. */}
                          <TextLink href={`#${termAnchor(other)}`} onClick={() => setQuery("")}>
                            {other}
                          </TextLink>
                        </span>
                      ))}
                    </dd>
                  )}
                </div>
              ))}
            </dl>
          )}
        </div>
      )}
    </div>
  );
}
