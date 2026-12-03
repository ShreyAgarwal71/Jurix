"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  firstOccurrences,
  getGlossary,
  markedPieces,
  termKey,
  type GlossaryTerm,
} from "@/lib/glossary";
import { escapeBelongsToDialog } from "@/lib/modal";

// Glossary marks in prose (US-01-I, T-138). A term is underlined once per page, at its first
// appearance (acceptance criterion 58). So every piece of prose that may carry marks registers
// with the GlossaryScope around the page, and the scope decides which piece shows each mark.

// One registered piece of prose: where it sits on the page, and its text.
type Block = { element: HTMLElement; text: string };

type Scope = {
  terms: GlossaryTerm[];
  owners: Map<string, string>; // a term's key -> the id of the block that shows its mark
  register: (id: string, block: Block) => void;
  unregister: (id: string) => void;
};

const GlossaryContext = createContext<Scope | null>(null);

// Rendered once, by the root layout, around every page.
export function GlossaryScope({ children }: { children: React.ReactNode }) {
  const [terms, setTerms] = useState<GlossaryTerm[]>([]);
  const [blocks, setBlocks] = useState<Map<string, Block>>(new Map());
  const requested = useRef(false); // the glossary is asked for once, however many pages follow

  const register = useCallback((id: string, block: Block) => {
    setBlocks((current) => new Map(current).set(id, block));
  }, []);
  const unregister = useCallback((id: string) => {
    setBlocks((current) => {
      const next = new Map(current);
      next.delete(id);
      return next;
    });
  }, []);

  // Loaded once prose to mark has appeared. A failed load leaves the prose unmarked (the
  // glossary is an aid, never a reason for an error on someone's answer) and is tried again
  // the next time prose appears.
  const wanted = blocks.size > 0;
  useEffect(() => {
    if (!wanted || requested.current) return;
    requested.current = true;
    getGlossary().then(setTerms, () => {
      requested.current = false;
    });
  }, [wanted]);

  const owners = useMemo(() => firstOwners(blocks, terms), [blocks, terms]);
  const scope = useMemo(
    () => ({ terms, owners, register, unregister }),
    [terms, owners, register, unregister],
  );
  return <GlossaryContext.Provider value={scope}>{children}</GlossaryContext.Provider>;
}

// For each term, the first block in the page's reading order whose text holds it. The order
// is asked of the browser, so it is the order a reader sees, whatever was mounted first.
function firstOwners(blocks: Map<string, Block>, terms: GlossaryTerm[]): Map<string, string> {
  const inPageOrder = [...blocks.entries()].sort(([, a], [, b]) =>
    a.element.compareDocumentPosition(b.element) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1,
  );
  const owners = new Map<string, string>();
  for (const [id, block] of inPageOrder) {
    for (const key of firstOccurrences(block.text, terms).keys()) {
      if (!owners.has(key)) owners.set(key, id);
    }
  }
  return owners;
}

// A piece of generated prose (an answer's sentence, a clause's explanation) with its glossary
// terms marked. Outside a GlossaryScope, or before the glossary has loaded, it is plain text.
// The paragraph around it carries the class "relative": on a narrow screen the stylesheet
// places a term's tooltip against the nearest positioned ancestor.
export function GlossaryText({ text }: { text: string }) {
  const scope = useContext(GlossaryContext);
  const id = useId();
  const element = useRef<HTMLSpanElement>(null);
  const register = scope?.register;
  const unregister = scope?.unregister;

  useLayoutEffect(() => {
    if (!register || !unregister || !element.current) return;
    register(id, { element: element.current, text });
    return () => unregister(id);
  }, [id, text, register, unregister]);

  const mine = new Set<string>(); // the terms whose one mark this piece shows
  if (scope) {
    for (const [key, owner] of scope.owners) {
      if (owner === id) mine.add(key);
    }
  }
  const pieces = scope ? markedPieces(text, scope.terms, mine) : [{ text, term: null }];
  return (
    <span ref={element}>
      {pieces.map((piece) =>
        piece.term ? (
          <TermMark key={termKey(piece.term.term)} text={piece.text} term={piece.term} />
        ) : (
          piece.text
        ),
      )}
    </span>
  );
}

// Whether the stylesheet would show this term's tooltip now: it is hovered or has the focus.
function shownByStylesheet(button: HTMLButtonElement | null): boolean {
  return button?.matches(":hover, :focus") ?? false;
}

// One marked term: the stylesheet's dotted underline (jx-term) and its definition in a tooltip
// labelled "Glossary". The stylesheet shows the tooltip while the term is hovered or has the
// keyboard's focus. A tap or a click pins it open; the next one, or Escape, hides it, and a
// press anywhere else unpins it.
function TermMark({ text, term }: { text: string; term: GlossaryTerm }) {
  // "auto" leaves the tooltip to the stylesheet; "open" and "closed" overrule it. A click
  // gives the button the focus in most browsers, so only "closed" can hide the tooltip then.
  const [mode, setMode] = useState<"auto" | "open" | "closed">("auto");
  // On a wide screen the stylesheet hangs the tooltip from the term's left edge. For a term in
  // the right half of the window it would run past the window's edge (measured on 11/23: at
  // 800 px wide more than half of it), so there it hangs from the term's right edge instead.
  const [fromRight, setFromRight] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const tipId = useId();

  // While pinned open: a press anywhere else unpins it, and Escape hides it. Escape is heard
  // on the document, because a tap does not give a button the focus in every browser.
  useEffect(() => {
    if (mode !== "open") return;
    function onPointerDown(event: PointerEvent) {
      if (!button.current?.contains(event.target as Node)) setMode("auto");
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape" || escapeBelongsToDialog(event, button.current)) return;
      setMode(shownByStylesheet(button.current) ? "closed" : "auto");
    }
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [mode]);

  // The pointer or the focus has left. "closed" ends only when neither is on the term any
  // more (else the stylesheet would show the tooltip again at once); losing the focus also
  // unpins an open tooltip.
  function settle(lostFocus: boolean) {
    const shown = shownByStylesheet(button.current);
    setMode((current) => {
      if (current === "closed") return shown ? "closed" : "auto";
      return lostFocus ? "auto" : current;
    });
  }

  // The tooltip is about to show: the pointer or the focus has arrived. On a narrow screen the
  // stylesheet places the tooltip inside its paragraph and the term is no longer its anchor
  // ("position: static"), so nothing is changed there.
  function place() {
    const mark = button.current;
    if (!mark) return;
    const anchored = getComputedStyle(mark).position === "relative";
    const middle = document.documentElement.clientWidth / 2;
    setFromRight(anchored && mark.getBoundingClientRect().left > middle);
  }

  const display = mode === "auto" ? undefined : mode === "open" ? "block" : "none";
  return (
    <button
      ref={button}
      type="button"
      className="jx-term"
      aria-label={text}
      aria-describedby={tipId}
      onClick={() => setMode((current) => (current === "open" ? "closed" : "open"))}
      onKeyDown={(event) => {
        if (event.key === "Escape") setMode("closed"); // a tooltip shown by the focus alone
      }}
      onPointerEnter={place}
      onFocus={place}
      onBlur={() => settle(true)}
      onPointerLeave={() => settle(false)}
    >
      {text}
      <span
        id={tipId}
        role="tooltip"
        className="jx-term-tip"
        style={{ display, ...(fromRight ? { left: "auto", right: 0 } : {}) }}
      >
        <span className="jx-label block">Glossary</span>
        <strong>{term.term}</strong>: {term.definition}
      </span>
    </button>
  );
}
