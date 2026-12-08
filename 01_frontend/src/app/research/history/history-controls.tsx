"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useRef, useState } from "react";
import { apiRequest } from "@/lib/api";
import type { HistoryEntry } from "@/lib/research-history";
import { ErrorNotice } from "../../components/error-notice";
import { Dialog } from "../../components/ui";

type Counts = {
  deleted_count: number;
  kept_saved_count: number;
};

function counts(value: unknown): Counts {
  const result = value as Partial<Counts> | null;

  if (
    !result ||
    !Number.isSafeInteger(result.deleted_count) ||
    !Number.isSafeInteger(result.kept_saved_count) ||
    result.deleted_count! < 0 ||
    result.kept_saved_count! < 0
  ) {
    throw new Error(
      "The history counts could not be read. Close this dialog and try again.",
    );
  }

  return result as Counts;
}

function failure(value: unknown): Error {
  return value instanceof Error
    ? value
    : new Error("Your history could not be deleted. Try again.");
}

export function HistoryControls({
  query,
  disabled = false,
  onDeleted,
}: {
  query?: HistoryEntry;
  disabled?: boolean;
  onDeleted: (message: string) => void;
}) {
  const { getToken } = useAuth();
  const [open, setOpen] = useState(false);
  const [preview, setPreview] = useState<Counts | null>(null);
  const [previewAttempt, setPreviewAttempt] = useState(0);
  const [error, setError] = useState<Error | null>(null);
  const [saving, setSaving] = useState(false);
  const mounted = useRef(false);
  const working = useRef(false);

  useEffect(() => {
    mounted.current = true;

    return () => {
      mounted.current = false;
    };
  }, []);

  useEffect(() => {
    if (!open || query) return;

    let active = true;

    async function load() {
      try {
        const token = await getToken();

        if (!active) return;

        const value = await apiRequest(
          "/research/queries/deletion-preview",
          token,
          { cache: "no-store" },
        );

        if (active) setPreview(counts(value));
      } catch (value) {
        if (active) setError(failure(value));
      }
    }

    void load();

    return () => {
      active = false;
    };
  }, [open, query, getToken, previewAttempt]);

  function show() {
    if (working.current || disabled) return;

    setError(null);
    setPreview(null);
    setOpen(true);
  }

  function close() {
    // A running deletion cannot be cancelled, so the dialog stays until it ends.
    if (working.current) return;

    setOpen(false);
  }

  async function remove() {
    if (
      working.current ||
      disabled ||
      (!query && (!preview || preview.deleted_count === 0))
    ) {
      return;
    }

    working.current = true;
    setSaving(true);
    setError(null);

    try {
      const token = await getToken();

      if (!mounted.current) return;

      const result = await apiRequest(
        query
          ? `/research/queries/${encodeURIComponent(query.query_id)}`
          : "/research/queries",
        token,
        { method: "DELETE" },
      );

      if (!mounted.current) return;

      let message = "Research request deleted.";

      if (!query) {
        const actual = counts(result);
        message =
          `${actual.deleted_count} research request(s) deleted. ` +
          `${actual.kept_saved_count} saved request(s) kept.`;
      }

      setOpen(false);
      onDeleted(message);
    } catch (value) {
      if (mounted.current) setError(failure(value));
    } finally {
      working.current = false;

      if (mounted.current) setSaving(false);
    }
  }

  return (
    <>
      <button
        type="button"
        className="jx-btn jx-btn-sm jx-btn-danger"
        disabled={disabled || saving}
        onClick={show}
        aria-label={
          query
            ? `Delete: ${query.description_first_line}`
            : "Clear all history"
        }
      >
        {query ? "Delete" : "Clear all history"}
      </button>

      {!open && <ErrorNotice error={error} />}

      {open && (
        <Dialog
          open={open}
          onClose={close}
          title={query ? "Delete this research request?" : "Clear all history?"}
          actions={
            <>
              <button
                type="button"
                className="jx-btn"
                disabled={saving}
                onClick={close}
              >
                Cancel
              </button>

              <button
                type="button"
                className="jx-btn jx-btn-danger jx-btn-solid"
                disabled={
                  disabled ||
                  saving ||
                  (!query && (!preview || preview.deleted_count === 0))
                }
                onClick={() => void remove()}
              >
                {saving
                  ? "Deleting…"
                  : query
                    ? "Delete research request"
                    : `Delete ${preview?.deleted_count ?? 0} request(s)`}
              </button>
            </>
          }
        >
          {query ? (
            <>
              <p>{query.description_first_line}</p>
              <p>
                This permanently deletes the request, its facts, search results
                and answers.
              </p>

              {query.saved_in_matters.length > 0 && (
                <p>
                  This request is saved in a matter. Its saved answers and
                  origin links will also be removed; the matters themselves are
                  kept.
                </p>
              )}
            </>
          ) : preview ? (
            <>
              <p>
                {preview.deleted_count} research request(s), with their facts,
                search results and answers, will be permanently deleted.
              </p>

              <p>
                {preview.kept_saved_count} request(s) saved in matters will be
                kept. A request is saved if a matter links to it or contains one
                of its answers.
              </p>

              <p>
                Counts are checked again when you confirm, so requests saved
                since this preview are kept.
              </p>

              {preview.deleted_count === 0 && (
                <p>There are no unsaved requests to delete.</p>
              )}
            </>
          ) : !error ? (
            <p role="status">Checking all your history…</p>
          ) : null}

          <ErrorNotice
            error={error}
            onRetry={
              !query && !preview
                ? () => {
                    setError(null);
                    setPreviewAttempt((value) => value + 1);
                  }
                : undefined
            }
          />
        </Dialog>
      )}
    </>
  );
}
