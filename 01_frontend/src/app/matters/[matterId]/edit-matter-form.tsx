"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import { useRef, useState, type FormEvent } from "react";
import type { Jurisdiction } from "@/lib/settings";
import {
  JURISDICTIONS,
  updateMatter,
  type Matter,
  type MatterStatus,
} from "@/lib/matters";
import { parseTags, problem } from "../new-matter-form";

// The edit form on a matter's page (US-01-F, T-57): name, description, jurisdiction, status and
// tags, saved through PATCH /matters/{id}, with the same limits as the "New matter" form.

type Props = {
  matter: Matter;
  onSaved: (matter: Matter) => void;
};

export function EditMatterForm({ matter, onSaved }: Props) {
  const formRef = useRef<HTMLFormElement>(null);
  const { getToken } = useAuth();
  const [name, setName] = useState(matter.name);
  const [description, setDescription] = useState(matter.description ?? "");
  const [jurisdiction, setJurisdiction] = useState<Jurisdiction | "">(matter.jurisdiction ?? "");
  const [status, setStatus] = useState<MatterStatus>(matter.status);
  const [tags, setTags] = useState(matter.tags.join(", "));
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<Error | string | null>(null);

  // Any change hides "Saved" until the next save.
  function edited<T>(set: (value: T) => void) {
    return (value: T) => {
      set(value);
      setSaved(false);
    };
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (saving) return;
    const parsedTags = parseTags(tags);
    const refused = problem(name.trim(), description.trim(), parsedTags);
    setError(refused);
    setSaved(false);
    if (refused) return;

    setSaving(true);
    try {
      const stored = await updateMatter(await getToken(), matter.id, {
        name: name.trim(),
        description: description.trim() || null,
        jurisdiction: jurisdiction || null,
        status,
        tags: parsedTags,
      });
      setName(stored.name);
      setDescription(stored.description ?? "");
      setJurisdiction(stored.jurisdiction ?? "");
      setStatus(stored.status);
      setTags(stored.tags.join(", "));
      setSaved(true);
      onSaved(stored);
    } catch (e) {
      setError(e instanceof Error ? e : "Unable to save your matter. Reload the page or check your input.");
    } finally { setSaving(false); }
  }

  return (
    <details aria-labelledby="edit-matter" className="jx-card">
      <summary id="edit-matter" className="jx-label cursor-pointer">Edit matter</summary>
      <form ref={formRef} onSubmit={submit} noValidate className="mt-4">
        <fieldset disabled={saving} className="jx-stack">
          <div className="jx-field">
            <label htmlFor="edit-matter-name" className="jx-label">Name</label>
            <input
              id="edit-matter-name"
              value={name}
              onChange={(e) => edited(setName)(e.target.value)}
              required
              className="jx-input"
            />
          </div>
          <div className="jx-field">
            <label htmlFor="edit-matter-description" className="jx-label">
              Description (optional)
            </label>
            <textarea
              id="edit-matter-description"
              rows={3}
              value={description}
              onChange={(e) => edited(setDescription)(e.target.value)}
              className="jx-textarea"
            />
          </div>
          <div className="jx-field">
            <label htmlFor="edit-matter-jurisdiction" className="jx-label">
              Jurisdiction (optional)
            </label>
            <select
              id="edit-matter-jurisdiction"
              value={jurisdiction}
              onChange={(e) => edited(setJurisdiction)(e.target.value as Jurisdiction | "")}
              className="jx-select"
            >
              <option value="">None</option>
              {Object.entries(JURISDICTIONS).map(([code, label]) => (
                <option key={code} value={code}>{label}</option>
              ))}
            </select>
          </div>
          <div className="jx-field">
            <label htmlFor="edit-matter-status" className="jx-label">Status</label>
            <select
              id="edit-matter-status"
              value={status}
              onChange={(e) => edited(setStatus)(e.target.value as MatterStatus)}
              className="jx-select"
            >
              <option value="open">Open</option>
              <option value="archived">Archived</option>
            </select>
          </div>
          <div className="jx-field">
            <label htmlFor="edit-matter-tags" className="jx-label">
              Tags (optional, separated by commas)
            </label>
            <input
              id="edit-matter-tags"
              value={tags}
              onChange={(e) => edited(setTags)(e.target.value)}
              className="jx-input"
            />
          </div>
          {error && <ErrorNotice error={error} onRetry={() => formRef.current?.requestSubmit()} retrying={saving} />}
          <div className="jx-actions justify-end">
            {saved && <p role="status" className="jx-badge jx-badge-success">Saved</p>}
            <button
              type="submit"
              className="jx-btn jx-btn-primary"
            >
              {saving ? "Saving…" : "Save changes"}
            </button>
          </div>
        </fieldset>
      </form>
    </details>
  );
}
