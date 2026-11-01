"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { DisclaimerBanner } from "../../components/disclaimer-banner";
import { ApiError } from "@/lib/api";
import { getDocument, type DocumentDetail } from "@/lib/documents";
import { ClauseList, NOT_STARTED } from "./explanations";

type LoadResult = {
  id: string;
  document?: DocumentDetail;
  error?: string;
  needsTerms?: boolean;
  notFound?: boolean;
};

export default function DocumentPage() {
  const { documentId } = useParams<{ documentId: string }>();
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
          });
        } else if (
          error instanceof ApiError &&
          error.code === "terms_acceptance_required"
        ) {
          setResult({
            id: documentId,
            needsTerms: true,
          });
        } else {
          setResult({
            id: documentId,
            error:
              error instanceof Error
                ? error.message
                : "Unable to load this document.",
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

  return (
    <main className="mx-auto w-full max-w-4xl space-y-6 px-6 py-10">
      <Link href="/documents" className="font-semibold underline">
        Back to documents
      </Link>

      <DisclaimerBanner />

      {!current && <p role="status">Loading your document…</p>}

      {current?.notFound && (
        <div className="space-y-2">
          <h1 className="text-3xl font-bold">Document not found</h1>
          <p>
            This document is unavailable or isn’t accessible to your account.
          </p>
        </div>
      )}

      {current?.needsTerms && (
        <p>
          Accept the{" "}
          <Link href="/terms" className="underline">
            current research terms
          </Link>{" "}
          to access this document.
        </p>
      )}

      {current?.error && (
        <div className="space-y-2">
          <p role="alert" className="text-red-700 dark:text-red-300">
            {current.error}
          </p>
          <button
            type="button"
            onClick={retryLoading}
            className="rounded-lg border px-4 py-2"
          >
            Try again
          </button>
        </div>
      )}

      {document && isSignedIn && (
        <>
          <h1 className="break-words text-3xl font-bold">{document.title}</h1>

          <p className="text-sm">
            {document.format.toUpperCase()}
            {" · "}
            {document.character_count.toLocaleString()} characters
            {" · "}
            {document.clause_count} clauses
            {" · "}
            {new Date(document.created_at).toLocaleDateString()}
          </p>

          <ClauseList
            document={document}
            progress={progress}
            onChanged={refreshDocument}
          />

          <section aria-labelledby="document-text" className="space-y-3">
            <h2 id="document-text" className="text-xl font-semibold">
              Extracted text
            </h2>
            <div className="whitespace-pre-wrap break-words rounded-lg border p-4">
              {document.text}
            </div>
          </section>
        </>
      )}
    </main>
  );
}
