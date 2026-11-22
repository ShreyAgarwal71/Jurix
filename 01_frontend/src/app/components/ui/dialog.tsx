"use client";

import { useEffect, useId, useRef, useState } from "react";

// The dialog of the shared component set (US-03-B-01, T-103): a modal <dialog>, so the browser
// keeps focus inside it and Escape closes it. ConfirmDialog is a button that opens one asking to
// confirm an action, optionally only after the user types a word.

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
  const id = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog ref={ref} className="jx-dialog" aria-labelledby={`${id}-title`} onClose={onClose}>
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
