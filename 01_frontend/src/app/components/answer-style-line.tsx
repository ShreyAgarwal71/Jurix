// The line under an answer's "Checked" line (T-141): the style the answer was written in, its
// word count and the length of its longest sentence, for example
// "Style: Simple · 46 words · longest sentence: 22 words". The server stores the style with the
// answer and counts the words (02_backend/app/services/answers.py); this only writes them out.

import type { AnswerStyle } from "@/lib/settings";

const STYLE_NAMES: Record<AnswerStyle, string> = {
  detailed: "Detailed",
  simple: "Simple",
};

// The counts are given only for an answer that has sentences, so a "cannot answer" result names
// its style alone. An API older than T-141 sends no style and no longest sentence: the line is
// then the word count, as the page showed it before, or nothing.
export function AnswerStyleLine({
  style,
  wordCount,
  longestSentenceWords,
}: {
  style?: AnswerStyle | null;
  wordCount?: number | null;
  longestSentenceWords?: number | null;
}) {
  const parts: string[] = [];
  if (style) parts.push(`Style: ${STYLE_NAMES[style]}`);
  if (wordCount) {
    parts.push(`${wordCount} words`);
    if (longestSentenceWords) {
      parts.push(`longest sentence: ${longestSentenceWords} words`);
    }
  }
  if (parts.length === 0) return null;
  return <p className="jx-small jx-muted">{parts.join(" · ")}</p>;
}
