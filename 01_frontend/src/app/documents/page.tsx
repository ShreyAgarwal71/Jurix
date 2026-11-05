"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";

import { DisclaimerBanner } from "../components/disclaimer-banner";
import { ApiError } from "@/lib/api";
import { getDocuments, type DocumentList } from "@/lib/documents";
import { DocumentPasteForm } from "./document-paste-form";
import { DocumentUploadForm } from "./document-upload-form";

export default function DocumentsPage() {
  const { getToken, isLoaded, isSignedIn } = useAuth();

  const [page, setPage] = useState<DocumentList | null>(null);
  const [error, setError] = useState("");
  const [needsTerms, setNeedsTerms] = useState(false);
  const [retry, setRetry] = useState(0);
  const [loadingMore, setLoadingMore] = useState(false);
  const [moreError, setMoreError] = useState("");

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
              ? error.message
              : "Unable to load your documents.",
          );
        }
      }
    }

    load();

    return () => {
      active = false;
    };
  }, [getToken, isLoaded, isSignedIn, retry]);

  function retryLoading() {
    setError("");
    setMoreError("");
    setNeedsTerms(false);
    setRetry((previous) => previous + 1);
  }

  async function loadMore() {
    const cursor = page?.next_cursor;

    if (!cursor || loadingMore) return;

    setLoadingMore(true);
    setMoreError("");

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
          ? error.message
          : "Unable to load more documents.",
      );
    } finally {
      setLoadingMore(false);
    }
  }

  return (
    <main className="mx-auto w-full max-w-4xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold">Documents</h1>

      <DisclaimerBanner />

      <p>
        Upload a PDF, DOCX, or TXT file up to 20 MB, or paste up to 100,000
        characters.
      </p>

      {isLoaded && isSignedIn && !needsTerms && (
        <div className="space-y-8">
          <DocumentUploadForm onSaved={retryLoading} />
          <DocumentPasteForm onSaved={retryLoading} />
        </div>
      )}

      {needsTerms && (
        <p>
          Accept the{" "}
          <Link href="/terms" className="underline">
            current research terms
          </Link>{" "}
          to access your documents.
        </p>
      )}

      {error && (
        <div className="space-y-2">
          <p role="alert" className="text-red-700 dark:text-red-300">
            {error}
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

      {!page && !error && !needsTerms && (
        <p role="status">Loading your documents…</p>
      )}

      {page && (
        <section aria-labelledby="saved-documents" className="space-y-4">
          <h2 id="saved-documents" className="text-xl font-semibold">
            Your documents
          </h2>

          {page.documents.length === 0 ? (
            <div className="space-y-3 rounded-lg border p-4">
              <p>
                You haven’t uploaded or pasted any documents yet, so start with a
                contract or lease to see its clauses explained in plain language.
              </p>
              <button
                type="button"
                onClick={() => document.getElementById("document-file")?.focus()}
                className="rounded-lg bg-blue-700 px-5 py-3 font-semibold text-white"
              >
                Upload a document
              </button>
            </div>
          ) : (
            <ul className="space-y-3">
              {page.documents.map((document) => (
                <li
                  key={document.document_id}
                  className="space-y-2 rounded-lg border p-4"
                >
                  <h3 className="font-semibold">{document.title}</h3>

                  <p className="text-sm">
                    {document.format.toUpperCase()}
                    {" · "}
                    {document.size_bytes !== null
                      ? `${(document.size_bytes / 1_000_000).toFixed(2)} MB`
                      : `${document.character_count.toLocaleString()} characters`}
                    {" · "}
                    {document.clause_count} clauses
                    {" · "}
                    {new Date(document.created_at).toLocaleDateString()}
                  </p>

                  <Link
                    href={`/documents/${encodeURIComponent(document.document_id)}`}
                    className="inline-block font-semibold underline"
                    aria-label={`Open ${document.title}`}
                  >
                    Open
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {moreError && (
            <p role="alert" className="text-red-700 dark:text-red-300">
              {moreError}
            </p>
          )}

          {page.next_cursor && (
            <button
              type="button"
              onClick={loadMore}
              disabled={loadingMore}
              className="rounded-lg border px-4 py-2 font-semibold disabled:opacity-50"
            >
              {loadingMore ? "Loading more…" : "Load more"}
            </button>
          )}
        </section>
      )}
    </main>
  );
}
