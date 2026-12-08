"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { MATTER_NAME_CHARACTERS, updateMatter, type Matter } from "@/lib/matters";
import { Dialog } from "../components/ui";
import { problem } from "./new-matter-form";

type Props = {
  matter: Matter;
  onChanged: () => void;
};

export function MatterMenu({ matter, onChanged }: Props) {
  const { getToken } = useAuth();
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [renaming, setRenaming] = useState(false);
  const [name, setName] = useState(matter.name);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<Error | string | null>(null);

  useEffect(() => {
    if (!open) return;
    function dismiss(event: PointerEvent) {
      if (event.target instanceof Node && !root.current?.contains(event.target)) setOpen(false);
    }
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
        toggle.current?.focus();
      }
    }
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  function startRename() {
    setOpen(false);
    setName(matter.name);
    setError(null);
    setRenaming(true);
  }

  async function move() {
    setOpen(false);
    setError(null);
    setSaving(true);
    try {
      await updateMatter(await getToken(), matter.id, { status: matter.status === "open" ? "archived" : "open" });
      onChanged();
    } catch (failure) {
      setError(failure instanceof Error ? failure : "Unable to update your matter. Reload the page or check your input.");
    } finally {
      setSaving(false);
    }
  }

  function close() {
    if (saving) return;
    setRenaming(false);
    setError(null);
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;
    const refused = problem(name.trim(), "", []);
    setError(refused || null);
    if (refused) return;
    setSaving(true);
    try {
      await updateMatter(await getToken(), matter.id, { name: name.trim() });
      setRenaming(false);
      onChanged();
    } catch (failure) {
      setError(failure instanceof Error ? failure : "Unable to rename your matter. Reload the page or check your input.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div ref={root} className="jx-card-menu">
      <button ref={toggle} type="button" className="jx-card-menu-toggle"
        aria-label={`More actions for ${matter.name}`} aria-expanded={open} aria-controls={`${id}-menu`}
        onClick={() => setOpen((value) => !value)}>
        <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
          <circle cx="5" cy="12" r="1.75" /><circle cx="12" cy="12" r="1.75" /><circle cx="19" cy="12" r="1.75" />
        </svg>
      </button>
      {open && <div id={`${id}-menu`} className="jx-card-menu-list">
        <button type="button" onClick={startRename}>Rename</button>
        <button type="button" disabled={saving} onClick={move}>{matter.status === "open" ? "Archive" : "Move to open"}</button>
      </div>}
      {!renaming && error && <div className="jx-card-menu-error"><ErrorNotice error={error} /></div>}
      {renaming && <Dialog open onClose={close} title="Rename matter" actions={<>
        <button type="button" className="jx-btn" disabled={saving} onClick={close}>Cancel</button>
        <button type="submit" form={`${id}-rename`} className="jx-btn jx-btn-primary" disabled={saving}>{saving ? "Saving…" : "Save name"}</button>
      </>}>
        <form id={`${id}-rename`} onSubmit={save} noValidate className="jx-stack-sm">
          <label htmlFor={`${id}-name`} className="jx-label">Name</label>
          <input id={`${id}-name`} className="jx-input" value={name} disabled={saving}
            onChange={(event) => setName(event.target.value)} aria-describedby={`${id}-limit`} />
          <p id={`${id}-limit`} className="jx-hint">Maximum {MATTER_NAME_CHARACTERS} characters.</p>
          <ErrorNotice error={error} />
        </form>
      </Dialog>}
    </div>
  );
}
