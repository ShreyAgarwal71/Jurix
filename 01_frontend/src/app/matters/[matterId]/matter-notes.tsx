"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useState } from "react";
import { noteTitle, renderMarkdown } from "@/lib/markdown";
import { createNote, deleteNote, getNotes, updateNote, type MatterNote } from "@/lib/notes";
import { NoteEditor } from "./note-editor";
import { Dialog, Loading } from "@/app/components/ui";

// The notes inside a matter (US-03-F, T-63), newest first, each titled by its first line. A note
// is written in Markdown, edited in place, and deleted only after a confirmation.
// The confirmation is a dialog (US-03-B-03): Tab stays inside it and Escape closes it without
// deleting.

function newestFirst(notes: MatterNote[]): MatterNote[] {
  return [...notes].sort((a, b) => b.created_at.localeCompare(a.created_at));
}

function when(time: string): string {
  return new Date(time).toLocaleString();
}

export function MatterNotes({ matterId }: { matterId: string }) {
  const { getToken } = useAuth();
  const [notes, setNotes] = useState<MatterNote[] | null>(null);
  const [error, setError] = useState<Error | string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [writing, setWriting] = useState(false);
  const [editing, setEditing] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<Error | string | null>(null);

  // attempt is a dependency only so that a "Try again" click re-runs the load.
  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const loaded = await getNotes(await getToken(), matterId);
        if (active) setNotes(newestFirst(loaded));
      } catch (e) {
        if (active) setError(e instanceof Error ? e : "Unable to load the notes. Reload the page or check your input.");
      }
    }
    load();
    return () => { active = false; };
  }, [attempt, getToken, matterId]);

  function retry() {
    setError("");
    setAttempt((n) => n + 1);
  }

  async function create(body: string) {
    const note = await createNote(await getToken(), matterId, body);
    setNotes((current) => newestFirst([note, ...(current ?? [])]));
    setWriting(false);
  }

  async function edit(noteId: string, body: string) {
    const note = await updateNote(await getToken(), matterId, noteId, body);
    setNotes((current) => current?.map((saved) => (saved.id === note.id ? note : saved)) ?? null);
    setEditing(null);
  }

  async function remove(noteId: string) {
    if (deleting) return;
    setDeleting(true);
    setDeleteError("");
    try {
      await deleteNote(await getToken(), matterId, noteId);
      setNotes((current) => current?.filter((saved) => saved.id !== noteId) ?? null);
      setConfirming(null);
    } catch (e) {
      setDeleteError(e instanceof Error ? e : "Unable to delete this note. Reload the page or check your input.");
    } finally { setDeleting(false); }
  }

  function cancelDelete() {
    if (deleting) return;
    setConfirming(null);
    setDeleteError("");
  }

  const confirmingNote = notes?.find((note) => note.id === confirming);

  return (
    <section aria-labelledby="matter-notes" className="jx-stack">
      <h2 id="matter-notes">Notes</h2>
      {error && (
        <div className="jx-stack-sm">
          <ErrorNotice error={error} onRetry={retry} />
        </div>
      )}
      {!notes && !error && <Loading label="Loading notes…" />}
      {notes && !writing && (
        <button
          type="button"
          className="jx-btn"
          onClick={() => setWriting(true)}
        >
          New note
        </button>
      )}
      {writing && (
        <NoteEditor
          id="new-note"
          saveLabel="Save note"
          onSave={create}
          onCancel={() => setWriting(false)}
        />
      )}
      {notes && notes.length === 0 && !writing && <p>No notes in this matter yet.</p>}
      {notes && notes.length > 0 && (
        <ul className="jx-stack">
          {notes.map((note) => (
            <li key={note.id} className="jx-card jx-stack">
              {editing === note.id ? (
                <NoteEditor
                  id={`edit-note-${note.id}`}
                  initial={note.body}
                  saveLabel="Save changes"
                  onSave={(body) => edit(note.id, body)}
                  onCancel={() => setEditing(null)}
                />
              ) : (
                <>
                  <h3 className="wrap-break-word">{noteTitle(note.body)}</h3>
                  <div className="jx-stack-sm">{renderMarkdown(note.body)}</div>
                  <p className="jx-small">
                    Saved <time dateTime={note.created_at}>{when(note.created_at)}</time>
                    {note.updated_at !== note.created_at && (
                      <>
                        {" · "}Edited <time dateTime={note.updated_at}>{when(note.updated_at)}</time>
                      </>
                    )}
                  </p>
                  <div className="jx-small jx-actions">
                    <button
                      type="button"
                      className="jx-btn jx-btn-sm jx-btn-ghost"
                      aria-label={`Edit ${noteTitle(note.body)}`}
                      onClick={() => setEditing(note.id)}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      className="jx-btn jx-btn-sm jx-btn-ghost"
                      aria-label={`Delete ${noteTitle(note.body)}`}
                      onClick={() => { setConfirming(note.id); setDeleteError(""); }}
                    >
                      Delete
                    </button>
                  </div>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
      <Dialog
        open={confirmingNote !== undefined}
        onClose={cancelDelete}
        title="Delete this note?"
        actions={
          <>
            <button type="button" className="jx-btn" disabled={deleting} onClick={cancelDelete}>
              Cancel
            </button>
            <button
              type="button"
              className="jx-btn jx-btn-danger jx-btn-solid"
              disabled={deleting}
              onClick={() => confirming && remove(confirming)}
            >
              {deleting ? "Deleting…" : "Confirm delete"}
            </button>
          </>
        }
      >
        {confirmingNote && <p className="wrap-break-word">{noteTitle(confirmingNote.body)}</p>}
        {deleteError && <ErrorNotice error={deleteError} onRetry={confirming ? () => remove(confirming) : undefined} retrying={deleting} />}
      </Dialog>
    </section>
  );
}
