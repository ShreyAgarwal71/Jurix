"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useRef, useState } from "react";
import { ApiError } from "@/lib/api";
import {
  clearPrivateBrowserState,
  deleteAccount,
  deletionPreview,
  DELETED_MESSAGE,
  DELETION_FAILED,
  DELETION_NOTICE,
  DELETION_PENDING,
  DELETION_UNCONFIRMED,
  type DeletionPreview,
} from "@/lib/account-deletion";

export function DeleteAccount() {
  const { getToken, signOut } = useAuth();
  const dialog = useRef<HTMLDialogElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const inFlight = useRef(false);
  const [opened, setOpened] = useState(false);
  const [preview, setPreview] = useState<DeletionPreview | null>(null);
  const [confirmation, setConfirmation] = useState("");
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [deleted, setDeleted] = useState(false);

  useEffect(() => {
    if (!opened) return;
    const modal = dialog.current;
    modal?.showModal();
    return () => {
      modal?.close();
    };
  }, [opened]);

  async function open() {
    setOpened(true);
    setConfirmation("");
    setPreview(null);
    setError("");
    setPending(false);
    setLoading(true);
    try {
      setPreview(await deletionPreview(await getToken()));
    } catch (failure) {
      if (
        failure instanceof ApiError &&
        failure.code === "account_deletion_pending"
      ) {
        setPending(true);
        setError(DELETION_PENDING);
      } else
        setError(
          "Unable to load the deletion preview. Close this dialog and try again.",
        );
    } finally {
      setLoading(false);
    }
  }

  function close() {
    if (inFlight.current || pending || deleted) return;
    dialog.current?.close();
    setOpened(false);
    trigger.current?.focus();
  }

  async function finishSignOut() {
    try {
      await clearPrivateBrowserState();
      // Nonprivate, one-time notice. No identity, content, or tokens are stored.
      sessionStorage.setItem(DELETION_NOTICE, "true");
      await signOut({ redirectUrl: "/?account_deleted=1" });
    } catch {
      setError(
        "Your account was deleted. Sign-out did not finish. Select Sign out to try again.",
      );
    }
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (
      confirmation !== "DELETE" ||
      (!preview && !pending) ||
      inFlight.current ||
      deleted
    )
      return;
    inFlight.current = true;
    setBusy(true);
    setError("");
    try {
      await deleteAccount(await getToken());
      setDeleted(true);
      setPending(false);
    } catch (failure) {
      if (
        failure instanceof ApiError &&
        failure.code === "account_deletion_failed"
      ) {
        setError(DELETION_FAILED);
      } else {
        // A lost response or server restart may occur AFTER Clerk deleted the
        // account. Never falsely promise a rollback for an ambiguous outcome.
        setPending(true);
        setError(
          failure instanceof ApiError &&
            failure.code === "account_deletion_pending"
            ? DELETION_PENDING
            : DELETION_UNCONFIRMED,
        );
      }
      return;
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
    await finishSignOut();
  }

  return (
    <section
      aria-labelledby="delete-account-heading"
      className="space-y-3 border-t pt-6"
    >
      <h2 id="delete-account-heading" className="text-xl font-semibold">
        Delete account
      </h2>
      <p>Permanently remove your account and its private data.</p>
      <button
        ref={trigger}
        type="button"
        onClick={open}
        className="rounded-lg border border-red-700 px-5 py-3 font-semibold text-red-700 dark:text-red-300"
      >
        Delete my account
      </button>
      {opened && (
        <dialog
          ref={dialog}
          aria-labelledby="deletion-title"
          aria-describedby="deletion-description"
          onCancel={(event) => {
            event.preventDefault();
            close();
          }}
          className="m-auto max-h-[90vh] w-full max-w-lg overflow-auto rounded-lg border bg-background p-6 text-foreground backdrop:bg-black/50"
        >
          <form onSubmit={submit} className="space-y-4">
            <h2 id="deletion-title" className="text-xl font-bold">
              Delete my account
            </h2>
            <p id="deletion-description">
              This permanently removes the account itself and the data listed
              below. This cannot be undone.
            </p>
            {loading && <p role="status">Loading deletion preview…</p>}
            {preview && (
              <dl className="grid grid-cols-2 gap-2">
                <dt>Matters</dt>
                <dd>{preview.counts.matters}</dd>
                <dt>Notes</dt>
                <dd>{preview.counts.notes}</dd>
                <dt>Documents</dt>
                <dd>{preview.counts.documents}</dd>
                <dt>Research requests</dt>
                <dd>{preview.counts.research_requests}</dd>
                <dt>Answers</dt>
                <dd>{preview.counts.answers}</dd>
                <dt>Account</dt>
                <dd>1</dd>
              </dl>
            )}
            {!deleted && (
              <>
                <label
                  htmlFor="deletion-confirmation"
                  className="block font-semibold"
                >
                  Type DELETE to confirm
                </label>
                <input
                  id="deletion-confirmation"
                  autoComplete="off"
                  spellCheck={false}
                  value={confirmation}
                  onChange={(event) => setConfirmation(event.target.value)}
                  disabled={busy}
                  className="w-full rounded border p-3"
                />
                <p className="text-sm">
                  Counts are a preview. Confirmation removes your current data,
                  including anything added since the preview.
                </p>
              </>
            )}
            {error && <p role="alert">{error}</p>}
            {deleted ? (
              <>
                <p role="status">{DELETED_MESSAGE}</p>
                <button
                  type="button"
                  onClick={finishSignOut}
                  className="rounded border px-4 py-3"
                >
                  Sign out
                </button>
              </>
            ) : (
              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={close}
                  disabled={busy || pending}
                  className="rounded border px-4 py-3 disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  disabled={
                    loading ||
                    (!preview && !pending) ||
                    confirmation !== "DELETE" ||
                    busy
                  }
                  className="rounded bg-red-700 px-4 py-3 text-white disabled:opacity-50"
                >
                  {busy
                    ? "Deleting…"
                    : pending
                      ? "Check deletion again"
                      : "Delete my account"}
                </button>
              </div>
            )}
            <p className="text-sm">Research, not legal advice.</p>
          </form>
        </dialog>
      )}
    </section>
  );
}
