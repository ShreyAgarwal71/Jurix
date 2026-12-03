"use client";

import { useEffect, useId, useRef, useState } from "react";

// The dialog of the shared component set (US-03-B-01, T-103): a modal <dialog>, so the browser
// keeps focus inside it and Escape closes it. ConfirmDialog is a button that opens one asking to
// confirm an action, optionally only after the user types a word.
// Keyboard (US-03-B-03, T-109): Tab and Shift+Tab wrap inside the dialog, Escape closes it, the
// first control takes the focus when it opens and the control that opened it gets it back.

const FOCUSABLE = [
  "a[href]",
  "button:not([disabled])",
  'input:not([disabled]):not([type="hidden"])',
  "select:not([disabled])",
  "textarea:not([disabled])",
  '[tabindex]:not([tabindex="-1"])',
].join(", ");

export function trapFocus(event: React.KeyboardEvent<HTMLElement>) {
  if (event.key !== "Tab") return;
  const items = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(FOCUSABLE));
  if (items.length === 0) {
    event.preventDefault();
    return;
  }
  const first = items[0];
  const last = items[items.length - 1];
  const active = document.activeElement;
  if (event.shiftKey && (active === first || !event.currentTarget.contains(active))) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && (active === last || !event.currentTarget.contains(active))) {
    event.preventDefault();
    first.focus();
  }
}

// The control that opened a dialog can be gone with its row (a deleted note, a deleted search).
// Then the page's content, the skip link's target, takes the focus, so the next Tab goes on there
// and not at the top of the page.
export function focusPageContent() {
  document.getElementById("content")?.focus({ preventScroll: true });
}

// Gives the focus back when a dialog closes. No opener means the dialog was never opened, so the
// focus stays where it is.
function giveFocusBack(opener: HTMLElement | null) {
  if (!opener) return;
  if (opener.isConnected) opener.focus();
  else focusPageContent();
}

export function Dialog({
  open,
  onClose,
  title,
  children,
  actions,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
  actions?: React.ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const id = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    const back = opener;
    if (!open) {
      if (dialog.open) dialog.close();
      giveFocusBack(back.current);
      back.current = null;
      return;
    }
    const active = document.activeElement;
    if (active instanceof HTMLElement && !dialog.contains(active)) back.current = active;
    if (!dialog.open) dialog.showModal();
    if (!dialog.contains(document.activeElement)) dialog.querySelector<HTMLElement>(FOCUSABLE)?.focus();
    return () => {
      if (!dialog.isConnected) giveFocusBack(back.current);
    };
  }, [open]);

  function keyDown(event: React.KeyboardEvent<HTMLDialogElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      onClose();
      return;
    }
    trapFocus(event);
  }

  return (
    // onCancel stops the browser from closing the dialog on Escape by itself, so the page alone decides.
    <dialog
      ref={ref}
      className="jx-dialog"
      aria-labelledby={`${id}-title`}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClose={onClose}
      onKeyDown={keyDown}
    >
      <div className="jx-dialog-body">
        <h2 id={`${id}-title`}>{title}</h2>
        {children}
      </div>
      {actions && <div className="jx-form-actions">{actions}</div>}
    </dialog>
  );
}

export function ConfirmDialog({
  trigger,
  title,
  confirmLabel,
  danger = false,
  typeToConfirm,
  onConfirm,
  children,
}: {
  trigger: string;
  title: string;
  confirmLabel: string;
  danger?: boolean;
  typeToConfirm?: string;
  onConfirm: () => void;
  children: React.ReactNode;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const blocked = typeToConfirm !== undefined && typed !== typeToConfirm;

  function close() {
    setOpen(false);
    setTyped("");
  }

  return (
    <>
      <button type="button" className={`jx-btn ${danger ? "jx-btn-danger" : ""}`} onClick={() => setOpen(true)}>
        {trigger}
      </button>
      <Dialog
        open={open}
        onClose={close}
        title={title}
        actions={
          <>
            <button type="button" className="jx-btn" onClick={close}>
              Cancel
            </button>
            <button
              type="button"
              className={`jx-btn ${danger ? "jx-btn-danger jx-btn-solid" : "jx-btn-primary"}`}
              disabled={blocked}
              onClick={() => {
                close();
                onConfirm();
              }}
            >
              {confirmLabel}
            </button>
          </>
        }
      >
        {children}
        {typeToConfirm && (
          <div className="jx-field">
            <label htmlFor={`${id}-confirm`} className="jx-label">
              Type {typeToConfirm} to confirm
            </label>
            <input
              id={`${id}-confirm`}
              className="jx-input"
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              autoComplete="off"
            />
          </div>
        )}
      </Dialog>
    </>
  );
}
