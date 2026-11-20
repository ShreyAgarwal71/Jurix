"use client";

import { useEffect, useRef } from "react";

// The cited passage on the source page (US-07-D, T-135): shown first, with a button that marks
// it in the full text below and scrolls to it.

// Where the passage sits in the full text: code-point offsets, as the API counts them.
export type PassageLocation = { start_char: number; end_char: number };

export function PassageSection({
  excerpt,
  location,
  cited,
  onJump,
}: {
  excerpt: string;
  location: PassageLocation | null;
  cited: boolean; // an answer cited the passage; otherwise a search only matched it
  onJump: () => void;
}) {
  return (
    <section aria-labelledby="passage-heading" className="space-y-3">
      <h2 id="passage-heading" className="text-xl font-bold">
        {cited ? "Cited passage" : "Passage this search matched"}
      </h2>
      <blockquote className="jx-quote whitespace-pre-wrap">{excerpt}</blockquote>
      {location ? (
        <button type="button" className="jx-link underline" onClick={onJump}>
          Jump to the passage
        </button>
      ) : (
        <p className="text-sm">
          The text below has changed since this passage was found, so it cannot be shown in
          place.
        </p>
      )}
    </section>
  );
}

// The full text as the page always showed it. After a jump (jumps > 0) the passage is wrapped
// in a <mark>, scrolled to the middle of the window (the header is sticky) and focused. Every
// jump raises `jumps`, so a second click after scrolling away jumps again.
export function FullText({
  text,
  location,
  jumps,
}: {
  text: string;
  location: PassageLocation | null;
  jumps: number;
}) {
  const passage = useRef<HTMLElement>(null);
  // Sliced only once the reader asked to jump: a long opinion is not split on every render.
  const parts = jumps > 0 ? splitAt(text, location) : null;
  const marked = parts !== null;

  useEffect(() => {
    if (!marked) return;
    passage.current?.scrollIntoView({ block: "center" });
    passage.current?.focus({ preventScroll: true });
  }, [jumps, marked]);

  return (
    <blockquote className="whitespace-pre-wrap border-l-4 border-amber-600 bg-amber-50 p-5 font-serif text-base leading-relaxed text-amber-950 dark:bg-amber-950/30 dark:text-amber-50">
      {parts ? (
        <>
          {parts.before}
          {/* The primary color, not a yellow, so the mark stands out on the amber block in
              both themes. */}
          <mark
            ref={passage}
            tabIndex={-1}
            className="scroll-mt-24 rounded bg-(--jx-primary) text-(--jx-on-primary) outline-offset-4"
          >
            {parts.passage}
          </mark>
          {parts.after}
        </>
      ) : (
        text
      )}
    </blockquote>
  );
}

// The text before, inside and after the location, or null when the location does not lie
// inside the text. Sliced by code points, as the offsets count them.
function splitAt(text: string, location: PassageLocation | null) {
  if (location === null) return null;
  const characters = Array.from(text);
  const { start_char: start, end_char: end } = location;
  if (start < 0 || end <= start || end > characters.length) return null;
  return {
    before: characters.slice(0, start).join(""),
    passage: characters.slice(start, end).join(""),
    after: characters.slice(end).join(""),
  };
}
