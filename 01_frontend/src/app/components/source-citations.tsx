"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useState } from "react";
import {
  CITATION_UNAVAILABLE,
  NO_SOURCES_TO_COPY,
  copyAllList,
  copyText,
  displayCitation,
  getSourceCitation,
  type SourceCitation,
} from "@/lib/citations";
import { ErrorNotice } from "./error-notice";
import { CopyButton } from "./ui";

// "Copy citation" beside a source and "Copy all sources" for a list of them (US-07-F, T-113).
// The answer page, the matter page, the source page and the export view use them.

type Wanted = { sourceId: string; citation: string };

// Each source's citation, read once when the list changes. A source that can't be read keeps
// its display citation, so every button still copies something.
export function useSourceCitations(wanted: Wanted[]): Map<string, SourceCitation> | null {
  const { getToken } = useAuth();
  const key = JSON.stringify(wanted);
  const [result, setResult] = useState<{ key: string; citations: Map<string, SourceCitation> } | null>(null);

  useEffect(() => {
    let active = true;
    const sources: Wanted[] = JSON.parse(key);
    async function load() {
      const token = await getToken().catch(() => null);
      const loaded = await Promise.all(
        sources.map(async ({ sourceId, citation }) => {
          try {
            return [sourceId, await getSourceCitation(token, sourceId)] as const;
          } catch {
            return [sourceId, displayCitation(citation)] as const;
          }
        }),
      );
      if (active) setResult({ key, citations: new Map(loaded) });
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken, key]);

  return result?.key === key ? result.citations : null;
}

export function CitationCopy({ citation }: { citation: SourceCitation }) {
  return (
    <span className="jx-row">
      <CopyButton text={copyText(citation)} ariaLabel={`Copy citation: ${citation.display}`} />
      {citation.bluebook === null && !citation.unread && <span className="jx-xs jx-muted">{CITATION_UNAVAILABLE}</span>}
    </span>
  );
}

// citations is null while they load.
export function CopyAllSources({ citations }: { citations: SourceCitation[] | null }) {
  if (citations === null) return <CopyButton text="" disabledLabel="Copy all sources" />;
  const text = copyAllList(citations);
  if (!text) return <CopyButton text="" disabledLabel={NO_SOURCES_TO_COPY} />;
  return <CopyButton text={text} label="Copy all sources" />;
}

// "Copy all sources" that reads the citations only when it is clicked, as on the matter page,
// which doesn't otherwise load every saved answer and source. empty shows "No sources to copy"
// from the start, for a matter with nothing saved to cite.
export function LoadAndCopyAllSources({
  load,
  empty = false,
}: {
  load: () => Promise<SourceCitation[]>;
  empty?: boolean;
}) {
  const [state, setState] = useState<"idle" | "loading" | "copied" | "empty" | "failed">("idle");
  const [text, setText] = useState("");
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (state !== "copied") return;
    const timer = setTimeout(() => setState("idle"), 1500);
    return () => clearTimeout(timer);
  }, [state]);

  async function copy() {
    setState("loading");
    setError(null);
    let list: string;
    try {
      list = copyAllList(await load());
    } catch (e) {
      setError(e);
      setState("idle");
      return;
    }
    setText(list);
    if (!list) {
      setState("empty");
      return;
    }
    try {
      await navigator.clipboard.writeText(list);
      setState("copied");
    } catch {
      setState("failed");
    }
  }

  const shown = empty && state === "idle" ? "empty" : state;

  return (
    <span className="jx-copy">
      <button
        type="button"
        className="jx-btn"
        disabled={shown === "loading" || shown === "empty"}
        onClick={copy}
      >
        {shown === "loading"
          ? "Reading sources…"
          : shown === "copied"
            ? "Copied"
            : shown === "empty"
              ? NO_SOURCES_TO_COPY
              : "Copy all sources"}
      </button>
      {state === "copied" && (
        <span role="status" className="jx-visually-hidden">
          Copied to the clipboard
        </span>
      )}
      {state === "failed" && (
        <span className="jx-field jx-copy-fallback">
          <span className="jx-hint">Copying was blocked. Select the text and copy it yourself.</span>
          <textarea
            className="jx-textarea"
            aria-label="Sources to copy"
            readOnly
            value={text}
            rows={Math.min(6, text.split("\n").length)}
            ref={(field) => field?.select()}
          />
        </span>
      )}
      {error !== null && <ErrorNotice error={error} onRetry={copy} />}
    </span>
  );
}
