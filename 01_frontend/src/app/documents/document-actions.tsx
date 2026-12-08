"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { ErrorNotice } from "../components/error-notice";
import { focusPageContent } from "../components/ui/dialog";
import {
  deleteDocument, renameDocument, type DocumentDetail, type DocumentSummary,
} from "@/lib/documents";

type Props = {
  document: DocumentSummary;
  onRenamed: (document: DocumentDetail) => void;
  onDeleted: (documentId: string) => void;
};

export function DocumentActions({ document, onRenamed, onDeleted }: Props) {
  const { getToken } = useAuth();
  const id = useId();
  const form = useRef<HTMLFormElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const deleteTrigger = useRef<HTMLButtonElement>(null);
  const inFlight = useRef(false);
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(document.title);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [renameError, setRenameError] = useState<Error | string | null>(null);
  const [deleteError, setDeleteError] = useState<Error | null>(null);
  const processing = document.stage?.name === "explaining" || document.stage?.name === "labelling";

  useEffect(() => {
    if (!confirming) return;
    const modal = dialog.current;
    modal?.showModal();
    return () => modal?.close();
  }, [confirming]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    const trimmed = title.trim();
    if (!trimmed) { setRenameError("Title is required."); return; }
    if (Array.from(trimmed).length > 120) { setRenameError("Title must be at most 120 characters."); return; }
    if (trimmed.includes("\0")) { setRenameError("Title must not contain null characters."); return; }
    inFlight.current = true;
    setBusy(true);
    setRenameError(null);
    try {
      const updated = await renameDocument(await getToken(), document.document_id, trimmed);
      onRenamed(updated);
      setEditing(false);
    } catch (failure) {
      setRenameError(failure instanceof Error ? failure : new Error("The title could not be saved. Reopen the document."));
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  function closeDelete() {
    if (inFlight.current) return;
    dialog.current?.close();
    setConfirming(false);
    setDeleteError(null);
    deleteTrigger.current?.focus();
  }

  async function remove() {
    if (!confirming || processing || inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setDeleteError(null);
    try {
      await deleteDocument(await getToken(), document.document_id);
      // The card (or the page) goes away with the Delete button, so the page's content takes the
      // focus. The dialog closes first: the page under an open modal dialog cannot take it.
      dialog.current?.close();
      focusPageContent();
      setConfirming(false);
      onDeleted(document.document_id);
    } catch (failure) {
      setDeleteError(failure instanceof Error ? failure : new Error("The document could not be deleted. Close this dialog and reopen the document."));
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  return (
    <div className="jx-stack-sm">
      {editing ? (
        <form ref={form} onSubmit={save} noValidate className="jx-stack-sm">
          <label htmlFor={`${id}-title`} className="jx-label">Title</label>
          <input id={`${id}-title`} className="jx-input" value={title}
            onChange={event => setTitle(event.target.value)} disabled={busy}
            aria-describedby={`${id}-limit`} />
          <p id={`${id}-limit`} className="jx-hint">Maximum 120 characters.</p>
          <ErrorNotice error={renameError} onRetry={() => form.current?.requestSubmit()} retrying={busy} />
          <div className="jx-actions">
            <button type="submit" className="jx-btn jx-btn-primary" disabled={busy}>{busy ? "Saving…" : "Save title"}</button>
            <button type="button" className="jx-btn" disabled={busy} onClick={() => { setEditing(false); setRenameError(null); }}>Cancel</button>
          </div>
        </form>
      ) : (
        <div className="jx-actions">
          <button type="button" className="jx-btn jx-btn-sm" aria-label={`Rename ${document.title}`}
            disabled={busy || confirming} onClick={() => { setTitle(document.title); setRenameError(null); setEditing(true); }}>Rename</button>
          {/* Not disabled while its dialog is open (the modal dialog blocks the page under it),
              so the focus can come back to it after Cancel or Escape. */}
          <button ref={deleteTrigger} type="button" className="jx-btn jx-btn-sm jx-btn-danger"
            aria-label={`Delete ${document.title}`} disabled={busy || processing}
            onClick={() => { setDeleteError(null); setConfirming(true); }}>Delete</button>
        </div>
      )}
      {processing && <p className="jx-hint">Wait for document processing to finish before deleting.</p>}
      {confirming && (
        <dialog ref={dialog} className="jx-dialog" aria-labelledby={`${id}-delete-title`}
          onCancel={event => { event.preventDefault(); closeDelete(); }}>
          <div className="jx-dialog-body jx-stack-sm">
            <h2 id={`${id}-delete-title`}>Delete “{document.title}”?</h2>
            <p>This removes the document, its saved analysis and its links from matters. This cannot be undone.</p>
            <ErrorNotice error={deleteError} onRetry={remove} retrying={busy} />
          </div>
          <div className="jx-form-actions">
            <button type="button" className="jx-btn" disabled={busy} onClick={closeDelete}>Cancel</button>
            <button type="button" className="jx-btn jx-btn-danger jx-btn-solid" disabled={busy || processing} onClick={remove}>{busy ? "Deleting…" : "Delete document"}</button>
          </div>
        </dialog>
      )}
    </div>
  );
}
