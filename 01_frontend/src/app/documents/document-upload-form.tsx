"use client";

import { useAuth } from "@clerk/nextjs";
import { useRef, useState, type FormEvent } from "react";

import { uploadDocument } from "@/lib/documents";
import { ErrorNotice } from "../components/error-notice";

type Props = {
  onSaved: () => void;
};

const MAX_FILE_BYTES = 20_000_000;
const ALLOWED_EXTENSIONS = new Set(["pdf", "docx", "txt"]);

export function DocumentUploadForm({ onSaved }: Props) {
  const { getToken } = useAuth();
  const fileInput = useRef<HTMLInputElement>(null);
  const formRef = useRef<HTMLFormElement>(null);

  const [title, setTitle] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [saved, setSaved] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (saving) return;

    setError(null);
    setSaved(false);

    const file = fileInput.current?.files?.[0];

    if (!file) {
      setError(new Error("Choose a PDF, DOCX, or TXT file."));
      return;
    }

    const extension = file.name.split(".").pop()?.toLowerCase();

    if (!extension || !ALLOWED_EXTENSIONS.has(extension)) {
      setError(new Error("Choose a PDF, DOCX, or TXT file."));
      return;
    }

    if (file.size > MAX_FILE_BYTES) {
      setError(new Error("The file exceeds the 20 MB limit. Choose a smaller file."));
      return;
    }

    if (file.size === 0) {
      setError(new Error("The selected file is empty. Choose another file."));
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
        throw new Error("Sign in again before uploading your document.");
      }

      await uploadDocument(token, file, title.trim() || undefined);

      setTitle("");

      if (fileInput.current) {
        fileInput.current.value = "";
      }

      setSaved(true);
      onSaved();
    } catch (error) {
      setError(
        error instanceof Error
          ? error
          : new Error(
              "Your document could not be uploaded. Choose the file again and submit.",
            ),
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <section aria-labelledby="upload-heading" className="space-y-4">
      <h2 id="upload-heading" className="text-xl font-semibold">
        Upload a document
      </h2>

      <form ref={formRef} onSubmit={submit} className="space-y-4">
        <fieldset disabled={saving} className="space-y-4">
          <div>
            <label htmlFor="upload-title" className="block font-semibold">
              Title (optional)
            </label>
            <input
              id="upload-title"
              value={title}
              onChange={(event) => {
                setTitle(event.target.value);
                setSaved(false);
              }}
              className="mt-2 w-full rounded-lg border p-3"
            />
          </div>

          <div>
            <label htmlFor="document-file" className="block font-semibold">
              Contract file
            </label>
            <p id="file-limits" className="text-sm">
              PDF, DOCX, or TXT. Maximum file size: 20 MB.
            </p>
            <input
              ref={fileInput}
              id="document-file"
              type="file"
              accept=".pdf,.docx,.txt"
              aria-describedby="file-limits"
              onChange={() => {
                setSaved(false);
                setError(null);
              }}
              className="mt-2 block w-full rounded-lg border p-3"
            />
          </div>

          <button
            type="submit"
            className="rounded-lg border px-4 py-2 font-semibold disabled:opacity-50"
          >
            {saving ? "Uploading and extracting text…" : "Upload document"}
          </button>
        </fieldset>

        <ErrorNotice
          error={error}
          onRetry={() => formRef.current?.requestSubmit()}
          retrying={saving}
        />

        {saved && <p role="status">Document uploaded.</p>}
      </form>
    </section>
  );
}
