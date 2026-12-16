"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import { useId, useState, type FormEvent } from "react";
import { Loading } from "@/app/components/ui";
import {
  addMatterItem,
  createMatter,
  getMatters,
  getSourceItemType,
  MATTER_NAME_CHARACTERS,
  type ItemType,
  type Matter,
} from "@/lib/matters";

// "Add to matter" on results, answers, sources and documents (US-04-F, T-60): a picker of the
// user's matters, or "New matter", opened under the button. The matters load on the first open,
// so a page of results sends no extra requests until one is used.

// Without itemType the item is a source, and its type is looked up when it is added. label names
// the item when a page has several of these buttons. With onAdded the page is told each matter the
// item is added to, and the button keeps offering "Add to matter" for another one.
type Props = {
  itemType?: ItemType;
  itemId: string;
  label?: string;
  small?: boolean;
  onAdded?: (matter: Matter) => void;
};

export function AddToMatterButton({ itemType, itemId, label, small = true, onAdded }: Props) {
  const { getToken } = useAuth();
  const nameId = useId();
  const [open, setOpen] = useState(false);
  const [matters, setMatters] = useState<Matter[] | null>(null);
  const [name, setName] = useState("");
  const [created, setCreated] = useState<Matter | null>(null);
  const [added, setAdded] = useState("");
  const [busy, setBusy] = useState(false);
  const [failedAction, setFailedAction] = useState<"load" | "create" | Matter | null>(null);
  const [error, setError] = useState<Error | string | null>(null);

  async function run(task: () => Promise<void>, action: "load" | "create" | Matter) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await task();
    } catch (e) {
      setFailedAction(action);
      setError(e instanceof Error ? e : "Unable to add this to a matter. Reload the page or check your input.");
    } finally { setBusy(false); }
  }

  function load() {
    return run(async () => setMatters(await getMatters(await getToken())), "load");
  }

  function toggle() {
    setOpen(!open);
    if (!open && !matters) load();
  }

  async function attach(matter: Matter) {
    const token = await getToken();
    const type = itemType ?? (await getSourceItemType(token, itemId));
    await addMatterItem(token, matter.id, type, itemId);
    if (onAdded) onAdded(matter);
    else setAdded(matter.name);
    setName("");
    setCreated(null);
    setOpen(false);
  }

  // A matter created by an earlier try is kept in created, so a retry never makes a second one.
  function createThenAttach() {
    return run(async () => {
      const matter = created ?? (await createMatter(await getToken(), { name: name.trim() }));
      if (!created) {
        setCreated(matter);
        setMatters((current) => [matter, ...(current ?? [])]);
      }
      await attach(matter);
    }, "create");
  }

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!name.trim()) {
      setError("Name is required.");
      setFailedAction(null);
      return;
    }
    createThenAttach();
  }

  return (
    <div className="jx-stack-sm relative">
      <button
        type="button"
        aria-expanded={open}
        aria-label={label && !added ? `Add ${label} to matter` : undefined}
        className={`jx-btn ${small ? "jx-btn-sm" : ""} text-left wrap-break-word`}
        onClick={toggle}
      >
        {added ? `Added to ${added}` : "Add to matter"}
      </button>
      {open && (
        <div
          role="group"
          aria-label="Add to matter"
          className="jx-card jx-stack [.jx-form-actions_&]:absolute [.jx-form-actions_&]:right-0 [.jx-form-actions_&]:bottom-full [.jx-form-actions_&]:z-20 [.jx-form-actions_&]:mb-2 [.jx-form-actions_&]:w-80 [.jx-form-actions_&]:max-w-[calc(100vw-2rem)] [.jx-form-actions_&]:shadow-(--jx-shadow)"
        >
          {!matters && !error && <Loading label="Loading your matters…" />}
          {matters && matters.length === 0 && !created && <p className="jx-small jx-muted">You have no matters yet.</p>}
          {matters && matters.length > 0 && !created && (
            <ul className="jx-stack-sm">
              {matters.map((matter) => (
                <li key={matter.id}>
                  <button
                    type="button"
                    className="jx-link text-left wrap-break-word"
                    disabled={busy}
                    onClick={() => run(() => attach(matter), matter)}
                  >
                    {matter.name}
                    {matter.status === "archived" && " (Archived)"}
                  </button>
                </li>
              ))}
            </ul>
          )}
          {matters && !created && (
            <form onSubmit={submit} noValidate className="jx-field">
              <label htmlFor={nameId} className="jx-label">New matter</label>
              <input
                id={nameId}
                value={name}
                onChange={(e) => setName(e.target.value)}
                maxLength={MATTER_NAME_CHARACTERS}
                required
                className="jx-input"
              />
              <button
                type="submit"
                className="jx-btn jx-btn-sm self-start"
                disabled={busy}
              >
                {busy ? "Saving…" : "Create and add"}
              </button>
            </form>
          )}
          {created && (
            <p className="wrap-break-word">
              Created {created.name}, but the item wasn&apos;t added.
            </p>
          )}
          {error && <ErrorNotice error={error} retrying={busy} onRetry={failedAction ? () => {
            if (failedAction === "load") void load();
            else if (failedAction === "create") void createThenAttach();
            else void run(() => attach(failedAction), failedAction);
          } : undefined} />}
        </div>
      )}
    </div>
  );
}
