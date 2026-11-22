"use client";

import { useAuth } from "@clerk/nextjs";

import { useRef, useState, type FormEvent } from "react";
import { ErrorNotice } from "../components/error-notice";

import { pasteDocument } from "@/lib/documents";

type Props = {
  onSaved: () => void;
};

export function DocumentPasteForm({ onSaved }: Props) {
  const { getToken } = useAuth();

  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [saved, setSaved] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);
  const characterCount = Array.from(text).length;
  const tooLong = characterCount > 100_000;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (saving) return;

    setError(null);
    setSaved(false);

    if (!text.trim()) {
      setError(new Error("Document text is required."));
      return;
    }

    if (tooLong) {
      setError(new Error("Document text must be at most 100,000 characters."));
      return;
    }

    if (Array.from(title.trim()).length > 120) {
      setError(new Error("Title must be at most 120 characters."));
      return;
    }

    setSaving(true);

    try {
      const token = await getToken();

      if (!token) {
        throw new Error("Sign in again before saving your document.");
      }

      await pasteDocument(token, text, title.trim() || undefined);

      setTitle("");
      setText("");
      setSaved(true);
      onSaved();
    } catch (error) {
      setError(
        error instanceof Error
          ? error
          : new Error(
              "Your document could not be saved. Check the text and submit again.",
            ),
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <section aria-labelledby="paste-heading" className="jx-card jx-stack">
      <h2 id="paste-heading">
        Paste a document
      </h2>

      <form ref={formRef} onSubmit={submit} className="jx-stack">
        <fieldset disabled={saving} className="jx-stack">
          <div>
            <label htmlFor="paste-title" className="jx-label">
              Title (optional)
            </label>
            <input
              id="paste-title"
              value={title}
              onChange={(event) => {
                setTitle(event.target.value);
                setSaved(false);
              }}
              className="jx-input"
            />
          </div>

          <div>
            <label htmlFor="paste-text" className="jx-label">
              Document text
            </label>
            <textarea
              id="paste-text"
              rows={10}
              value={text}
              onChange={(event) => {
                setText(event.target.value);
                setSaved(false);
              }}
              aria-describedby="paste-count"
              aria-invalid={tooLong || undefined}
              className="jx-textarea"
            />
            <p
              id="paste-count"
              className={tooLong ? "jx-error-text" : "jx-hint"}
            >
              {characterCount.toLocaleString()} / 100,000 characters
            </p>
          </div>

          <button
            type="submit"
            disabled={tooLong || !text.trim()}
            className="jx-btn self-start"
          >
            {saving ? "Saving…" : "Save pasted document"}
          </button>
        </fieldset>

        <ErrorNotice
          error={error}
          onRetry={() => formRef.current?.requestSubmit()}
          retrying={saving}
        />

        {saved && <p role="status">Document saved.</p>}
      </form>
    </section>
  );
}
