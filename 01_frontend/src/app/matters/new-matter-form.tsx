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
    <section aria-labelledby="new-matter" className="space-y-4 rounded-lg border p-4">
      <h2 id="new-matter" className="text-xl font-semibold">New matter</h2>
      <form ref={formRef} onSubmit={submit} noValidate>
        <fieldset disabled={saving} className="space-y-4">
          <div>
            <label htmlFor="matter-name" className="block font-semibold">Name</label>
            <input
              id="matter-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              className="mt-2 w-full rounded-lg border p-3"
            />
          </div>
          <div>
            <label htmlFor="matter-description" className="block font-semibold">
              Description (optional)
            </label>
            <textarea
              id="matter-description"
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="mt-2 w-full rounded-lg border p-3"
            />
          </div>
          <div>
            <label htmlFor="matter-jurisdiction" className="block font-semibold">
              Jurisdiction (optional)
            </label>
            <select
              id="matter-jurisdiction"
              value={jurisdiction}
              onChange={(e) => setJurisdiction(e.target.value as Jurisdiction | "")}
              className="mt-2 w-full rounded-lg border p-3 bg-background"
            >
              <option value="">None</option>
              {Object.entries(JURISDICTIONS).map(([code, label]) => (
                <option key={code} value={code}>{label}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="matter-status" className="block font-semibold">Status</label>
            <select
              id="matter-status"
              value={status}
              onChange={(e) => setStatus(e.target.value as MatterStatus)}
              className="mt-2 w-full rounded-lg border p-3 bg-background"
            >
              <option value="open">Open</option>
              <option value="archived">Archived</option>
            </select>
          </div>
          <div>
            <label htmlFor="matter-tags" className="block font-semibold">
              Tags (optional, separated by commas)
            </label>
            <input
              id="matter-tags"
              value={tags}
              onChange={(e) => setTags(e.target.value)}
              className="mt-2 w-full rounded-lg border p-3"
            />
          </div>
          {error && <ErrorNotice error={error} onRetry={() => formRef.current?.requestSubmit()} retrying={saving} />}
          <div className="flex flex-wrap gap-3">
            <button
              type="submit"
              className="rounded-lg bg-blue-700 px-5 py-3 text-white disabled:opacity-50"
            >
              {saving ? "Saving…" : "Save matter"}
            </button>
            <button type="button" className="rounded-lg border px-5 py-3" onClick={onCancel}>
              Cancel
            </button>
          </div>
        </fieldset>
      </form>
    </section>
  );
}
