"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ErrorNotice } from "../components/error-notice";
import { DisclaimerBanner } from "../components/disclaimer-banner";
import { ApiError } from "@/lib/api";
import { getDocuments, type DocumentDetail, type DocumentList } from "@/lib/documents";
import { DocumentActions } from "./document-actions";
import { DocumentStageView } from "./document-stage";
import { DocumentPasteForm } from "./document-paste-form";
import { DocumentUploadForm } from "./document-upload-form";
import { Loading, PageHead } from "../components/ui";

export default function DocumentsPage() {
  const { getToken, isLoaded, isSignedIn } = useAuth();

  const [page, setPage] = useState<DocumentList | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [needsTerms, setNeedsTerms] = useState(false);
  const [retry, setRetry] = useState(0);
  const [loadingMore, setLoadingMore] = useState(false);
  const [moreError, setMoreError] = useState<Error | null>(null);

  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;

    let active = true;

    async function load() {
      try {
        const result = await getDocuments(await getToken());

        if (active) {
          setPage(result);
        }
      } catch (error) {
        if (!active) return;

        if (
          error instanceof ApiError &&
          error.code === "terms_acceptance_required"
        ) {
          setNeedsTerms(true);
        } else {
          setError(
            error instanceof Error
              ? error
              : new Error("Your documents could not be loaded. Reload the page."),
          );
        }
      }
    }

    load();

    return () => {
      active = false;
    };
  }, [getToken, isLoaded, isSignedIn, retry]);

  const updateStage = useCallback((updated: DocumentDetail) => {
    setPage(current => current ? {
      ...current,
      documents: current.documents.map(item => item.document_id === updated.document_id
        ? { ...item, stage: updated.stage } : item),
    } : current);
  }, []);

  function documentRenamed(updated: DocumentDetail) {
    setPage(current => current ? {
      ...current,
      documents: current.documents.map(item => item.document_id === updated.document_id
        ? { ...item, title: updated.title, updated_at: updated.updated_at, stage: updated.stage }
        : item),
    } : current);
  }

  function documentDeleted(documentId: string) {
    const reload = page?.next_cursor === documentId && page.documents.length === 1;
    setPage(current => {
      if (!current) return current;
      const remaining = current.documents.filter(item => item.document_id !== documentId);
      return {
        ...current,
        documents: remaining,
        next_cursor: current.next_cursor === documentId
          ? remaining.at(-1)?.document_id ?? null
          : current.next_cursor,
      };
    });
    if (reload) retryLoading();
  }

  function retryLoading() {
    setError(null);
    setMoreError(null);
    setNeedsTerms(false);
    setRetry((previous) => previous + 1);
  }

  async function loadMore() {
    const cursor = page?.next_cursor;

    if (!cursor || loadingMore) return;

    setLoadingMore(true);
    setMoreError(null);

    try {
      const token = await getToken();

      if (!token) {
        throw new Error("Sign in again to load more documents.");
      }

      const nextPage = await getDocuments(token, cursor);

      setPage((current) => {
        if (!current || current.next_cursor !== cursor) {
          return current;
        }

        const existingIds = new Set(
          current.documents.map((document) => document.document_id),
        );

        return {
          ...nextPage,
          documents: [
            ...current.documents,
            ...nextPage.documents.filter(
              (document) => !existingIds.has(document.document_id),
            ),
          ],
        };
      });
    } catch (error) {
      setMoreError(
        error instanceof Error
          ? error
          : new Error("More documents could not be loaded. Reload the list."),
      );
    } finally {
      setLoadingMore(false);
    }
  }

  return (
    <>
      <PageHead
        title="Documents"
        description="Upload or paste a lease, terms of service or offer letter. Jurix splits it into numbered clauses and explains each one in plain language."
      />
      <div className="jx-stack">

        <DisclaimerBanner />

        <p className="jx-small jx-muted">
          Upload a PDF, DOCX, or TXT file up to 20 MB, or paste up to 100,000
          characters.
        </p>

        {isLoaded && isSignedIn && !needsTerms && (
          <div className="jx-grid jx-grid-2 items-start">
            <DocumentUploadForm onSaved={retryLoading} />
            <DocumentPasteForm onSaved={retryLoading} />
          </div>
        )}

        {needsTerms && (
          <p>
            Accept the{" "}
            <Link href="/terms" className="jx-link">
              current research terms
            </Link>{" "}
            to access your documents.
          </p>
        )}

        <ErrorNotice error={error} onRetry={retryLoading} />

        {!page && !error && !needsTerms && (
          <Loading label="Loading your documents…" />
        )}

        {page && (
          <section aria-labelledby="saved-documents" className="jx-stack">
            <div className="jx-section-head">
              <h2 id="saved-documents" className="jx-section-title">
                Your documents
              </h2>
            </div>

            {page.documents.length === 0 ? (
              <div className="jx-empty">
                <p>
                  You haven’t uploaded or pasted any documents yet, so start with a
                  contract or lease to see its clauses explained in plain language.
                </p>
                <button
                  type="button"
                  onClick={() => document.getElementById("document-file")?.focus()}
                  className="jx-btn jx-btn-primary"
                >
                  Upload a document
                </button>
              </div>
            ) : (
              <ul className="jx-doc-grid">
                {page.documents.map((document) => (
                  <li key={document.document_id} className="jx-doc-card">
                    <div className="jx-doc-card-head">
                      <h3 className="jx-doc-card-title">{document.title}</h3>
                      <span className="jx-result-tag">{document.format.toUpperCase()}</span>
                    </div>
                    <p className="jx-doc-card-desc">
                      {document.size_bytes !== null
                        ? `${(document.size_bytes / 1_000_000).toFixed(2)} MB`
                        : `${document.character_count.toLocaleString()} characters`}
                      {" · "}
                      {document.clause_count} {document.clause_count === 1 ? "clause" : "clauses"}
                      {" · "}
                      {new Date(document.created_at).toLocaleDateString()}
                    </p>
                    <DocumentStageView document={document} onChanged={updateStage} />
                    <div className="jx-doc-card-meta">
                      <DocumentActions document={document} onRenamed={documentRenamed} onDeleted={documentDeleted} />
                      <Link
                        href={`/documents/${encodeURIComponent(document.document_id)}`}
                        className="jx-card-open"
                        aria-label={`Open ${document.title}`}
                      />
                    </div>
                  </li>
                ))}
              </ul>
            )}
            <ErrorNotice
              error={moreError}
              onRetry={loadMore}
              retrying={loadingMore}
            />

            {page.next_cursor && !moreError && (
              <button
                type="button"
                onClick={loadMore}
                disabled={loadingMore}
                className="jx-btn"
              >
                {loadingMore ? "Loading more…" : "Load more"}
              </button>
            )}
          </section>
        )}
      </div>
    </>
  );
}
