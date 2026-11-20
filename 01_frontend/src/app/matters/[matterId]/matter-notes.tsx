"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useState } from "react";
import { noteTitle, renderMarkdown } from "@/lib/markdown";
import { createNote, deleteNote, getNotes, updateNote, type MatterNote } from "@/lib/notes";
import { NoteEditor } from "./note-editor";

// The notes inside a matter (US-03-F, T-63), newest first, each titled by its first line. A note
// is written in Markdown, edited in place, and deleted only after a confirmation.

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

  return (
    <section aria-labelledby="matter-notes" className="space-y-4">
      <h2 id="matter-notes" className="text-xl font-semibold">Notes</h2>
      {error && (
        <div className="space-y-2">
          <ErrorNotice error={error} onRetry={retry} />
        </div>
      )}
      {!notes && !error && <p role="status">Loading notes…</p>}
      {notes && !writing && (
        <button
          type="button"
          className="rounded-lg border px-4 py-2 font-semibold"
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
      {deleteError && <ErrorNotice error={deleteError} onRetry={confirming ? () => remove(confirming) : undefined} retrying={deleting} />}
      {notes && notes.length === 0 && !writing && <p>No notes in this matter yet.</p>}
      {notes && notes.length > 0 && (
        <ul className="space-y-3">
          {notes.map((note) => (
            <li key={note.id} className="space-y-3 rounded-lg border p-4">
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
                  <h3 className="font-semibold wrap-break-word">{noteTitle(note.body)}</h3>
                  <div className="space-y-2">{renderMarkdown(note.body)}</div>
                  <p className="text-sm">
                    Saved <time dateTime={note.created_at}>{when(note.created_at)}</time>
                    {note.updated_at !== note.created_at && (
                      <>
                        {" · "}Edited <time dateTime={note.updated_at}>{when(note.updated_at)}</time>
                      </>
                    )}
                  </p>
                  {confirming === note.id ? (
                    <div className="flex flex-wrap items-center gap-3 text-sm">
                      <p>Delete this note?</p>
                      <button
                        type="button"
                        className="rounded-lg border px-3 py-1 font-semibold disabled:opacity-50"
                        disabled={deleting}
                        onClick={() => remove(note.id)}
                      >
                        {deleting ? "Deleting…" : "Confirm delete"}
                      </button>
                      <button
                        type="button"
                        className="rounded-lg border px-3 py-1"
                        disabled={deleting}
                        onClick={() => setConfirming(null)}
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <div className="flex flex-wrap gap-3 text-sm">
                      <button
                        type="button"
                        className="underline"
                        aria-label={`Edit ${noteTitle(note.body)}`}
                        onClick={() => { setEditing(note.id); setConfirming(null); }}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="underline"
                        aria-label={`Delete ${noteTitle(note.body)}`}
                        onClick={() => { setConfirming(note.id); setDeleteError(""); }}
                      >
                        Delete
                      </button>
                    </div>
                  )}
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
