import { apiRequest } from "./api";

// The notes inside a matter (US-03-F, T-63). The type mirrors 02_backend/app/schemas/matter_notes.py.

export const NOTE_CHARACTERS = 100_000;

export type MatterNote = {
  id: string;
  matter_id: string;
  body: string;
  created_at: string;
  updated_at: string;
};

function notesPath(matterId: string): string {
  return `/matters/${encodeURIComponent(matterId)}/notes`;
}

// Loads a matter's notes, newest first.
export function getNotes(token: string | null, matterId: string): Promise<MatterNote[]> {
  return apiRequest(notesPath(matterId), token);
}

// Saves a new note in a matter and returns it as stored.
export function createNote(token: string | null, matterId: string, body: string): Promise<MatterNote> {
  return apiRequest(notesPath(matterId), token, { method: "POST", body: JSON.stringify({ body }) });
}

// Replaces a note's text and returns it as stored.
export function updateNote(
  token: string | null,
  matterId: string,
  noteId: string,
  body: string,
): Promise<MatterNote> {
  return apiRequest(`${notesPath(matterId)}/${encodeURIComponent(noteId)}`, token, {
    method: "PATCH",
    body: JSON.stringify({ body }),
  });
}

// Deletes a note from a matter.
export async function deleteNote(token: string | null, matterId: string, noteId: string): Promise<void> {
  await apiRequest(`${notesPath(matterId)}/${encodeURIComponent(noteId)}`, token, {
    method: "DELETE",
  });
}
