"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useRef, useState, type FormEvent } from "react";
import { renderMarkdown } from "@/lib/markdown";
import { NOTE_CHARACTERS } from "@/lib/notes";

// The note editor on a matter's page (US-03-F, T-63): Markdown in a text box, a preview of how
// the note will look, and Save and Cancel. Used for a new note and to edit one in place.

type Props = {
  id: string;
  initial?: string;
  saveLabel: string;
  onSave: (body: string) => Promise<void>;
  onCancel: () => void;
};

export function NoteEditor({ id, initial = "", saveLabel, onSave, onCancel }: Props) {
  const formRef = useRef<HTMLFormElement>(null);
  const [body, setBody] = useState(initial);
  const [previewing, setPreviewing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<Error | string | null>(null);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (saving) return;
    if (!body.trim()) {
      setError("Note is required.");
      return;
    }
    if (Array.from(body).length > NOTE_CHARACTERS) {
      setError(`Note must be at most ${NOTE_CHARACTERS.toLocaleString()} characters.`);
      return;
    }
    setError("");
    setSaving(true);
    try {
      await onSave(body);
    } catch (e) {
      setError(e instanceof Error ? e : "Unable to save this note. Reload the page or check your input.");
      setSaving(false);
    }
  }

  return (
    <form ref={formRef} onSubmit={submit} noValidate className="space-y-3 rounded-lg border p-4">
      <fieldset disabled={saving} className="space-y-3">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Note view">
          <button
            type="button"
            aria-pressed={!previewing}
            className="rounded-lg border px-3 py-1 aria-pressed:font-semibold"
            onClick={() => setPreviewing(false)}
          >
            Write
          </button>
          <button
            type="button"
            aria-pressed={previewing}
            className="rounded-lg border px-3 py-1 aria-pressed:font-semibold"
            onClick={() => setPreviewing(true)}
          >
            Preview
          </button>
        </div>
        {previewing ? (
          <div aria-label="Note preview" className="min-h-24 space-y-2 rounded-lg border p-3">
            {body.trim() ? renderMarkdown(body) : <p>Nothing to preview yet.</p>}
          </div>
        ) : (
          <div>
            <label htmlFor={id} className="block font-semibold">Note</label>
            <textarea
              id={id}
              rows={6}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              aria-describedby={`${id}-help`}
              className="mt-2 w-full rounded-lg border p-3"
            />
            <p id={`${id}-help`} className="text-sm">
              Markdown works: **bold**, *italic*, lists starting with - or 1., and
              [links](https://example.com).
            </p>
          </div>
        )}
        {error && <ErrorNotice error={error} onRetry={() => formRef.current?.requestSubmit()} retrying={saving} />}
        <div className="flex flex-wrap gap-3">
          <button
            type="submit"
            className="rounded-lg bg-blue-700 px-5 py-3 text-white disabled:opacity-50"
          >
            {saving ? "Saving…" : saveLabel}
          </button>
          <button type="button" className="rounded-lg border px-5 py-3" onClick={onCancel}>
            Cancel
          </button>
        </div>
      </fieldset>
    </form>
  );
}
