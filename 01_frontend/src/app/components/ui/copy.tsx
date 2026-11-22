"use client";

import { useEffect, useId, useRef, useState } from "react";

// The copy button of the shared component set (US-07-F, T-113): it copies plain text, says
// "Copied" for a moment, and when the browser refuses the clipboard it shows the text selected in
// a field so it can be copied by hand. disabledLabel shows a disabled button instead, such as "No
// sources to copy".

export function CopyButton({
  text,
  label = "Copy citation",
  disabledLabel,
  ariaLabel,
}: {
  text: string;
  label?: string;
  disabledLabel?: string;
  ariaLabel?: string;
}) {
  const [copied, setCopied] = useState(false);
  const [failed, setFailed] = useState(false);
  const field = useRef<HTMLTextAreaElement>(null);
  const id = useId();

  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 1500);
    return () => clearTimeout(timer);
  }, [copied]);

  useEffect(() => {
    if (failed) field.current?.select();
  }, [failed]);

  if (disabledLabel) {
    return (
      <button type="button" className="jx-btn jx-btn-sm" disabled>
        {disabledLabel}
      </button>
    );
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setFailed(false);
      setCopied(true);
    } catch {
      setFailed(true);
    }
  }

  return (
    <span className="jx-copy">
      <button type="button" className="jx-btn jx-btn-sm" aria-label={ariaLabel} onClick={copy}>
        {copied ? "Copied" : label}
      </button>
      {copied && (
        <span role="status" className="jx-visually-hidden">
          Copied to the clipboard
        </span>
      )}
      {failed && (
        <span className="jx-field jx-copy-fallback">
          <label htmlFor={id} className="jx-hint">
            Copying was blocked. Select the text and copy it yourself.
          </label>
          <textarea
            id={id}
            ref={field}
            className="jx-textarea"
            readOnly
            value={text}
            rows={Math.min(6, text.split("\n").length)}
          />
        </span>
      )}
    </span>
  );
}
