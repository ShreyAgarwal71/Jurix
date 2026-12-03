"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { trapFocus } from "./ui";

// The first-login walkthrough (US-02-B, T-79): the page is dimmed and each step highlights one
// button on it, with a box beside the button explaining what it does, "Next" and "Skip". The last
// step's "Try it" closes the tour and opens the research form. The page that shows it saves the
// seen flag when it closes. A button is found by its data-tour attribute.
// Keyboard (US-03-B-03, T-109): Tab and Shift+Tab stay inside the explanation box.

export type TourStep = { target: string; title: string; body: string };

export const STEPS: TourStep[] = [
  {
    target: "start-research",
    title: "Describe your situation",
    body: "Start research opens the form where you choose a jurisdiction and an issue category and describe what happened in your own words. Jurix pulls out the facts, and you check and correct them before anything is searched.",
  },
  {
    target: "research-results",
    title: "Review the law",
    body: "Your research results lists your searches. Open one to see the Indiana and federal statutes and court opinions Jurix found, and an answer where every sentence cites the source it relies on.",
  },
  {
    target: "nav-matters",
    title: "Save it in a matter",
    body: "Matters keeps everything about one situation together. Use \"Save as a matter\" or \"Add to matter\" on a result, an answer or a source, then find it here with your notes.",
  },
  {
    target: "nav-documents",
    title: "Upload a document",
    body: "Documents is where you upload or paste a contract or lease. Jurix splits it into numbered clauses and explains each one in plain language, and you can add the document to a matter.",
  },
  {
    target: "nav-settings",
    title: "Make Jurix yours",
    body: "Settings holds your display name, the jurisdiction new requests start with, and the light or dark theme. You can start this tour again from there too.",
  },
];

const PADDING = 6;
const GAP = 12;
const MARGIN = 16;
const WIDTH = 320;
const ROOM = 220;

type Box = { top: number; left: number; width: number; height: number };
type Shown = { step: number; box: Box | null; viewport: Viewport };
type Viewport = { width: number; height: number };

export type Placement = {
  width: number;
  left: number;
  top?: number;
  bottom?: number;
  side: "below" | "above" | "center";
  arrow: number;
};

// The highlighted area around a step's button, in screen coordinates, or null when the button is
// not on the page or hidden (the header's links are inside the Menu button on a phone).
function measure(target: string): Box | null {
  const element = document.querySelector(`[data-tour="${target}"]`);
  if (!element) return null;
  const rect = element.getBoundingClientRect();
  if (rect.width === 0 && rect.height === 0) return null;
  return {
    top: rect.top - PADDING,
    left: rect.left - PADDING,
    width: rect.width + PADDING * 2,
    height: rect.height + PADDING * 2,
  };
}

// Where the explanation goes: below the highlighted button when there is room, otherwise above
// it, centred on it but never past the screen's edges.
export function placement(box: Box | null, viewport: Viewport): Placement {
  const width = Math.min(WIDTH, viewport.width - MARGIN * 2);
  if (!box) {
    return {
      width,
      left: (viewport.width - width) / 2,
      top: Math.max(MARGIN, viewport.height / 2 - ROOM / 2),
      side: "center",
      arrow: 0,
    };
  }
  const center = box.left + box.width / 2;
  const left = Math.min(Math.max(center - width / 2, MARGIN), viewport.width - width - MARGIN);
  const arrow = Math.min(Math.max(center - left, MARGIN), width - MARGIN);
  if (box.top + box.height + ROOM < viewport.height || box.top < ROOM) {
    return { width, left, top: box.top + box.height + GAP, side: "below", arrow };
  }
  return { width, left, bottom: viewport.height - box.top + GAP, side: "above", arrow };
}

export function Walkthrough({ onClose }: { onClose: () => void }) {
  const [step, setStep] = useState(0);
  const [shown, setShown] = useState<Shown | null>(null);
  const nextButton = useRef<HTMLButtonElement>(null);
  const tryLink = useRef<HTMLAnchorElement>(null);

  // The step on screen changes only once its button has been measured, so the box and the
  // highlight move together.
  useEffect(() => {
    const target = STEPS[step].target;
    document.querySelector(`[data-tour="${target}"]`)?.scrollIntoView?.({ block: "center" });
    function update() {
      setShown({
        step,
        box: measure(target),
        viewport: { width: window.innerWidth, height: window.innerHeight },
      });
    }
    const frame = window.requestAnimationFrame(update);
    window.addEventListener("resize", update);
    window.addEventListener("scroll", update, true);
    return () => {
      window.cancelAnimationFrame(frame);
      window.removeEventListener("resize", update);
      window.removeEventListener("scroll", update, true);
    };
  }, [step]);

  const current = STEPS[shown?.step ?? 0];
  const last = shown?.step === STEPS.length - 1;
  const box = shown?.box ?? null;
  const spot = shown ? placement(box, shown.viewport) : null;

  useEffect(() => {
    (last ? tryLink : nextButton).current?.focus();
  }, [last, shown?.step]);

  useEffect(() => {
    function escape(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [onClose]);


  return (
    <div className="fixed inset-0 z-50">
      {box ? (
        <>
          <svg aria-hidden="true" className="pointer-events-none fixed inset-0 h-full w-full">
            <defs>
              <mask id="walkthrough-hole">
                <rect width="100%" height="100%" fill="white" />
                <rect
                  x={box.left}
                  y={box.top}
                  width={box.width}
                  height={box.height}
                  rx={8}
                  fill="black"
                />
              </mask>
            </defs>
            <rect width="100%" height="100%" fill="rgba(0,0,0,0.6)" mask="url(#walkthrough-hole)" />
          </svg>
          <div
            aria-hidden="true"
            data-spotlight={current.target}
            className="pointer-events-none fixed rounded-lg border-2 border-white"
            style={{ top: box.top, left: box.left, width: box.width, height: box.height }}
          />
        </>
      ) : (
        <div aria-hidden="true" className="fixed inset-0 bg-black/60" />
      )}
      {spot && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="walkthrough-title"
          aria-describedby="walkthrough-body"
          data-side={spot.side}
          onKeyDown={trapFocus}
          className="jx-card jx-walkthrough jx-stack-sm fixed shadow-lg wrap-break-word"
          style={{ width: spot.width, left: spot.left, top: spot.top, bottom: spot.bottom }}
        >
          {spot.side !== "center" && (
            <span
              aria-hidden="true"
              className={`absolute h-3 w-3 rotate-45 bg-(--jx-surface) border-(--jx-rule) ${
                spot.side === "below" ? "-top-1.5 border-l border-t" : "-bottom-1.5 border-b border-r"
              }`}
              style={{ left: spot.arrow - 6 }}
            />
          )}
          <h2 id="walkthrough-title">{current.title}</h2>
          <p id="walkthrough-body" className="jx-small">{current.body}</p>
          <div className="jx-actions flex-wrap justify-end">
            <span className="jx-xs jx-muted mr-auto">Step {(shown?.step ?? 0) + 1} of {STEPS.length}</span>
            <button type="button" className="jx-btn jx-btn-ghost" onClick={onClose}>
              Skip
            </button>
            {last ? (
              <Link
                ref={tryLink}
                href="/research"
                className="jx-btn jx-btn-primary"
                onClick={onClose}
              >
                Try it
              </Link>
            ) : (
              <button
                ref={nextButton}
                type="button"
                className="jx-btn jx-btn-primary"
                onClick={() => setStep((shown?.step ?? 0) + 1)}
              >
                Next
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
