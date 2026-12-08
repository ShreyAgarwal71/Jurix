"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { AddToMatterButton } from "../../components/add-to-matter-button";
import { Loading } from "../../components/ui";
import { DisclaimerBanner } from "../../components/disclaimer-banner";
import { ApiError } from "@/lib/api";
import { getDocument, type DocumentDetail } from "@/lib/documents";
import { DocumentActions } from "../document-actions";
import { DocumentStageView } from "../document-stage";
import { ClauseList, NOT_STARTED } from "./explanations";

import { ErrorNotice, ErrorReference } from "../../components/error-notice";

type LoadResult = {
  id: string;
  document?: DocumentDetail;
  error?: Error;
  needsTerms?: boolean;
  notFound?: boolean;
};

export default function DocumentPage() {
  const { documentId } = useParams<{ documentId: string }>();
  const router = useRouter();
  const { getToken, isLoaded, isSignedIn } = useAuth();

  const [result, setResult] = useState<LoadResult | null>(null);
  const [retry, setRetry] = useState(0);

  const current = result?.id === documentId ? result : null;
  const document = current?.document;
  const progress = document?.explanation_progress ?? NOT_STARTED;

  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;

    let active = true;

    async function load() {
      try {
        const document = await getDocument(await getToken(), documentId);

        if (active) {
          setResult({ id: documentId, document });
        }
      } catch (error) {
        if (!active) return;

        if (error instanceof ApiError && error.status === 404) {
          setResult({
            id: documentId,
            notFound: true,
            error,
          });
        } else if (
          error instanceof ApiError &&
          error.code === "terms_acceptance_required"
        ) {
          setResult({
            id: documentId,
            needsTerms: true,
            error,
          });
        } else {
          setResult({
            id: documentId,
            error:
              error instanceof Error
                ? error
                : new Error(
                    "This document could not be loaded. Return to your documents list.",
                  ),
          });
        }
      }
    }

    load();

    return () => {
      active = false;
    };
  }, [documentId, getToken, isLoaded, isSignedIn, retry]);

  function retryLoading() {
    setResult(null);
    setRetry((previous) => previous + 1);
  }

  // Re-fetches the document while it stays on screen, after an explanation job ends
  // (retryLoading, which clears the view first, stays for "Try again"). useCallback keeps
  // it the same function on every render, since the explanations' polling depends on it.
  const refreshDocument = useCallback(
    () => setRetry((previous) => previous + 1),
    [],
  );

  const updateStage = useCallback((updated: DocumentDetail) => {
    setResult({ id: updated.document_id, document: updated });
  }, []);

  return (
    <div className="jx-stack">
      <nav aria-label="Breadcrumb" className="jx-breadcrumb mb-0">
        <span aria-hidden="true">← </span>
        <Link href="/documents">Back to documents</Link>
      </nav>

      <DisclaimerBanner />

      {!current && <Loading label="Loading your document…" />}

      {current?.notFound && (
        <section className="jx-card jx-stack-sm">
          <h1>Document not found</h1>
          <p className="jx-small jx-muted">
            This document is unavailable or isn’t accessible to your account.
          </p>
          <Link href="/documents" className="jx-btn jx-btn-primary self-start">
            Your documents
          </Link>
          <ErrorReference error={current.error} />
        </section>
      )}

      {current?.needsTerms && (
        <p className="jx-callout">
          Accept the{" "}
          <Link href="/terms" className="jx-link">
            current research terms
          </Link>{" "}
          to access this document.
        </p>
      )}

      {/* The not-found card already says it; its reference line sits in the card. */}
      {!current?.notFound && (
        <ErrorNotice error={current?.error} onRetry={retryLoading} />
      )}

      {document && isSignedIn && (
        <>
          <header className="jx-doc-bar">
            <div className="jx-doc-bar-main">
              <div className="jx-doc-chip">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                  <polyline points="14 2 14 8 20 8" />
                </svg>
                <h1>{document.title}</h1>
              </div>
              <p className="jx-doc-stats">
                {document.format.toUpperCase()}
                {" · "}
                {document.character_count.toLocaleString()} characters
                {" · "}
                {document.clause_count} clauses
                {" · "}
                {new Date(document.created_at).toLocaleDateString()}
              </p>
            </div>
            <AddToMatterButton
              itemType="document"
              itemId={document.document_id}
            />
          </header>

          <div className="jx-doc-tools">
            <DocumentStageView document={document} onChanged={updateStage} />
            <DocumentActions document={document} onRenamed={updateStage} onDeleted={() => router.push("/documents")} />
          </div>

          <ClauseList
            key={document.document_id}
            document={document}
            progress={progress}
            onChanged={refreshDocument}
          />
        </>
      )}
    </div>
  );
}
