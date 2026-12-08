"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import { CITATION_UNAVAILABLE, copyText, type SourceCitation } from "@/lib/citations";
import { renderMarkdown } from "@/lib/markdown";
import { JURISDICTIONS } from "@/lib/matters";
import { loadMatterExport, type ExportAnswer, type ExportSource, type MatterExport } from "@/lib/matter-export";
import { CopyAllSources } from "../../../components/source-citations";
import { Callout, ErrorMessage, Loading } from "../../../components/ui";

// A matter's export view (US-07-F, T-112): one print-styled page with everything saved in the
// matter, the disclaimer at the top and the bottom, and "Export as PDF", which opens the browser's
// print dialog. Printing waits until every part has loaded, so an export is never incomplete.

type LoadResult = {
  id: string;
  data?: MatterExport;
  error?: unknown;
  notFound?: boolean;
  needsTerms?: boolean;
};

export default function MatterExportPage() {
  const { matterId } = useParams<{ matterId: string }>();
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [result, setResult] = useState<LoadResult | null>(null);
  const [attempt, setAttempt] = useState(0);

  const current = result?.id === matterId ? result : null;

  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;
    let active = true;
    async function load() {
      try {
        const data = await loadMatterExport(await getToken(), matterId);
        if (active) setResult({ id: matterId, data });
      } catch (e) {
        if (!active) return;
        if (e instanceof ApiError && e.status === 404) setResult({ id: matterId, notFound: true });
        else if (e instanceof ApiError && e.code === "terms_acceptance_required")
          setResult({ id: matterId, needsTerms: true });
        else setResult({ id: matterId, error: e });
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [attempt, getToken, isLoaded, isSignedIn, matterId]);

  function retry() {
    setResult(null);
    setAttempt((n) => n + 1);
  }

  const data = current?.data;
  const matterHref = `/matters/${encodeURIComponent(matterId)}`;

  return (
    <article className="jx-stack">
      <div className="jx-spread jx-no-print">
        <Link className="jx-link" href={matterHref}>
          ← Back to the matter
        </Link>
        <div className="jx-actions">
          <CopyAllSources citations={data ? data.citations : null} />
          <button
            type="button"
            className="jx-btn jx-btn-primary"
            disabled={!data}
            onClick={() => window.print()}
          >
            Export as PDF
          </button>
        </div>
      </div>

      <div className="jx-read mx-auto jx-stack">
        <ExportDisclaimer />

        {isLoaded && !isSignedIn && (
          <p className="jx-callout jx-no-print">
            <Link className="jx-link" href="/authentication/sign-in">
              Sign in
            </Link>{" "}
            to export this matter.
          </p>
        )}
        {isSignedIn && !current && <Loading label="Preparing the export…" />}
        {current?.notFound && (
          <section className="jx-card jx-stack-sm">
            <h1>Matter not found</h1>
            <p className="jx-small jx-muted">
              This matter is unavailable or isn&apos;t accessible to your account.
            </p>
          </section>
        )}
        {current?.needsTerms && (
          <p className="jx-callout">
            Accept the <Link className="jx-link" href="/terms">current research terms</Link> to
            export this matter.
          </p>
        )}
        {current?.error !== undefined && (
          <ErrorMessage
            message={`The export couldn't be prepared, so nothing can be printed yet. ${
              current.error instanceof Error ? current.error.message : ""
            }`.trim()}
            reference={
              current.error instanceof ApiError && current.error.code
                ? `${current.error.code}, request ${current.error.requestId ?? "unavailable"}`
                : undefined
            }
            onRetry={retry}
          />
        )}

        {data && <ExportBody data={data} />}

        <ExportDisclaimer />
      </div>
    </article>
  );
}

function ExportDisclaimer() {
  return (
    <Callout tone="brass" title="Research, not legal advice.">
      <p>
        This export summarizes legal research. It is not legal advice and does not create an
        attorney–client relationship.
      </p>
    </Callout>
  );
}

function ExportBody({ data }: { data: MatterExport }) {
  const { matter } = data;
  return (
    <>
      <header className="jx-stack-sm border-b-2 border-(--jx-ink) pb-4">
        <h1 className="wrap-break-word">{matter.name}</h1>
        <dl className="jx-dl">
          <dt>Exported</dt>
          <dd>{new Date().toLocaleDateString(undefined, { dateStyle: "medium" })}</dd>
          <dt>Jurisdiction</dt>
          <dd>{matter.jurisdiction ? JURISDICTIONS[matter.jurisdiction] : "None"}</dd>
          <dt>Status</dt>
          <dd>{matter.status === "open" ? "Open" : "Archived"}</dd>
          <dt>Tags</dt>
          <dd>{matter.tags.length > 0 ? matter.tags.join(", ") : "None"}</dd>
          <dt>Description</dt>
          <dd className="whitespace-pre-wrap wrap-break-word">{matter.description || "None"}</dd>
        </dl>
      </header>

      <ExportSection title="Saved answers" empty="No saved answers.">
        {data.answers.map((answer) => (
          <SavedAnswerExport key={answer.item.id} answer={answer} />
        ))}
      </ExportSection>

      <ExportSection title="Statutes" empty="No saved statutes.">
        {data.statutes.length > 0 && <SourceList sources={data.statutes} />}
      </ExportSection>

      <ExportSection title="Cases" empty="No saved cases.">
        {data.cases.length > 0 && <SourceList sources={data.cases} />}
      </ExportSection>

      <ExportSection title="Documents" empty="No saved documents.">
        {data.documents.length > 0 && (
          <ul className="jx-stack-sm">
            {data.documents.map(({ item, document }) => (
              <li key={item.id}>
                <span className="font-semibold wrap-break-word">{document.title}</span>
                <span className="jx-xs jx-muted block">
                  {document.format.toUpperCase()} · {document.clause_count} clauses · added{" "}
                  {new Date(item.added_at).toLocaleDateString()}
                </span>
              </li>
            ))}
          </ul>
        )}
      </ExportSection>

      <ExportSection title="Notes" empty="No notes.">
        {data.notes.map((note) => (
          <div key={note.id} className="jx-stack-sm">
            <p className="jx-xs jx-muted">
              {new Date(note.updated_at).toLocaleDateString(undefined, { dateStyle: "medium" })}
            </p>
            {/* Notes are written in Markdown and shown as on the matter page. */}
            <div className="jx-stack-sm">{renderMarkdown(note.body)}</div>
          </div>
        ))}
      </ExportSection>
    </>
  );
}

function ExportSection({
  title,
  empty,
  children,
}: {
  title: string;
  empty: string;
  children: React.ReactNode;
}) {
  const id = `export-${title.toLowerCase().replace(/\W+/g, "-")}`;
  const has = Array.isArray(children) ? children.length > 0 : Boolean(children);
  return (
    <section aria-labelledby={id} className="jx-stack-sm">
      <h2 id={id}>{title}</h2>
      {has ? children : <p className="jx-small jx-muted">{empty}</p>}
    </section>
  );
}

function SavedAnswerExport({ answer }: { answer: ExportAnswer }) {
  const { item } = answer;
  return (
    <div className="jx-stack-sm">
      <h3 className="wrap-break-word">{item.title}</h3>
      {answer.answer.status === "answered" ? (
        <p>
          {answer.answer.sentences.map((sentence) => (
            <span key={sentence.sentence_id}>
              {sentence.text}
              {sentence.citations.map((cited) => ` [${cited.citation_number}]`).join("")}{" "}
            </span>
          ))}
        </p>
      ) : (
        <p className="jx-small">
          {answer.answer.message ?? "Jurix couldn't write a validated answer from these sources."}
        </p>
      )}
      {answer.sources.length > 0 && (
        <ol className="jx-stack-sm pl-5 list-decimal jx-small">
          {answer.sources.map((source) => (
            <li key={source.number} value={source.number}>
              <CitationText citation={source.citation} /> · {source.title}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function SourceList({ sources }: { sources: ExportSource[] }) {
  return (
    <ol className="jx-stack-sm pl-5 list-decimal">
      {sources.map(({ item, source, citation }) => (
        <li key={item.id}>
          <CitationText citation={citation} />
          <span className="jx-xs jx-muted block">
            {source.title}
            {source.corpus?.current_through ? ` · Current through ${source.corpus.current_through}` : ""}
          </span>
        </li>
      ))}
    </ol>
  );
}

function CitationText({ citation }: { citation: SourceCitation }) {
  return (
    <>
      <span className="wrap-break-word">{copyText(citation)}</span>
      {citation.bluebook === null && !citation.unread && (
        <span className="jx-xs jx-muted"> ({CITATION_UNAVAILABLE})</span>
      )}
    </>
  );
}
