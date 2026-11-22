"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";
import {
  getMatterItems,
  removeMatterItem,
  type ItemType,
  type MatterItem,
} from "@/lib/matters";
import { Badge } from "../../components/badge";
import { Loading } from "@/app/components/ui";

// The items saved in a matter (US-04-F, T-60), by type, each opening its original. "Remove" takes
// an item out of the matter and leaves the original where it was.

const GROUPS: { type: ItemType; heading: string; label: string }[] = [
  { type: "answer", heading: "Answers", label: "Answer" },
  { type: "case", heading: "Cases", label: "Case" },
  { type: "statute", heading: "Statutes", label: "Statute" },
  { type: "document", heading: "Documents", label: "Document" },
];

export function MatterItems({ matterId }: { matterId: string }) {
  const { getToken } = useAuth();
  const [items, setItems] = useState<MatterItem[] | null>(null);
  const [error, setError] = useState<Error | string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [removing, setRemoving] = useState<string | null>(null);
  const [failedItem, setFailedItem] = useState<MatterItem | null>(null);
  const [removeError, setRemoveError] = useState<Error | string | null>(null);

  // attempt is a dependency only so that a "Try again" click re-runs the load.
  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const loaded = await getMatterItems(await getToken(), matterId);
        if (active) setItems(loaded);
      } catch (e) {
        if (active) setError(e instanceof Error ? e : "Unable to load the saved items. Reload the page or check your input.");
      }
    }
    load();
    return () => { active = false; };
  }, [attempt, getToken, matterId]);

  function retry() {
    setError("");
    setAttempt((n) => n + 1);
  }

  async function remove(item: MatterItem) {
    if (removing) return;
    setRemoving(item.id);
    setRemoveError("");
    try {
      await removeMatterItem(await getToken(), matterId, item.id);
      setItems((current) => current?.filter((saved) => saved.id !== item.id) ?? null);
    } catch (e) {
      setFailedItem(item);
      setRemoveError(e instanceof Error ? e : "Unable to remove this item. Reload the page or check your input.");
    } finally { setRemoving(null); }
  }

  return (
    <section aria-labelledby="saved-items" className="jx-stack">
      <h2 id="saved-items">Saved items</h2>
      {error && (
        <div className="jx-stack-sm">
          <ErrorNotice error={error} onRetry={retry} />
        </div>
      )}
      {removeError && <ErrorNotice error={removeError} onRetry={failedItem ? () => remove(failedItem) : undefined} retrying={removing !== null} />}
      {!items && !error && <Loading label="Loading saved items…" />}
      {items && items.length === 0 && (
        <div className="jx-empty">
          <p>Nothing saved in this matter yet.</p>
          <p className="jx-small jx-muted">
            Use Add to matter on a result, an answer, a source or a document to keep it here.
          </p>
          <Link href="/research" className="jx-btn">
            Start research
          </Link>
        </div>
      )}
      {items && GROUPS.map(({ type, heading, label }) => {
        const group = items.filter((item) => item.item_type === type);
        if (group.length === 0) return null;
        return (
          <div key={type} className="jx-stack-sm">
            <h3>{heading}</h3>
            <ul className="jx-stack-sm">
              {group.map((item) => (
                <li key={item.id} className="jx-card jx-stack-sm">
                  <Link className="jx-link wrap-break-word" href={item.href}>
                    {item.title}
                  </Link>
                  {item.citation && <p className="jx-small wrap-break-word">{item.citation}</p>}
                  <div className="jx-small flex flex-wrap items-center gap-3">
                    <Badge>{label}</Badge>
                    <span>
                      Added{" "}
                      <time dateTime={item.added_at}>
                        {new Date(item.added_at).toLocaleDateString()}
                      </time>
                    </span>
                    <button
                      type="button"
                      className="jx-btn jx-btn-sm jx-btn-danger"
                      aria-label={`Remove ${item.title}`}
                      disabled={removing !== null}
                      onClick={() => remove(item)}
                    >
                      {removing === item.id ? "Removing…" : "Remove"}
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </section>
  );
}
