"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { Button, TextLink } from "@/app/components/ui";
import { escapeBelongsToDialog } from "@/lib/modal";

// A citation marker [n] of an answer (US-07-D, T-134). With the cited passage at hand it is a
// disclosure button that opens the passage in a popover under the marker's line; without one
// (an answer whose search is not stored) it stays a plain link to the source page.
//
// Every element of the popover is a <span>, a link or a button, so it is valid inside the
// answer's <p>. The paragraph has `relative`, which makes the popover span the answer's width.

type Props = {
  number: number;
  citation: string;
  title: string;
  passage: string | null;
  href: string;
};

export function CitationMarker({ number, citation, title, passage, href }: Props) {
  const [open, setOpen] = useState(false);
  const wrapper = useRef<HTMLSpanElement>(null);
  const marker = useRef<HTMLButtonElement>(null);
  const panelId = useId();

  // While the popover is open, Escape closes it and gives the focus back to the marker, and a
  // press anywhere outside the marker and its popover closes it.
  useEffect(() => {
    if (!open) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      if (escapeBelongsToDialog(event, wrapper.current)) return;
      setOpen(false);
      marker.current?.focus();
    }
    function onPointerDown(event: PointerEvent) {
      if (!wrapper.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("pointerdown", onPointerDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("pointerdown", onPointerDown);
    };
  }, [open]);

  if (passage === null) {
    return (
      <Link href={href} className="jx-marker" aria-label={`Source ${number}: ${citation}`}>
        [{number}]
      </Link>
    );
  }

  return (
    <span ref={wrapper}>
      <button
        ref={marker}
        type="button"
        className="jx-marker"
        aria-expanded={open}
        aria-controls={panelId}
        aria-label={`Source ${number}: ${citation}. Show the cited passage`}
        onClick={() => setOpen((value) => !value)}
      >
        [{number}]
      </button>
      {open && (
        <span id={panelId} className="jx-popover absolute left-0 right-0 z-20 block">
          <span className="jx-quote-head block">
            Cited passage · {citation} · {title}
          </span>
          {/* It takes the focus so that a keyboard can scroll a long passage. */}
          <span
            role="blockquote"
            tabIndex={0}
            className="jx-quote mb-3 block max-h-72 overflow-auto whitespace-pre-wrap"
          >
            {passage}
          </span>
          <TextLink href={href} className="mr-4">
            Open the full text
          </TextLink>
          {/* "Close" disappears with the popover, so it hands the focus back to the marker. */}
          <Button
            small
            variant="ghost"
            onClick={() => {
              setOpen(false);
              marker.current?.focus();
            }}
          >
            Close
          </Button>
        </span>
      )}
    </span>
  );
}
