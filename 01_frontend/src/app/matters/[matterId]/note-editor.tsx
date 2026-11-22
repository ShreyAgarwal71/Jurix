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
    <form ref={formRef} onSubmit={submit} noValidate className="jx-card jx-stack">
      <fieldset disabled={saving} className="jx-stack">
        <div className="jx-actions" role="group" aria-label="Note view">
          <button
            type="button"
            aria-pressed={!previewing}
            className="jx-btn jx-btn-sm aria-pressed:font-semibold"
            onClick={() => setPreviewing(false)}
          >
            Write
          </button>
          <button
            type="button"
            aria-pressed={previewing}
            className="jx-btn jx-btn-sm aria-pressed:font-semibold"
            onClick={() => setPreviewing(true)}
          >
            Preview
          </button>
        </div>
        {previewing ? (
          <div aria-label="Note preview" className="jx-card jx-stack-sm">
            {body.trim() ? renderMarkdown(body) : <p>Nothing to preview yet.</p>}
          </div>
        ) : (
          <div className="jx-field">
            <label htmlFor={id} className="jx-label">Note</label>
            <textarea
              id={id}
              rows={6}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              aria-describedby={`${id}-help`}
              className="jx-textarea"
            />
            <p id={`${id}-help`} className="jx-small">
              Markdown works: **bold**, *italic*, lists starting with - or 1., and
              [links](https://example.com).
            </p>
          </div>
        )}
        {error && <ErrorNotice error={error} onRetry={() => formRef.current?.requestSubmit()} retrying={saving} />}
        <div className="jx-actions">
          <button
            type="submit"
            className="jx-btn jx-btn-primary"
          >
            {saving ? "Saving…" : saveLabel}
          </button>
          <button type="button" className="jx-btn" onClick={onCancel}>
            Cancel
          </button>
        </div>
      </fieldset>
    </form>
  );
}
