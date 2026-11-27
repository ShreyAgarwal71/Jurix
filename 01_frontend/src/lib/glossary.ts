import { apiRequest } from "./api";

// The glossary (US-01-I, T-137): the terms GET /glossary returns, and the matcher that finds
// them in a piece of prose. Contract section 25: whole words, ignoring case, the longest term
// first, never inside quotation marks.

export type GlossaryTerm = { term: string; definition: string; see_also: string[] };

// One occurrence of a term in a text: the characters from start up to end, and the term.
export type Occurrence = { start: number; end: number; term: GlossaryTerm };

// One piece of a text as the page renders it: plain text, or text that carries a term's mark.
export type Piece = { text: string; term: GlossaryTerm | null };

// The glossary is public, so no token is sent.
export async function getGlossary(): Promise<GlossaryTerm[]> {
  const body = await apiRequest("/glossary");
  return body.terms;
}

// How two spellings of one term compare: "Lease" and "lease" are one term.
export function termKey(term: string): string {
  return term.toLowerCase();
}

const LETTER_OR_DIGIT = /[\p{L}\p{N}]/u;
// Text between quotation marks: "…", “…”, and '…' or ‘…’ when the marks are not apostrophes.
// An apostrophe has a letter on both sides, as in "landlord's", and may stand inside a quote.
const QUOTED =
  /"[^"]*"|“[^”]*”|(?<![\p{L}\p{N}])['‘](?:[^'‘’]|(?<=\p{L})['’](?=\p{L}))*['’](?![\p{L}\p{N}])/gu;

function escapeForRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

// The ranges of `text` that sit inside quotation marks, the marks included.
export function quotedRanges(text: string): [number, number][] {
  return [...text.matchAll(QUOTED)].map((match) => [match.index, match.index + match[0].length]);
}

// Every occurrence of a term in `text`, in reading order. Longer terms are found first, so
// "statute of limitations" is one occurrence and never also "statute". An occurrence is a
// whole word and touches no quoted text.
export function findOccurrences(text: string, terms: GlossaryTerm[]): Occurrence[] {
  const taken = quotedRanges(text); // the ranges no later occurrence may overlap
  const found: Occurrence[] = [];
  const longestFirst = [...terms].sort(
    (a, b) => b.term.length - a.term.length || a.term.localeCompare(b.term),
  );
  for (const term of longestFirst) {
    // A straight and a curly apostrophe are the same letter to a reader.
    const pattern = new RegExp(escapeForRegExp(term.term).replace(/['’]/g, "['’]"), "giu");
    for (const match of text.matchAll(pattern)) {
      const start = match.index;
      const end = start + match[0].length;
      const wholeWord =
        !LETTER_OR_DIGIT.test(text.charAt(start - 1)) && !LETTER_OR_DIGIT.test(text.charAt(end));
      const free = taken.every(([from, to]) => end <= from || start >= to);
      if (wholeWord && free) {
        found.push({ start, end, term });
        taken.push([start, end]);
      }
    }
  }
  return found.sort((a, b) => a.start - b.start);
}

// The first occurrence of each term in `text`, by the term's key. The terms come in reading
// order: a Map keeps the order in which its keys were added.
export function firstOccurrences(text: string, terms: GlossaryTerm[]): Map<string, Occurrence> {
  const first = new Map<string, Occurrence>();
  for (const occurrence of findOccurrences(text, terms)) {
    const key = termKey(occurrence.term.term);
    if (!first.has(key)) first.set(key, occurrence);
  }
  return first;
}

// `text` cut into pieces: the first occurrence of each term whose key is in `marked` carries
// its term. The pieces' texts joined give `text` back, character for character.
export function markedPieces(text: string, terms: GlossaryTerm[], marked: Set<string>): Piece[] {
  // firstOccurrences gives the terms in reading order, so the marks need no sorting here.
  const marks = [...firstOccurrences(text, terms).entries()]
    .filter(([key]) => marked.has(key))
    .map(([, occurrence]) => occurrence);
  const pieces: Piece[] = [];
  let position = 0;
  for (const mark of marks) {
    if (mark.start > position) pieces.push({ text: text.slice(position, mark.start), term: null });
    pieces.push({ text: text.slice(mark.start, mark.end), term: mark.term });
    position = mark.end;
  }
  if (position < text.length) pieces.push({ text: text.slice(position), term: null });
  return pieces;
}
