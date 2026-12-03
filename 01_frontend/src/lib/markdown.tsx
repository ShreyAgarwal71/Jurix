import type { ReactNode } from "react";

// The Markdown a note may use (US-03-F, T-63): **bold**, *italic* or _italic_, bulleted and
// numbered lists, # headings, and [links](https://…). Everything is built as React text, so HTML
// in a note is shown as typed and never runs.

const INLINE = /\*\*(.+?)\*\*|\[([^\]]+)\]\(([^)\s]+)\)|\*([^*\s][^*]*?)\*|(?<!\w)_([^_\s][^_]*?)_(?!\w)/g;
const BULLET = /^\s*[-*]\s+(.*)$/;
const NUMBERED = /^\s*\d+[.)]\s+(.*)$/;
// One to six "#", a space and some text, as in Markdown; "#1 priority" and a bare "# " stay
// ordinary text (an empty heading would be read out by a screen reader).
const HEADING = /^\s*#{1,6}\s+(\S.*)$/;
const SAFE_LINK = /^(https?:\/\/|mailto:)/i;

type Block =
  | { kind: "paragraph"; lines: string[] }
  | { kind: "heading"; text: string }
  | { kind: "bullets" | "numbers"; items: string[] };

// A note's text as paragraphs, headings and lists, with its inline formatting.
export function renderMarkdown(text: string): ReactNode[] {
  return blocks(text).map((block, b) => {
    if (block.kind === "heading") {
      // One h4 for every level: a note sits under the page's own h2 and h3.
      return (
        <h4 key={b} className="font-semibold wrap-break-word">
          {inline(block.text, `${b}`)}
        </h4>
      );
    }
    if (block.kind === "paragraph") {
      return (
        <p key={b} className="whitespace-pre-wrap wrap-break-word">
          {block.lines.map((line, l) => (
            <span key={l}>
              {l > 0 && <br />}
              {inline(line, `${b}-${l}`)}
            </span>
          ))}
        </p>
      );
    }
    const items = block.items.map((item, i) => (
      <li key={i} className="wrap-break-word">{inline(item, `${b}-${i}`)}</li>
    ));
    return block.kind === "bullets" ? (
      <ul key={b} className="list-disc space-y-1 pl-6">{items}</ul>
    ) : (
      <ol key={b} className="list-decimal space-y-1 pl-6">{items}</ol>
    );
  });
}

// A note's first non-empty line without its Markdown, used as the note's title.
export function noteTitle(body: string): string {
  const first = body.split(/\r?\n/).find((line) => line.trim()) ?? "";
  return first
    .replace(BULLET, "$1")
    .replace(NUMBERED, "$1")
    .replace(/^\s*#+\s*/, "")
    .replace(/\[([^\]]+)\]\([^)\s]+\)/g, "$1")
    .replace(/\*\*(.+?)\*\*/g, "$1")
    .replace(/\*([^*]+)\*/g, "$1")
    .replace(/(?<!\w)_([^_]+)_(?!\w)/g, "$1")
    .trim();
}

function blocks(text: string): Block[] {
  const found: Block[] = [];
  for (const line of text.replace(/\r\n?/g, "\n").split("\n")) {
    const last = found[found.length - 1];
    const bullet = line.match(BULLET);
    const numbered = bullet ? null : line.match(NUMBERED);
    const heading = line.match(HEADING);
    if (heading) {
      found.push({ kind: "heading", text: heading[1] });
    } else if (bullet || numbered) {
      const kind = bullet ? "bullets" : "numbers";
      const item = (bullet ?? numbered)![1];
      if (last?.kind === kind) last.items.push(item);
      else found.push({ kind, items: [item] });
    } else if (!line.trim()) {
      found.push({ kind: "paragraph", lines: [] });
    } else if (last?.kind === "paragraph") {
      last.lines.push(line);
    } else {
      found.push({ kind: "paragraph", lines: [line] });
    }
  }
  return found.filter((block) => block.kind !== "paragraph" || block.lines.length > 0);
}

function inline(text: string, key: string): ReactNode[] {
  const parts: ReactNode[] = [];
  let at = 0;
  for (const match of text.matchAll(INLINE)) {
    const start = match.index;
    if (start > at) parts.push(text.slice(at, start));
    const [whole, bold, label, href, starred, underscored] = match;
    const k = `${key}-${start}`;
    if (bold !== undefined) {
      parts.push(<strong key={k}>{inline(bold, k)}</strong>);
    } else if (label !== undefined) {
      parts.push(
        SAFE_LINK.test(href) ? (
          <a key={k} className="underline" href={href} target="_blank" rel="noopener noreferrer">
            {label}
          </a>
        ) : (
          whole
        ),
      );
    } else {
      parts.push(<em key={k}>{inline(starred ?? underscored, k)}</em>);
    }
    at = start + whole.length;
  }
  if (at < text.length) parts.push(text.slice(at));
  return parts;
}
