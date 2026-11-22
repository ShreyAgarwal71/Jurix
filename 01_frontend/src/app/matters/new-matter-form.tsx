"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import { useRef, useState, type FormEvent } from "react";
import type { Jurisdiction } from "@/lib/settings";
import {
  createMatter,
  JURISDICTIONS,
  MATTER_NAME_CHARACTERS,
  type MatterCreate,
  type MatterStatus,
} from "@/lib/matters";

// The "New matter" form on the board (US-01-F, T-56). Its limits are the contract's, section 8.

const DESCRIPTION_CHARACTERS = 2000;
const TAGS = 10;
const TAG_CHARACTERS = 30;

type Props = {
  onSaved: () => void;
  onCancel: () => void;
};

export function characters(text: string): number {
  return Array.from(text).length;
}

export function parseTags(text: string): string[] {
  return text.split(",").map((tag) => tag.trim()).filter(Boolean);
}

// The first thing wrong with the form, in words the reader can act on.
export function problem(name: string, description: string, tags: string[]): string {
  if (!name) return "Name is required.";
  if (characters(name) > MATTER_NAME_CHARACTERS) {
    return `Name must be at most ${MATTER_NAME_CHARACTERS} characters.`;
  }
  if (characters(description) > DESCRIPTION_CHARACTERS) {
    return `Description must be at most ${DESCRIPTION_CHARACTERS.toLocaleString()} characters.`;
  }
  if (tags.length > TAGS) return `Tags must contain at most ${TAGS} items.`;
  if (tags.some((tag) => characters(tag) > TAG_CHARACTERS)) {
    return `Each tag must be at most ${TAG_CHARACTERS} characters.`;
  }
  return "";
}

export function NewMatterForm({ onSaved, onCancel }: Props) {
  const formRef = useRef<HTMLFormElement>(null);
  const { getToken } = useAuth();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [jurisdiction, setJurisdiction] = useState<Jurisdiction | "">("");
  const [status, setStatus] = useState<MatterStatus>("open");
  const [tags, setTags] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<Error | string | null>(null);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (saving) return;
    const parsedTags = parseTags(tags);
    const refused = problem(name.trim(), description.trim(), parsedTags);
    setError(refused);
    if (refused) return;

    const matter: MatterCreate = { name: name.trim(), status };
    if (description.trim()) matter.description = description.trim();
    if (jurisdiction) matter.jurisdiction = jurisdiction;
    if (parsedTags.length > 0) matter.tags = parsedTags;

    setSaving(true);
    try {
      await createMatter(await getToken(), matter);
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e : "Unable to save your matter. Reload the page or check your input.");
    } finally { setSaving(false); }
  }

  return (
    <section aria-labelledby="new-matter" className="jx-card jx-stack">
      <h2 id="new-matter">New matter</h2>
      <form ref={formRef} onSubmit={submit} noValidate>
        <fieldset disabled={saving} className="jx-stack">
          <div className="jx-field">
            <label htmlFor="matter-name" className="jx-label">Name</label>
            <input
              id="matter-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              className="jx-input"
            />
          </div>
          <div className="jx-field">
            <label htmlFor="matter-description" className="jx-label">
              Description (optional)
            </label>
            <textarea
              id="matter-description"
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="jx-textarea"
            />
          </div>
          <div className="jx-field">
            <label htmlFor="matter-jurisdiction" className="jx-label">
              Jurisdiction (optional)
            </label>
            <select
              id="matter-jurisdiction"
              value={jurisdiction}
              onChange={(e) => setJurisdiction(e.target.value as Jurisdiction | "")}
              className="jx-select"
            >
              <option value="">None</option>
              {Object.entries(JURISDICTIONS).map(([code, label]) => (
                <option key={code} value={code}>{label}</option>
              ))}
            </select>
          </div>
          <div className="jx-field">
            <label htmlFor="matter-status" className="jx-label">Status</label>
            <select
              id="matter-status"
              value={status}
              onChange={(e) => setStatus(e.target.value as MatterStatus)}
              className="jx-select"
            >
              <option value="open">Open</option>
              <option value="archived">Archived</option>
            </select>
          </div>
          <div className="jx-field">
            <label htmlFor="matter-tags" className="jx-label">
              Tags (optional, separated by commas)
            </label>
            <input
              id="matter-tags"
              value={tags}
              onChange={(e) => setTags(e.target.value)}
              className="jx-input"
            />
          </div>
          {error && <ErrorNotice error={error} onRetry={() => formRef.current?.requestSubmit()} retrying={saving} />}
          <div className="jx-form-actions">
            <button type="button" className="jx-btn jx-btn-ghost" onClick={onCancel}>
              Cancel
            </button>
            <button
              type="submit"
              className="jx-btn jx-btn-primary"
            >
              {saving ? "Saving…" : "Save matter"}
            </button>
          </div>
        </fieldset>
      </form>
    </section>
  );
}
