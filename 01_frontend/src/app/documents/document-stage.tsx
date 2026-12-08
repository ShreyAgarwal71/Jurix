"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useRef, useState } from "react";
import { ErrorNotice } from "../components/error-notice";
import {
  getDocument, startClassification, startExplanations,
  type DocumentDetail, type DocumentSummary,
} from "@/lib/documents";

export function DocumentStageView({
  document, onChanged,
}: {
  document: DocumentSummary;
  onChanged: (document: DocumentDetail) => void;
}) {
  const { getToken, isSignedIn } = useAuth();
  const stage = document.stage;
  const processing = stage?.name === "explaining" || stage?.name === "labelling";
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  const retrying = useRef(false);

  // One failed poll must not stop the following: the next poll comes 2 seconds later anyway.
  useEffect(() => {
    if (!processing || isSignedIn === false) return;
    let active = true;
    const timer = setTimeout(async () => {
      try {
        const updated = await getDocument(await getToken(), document.document_id);
        if (active) {
          setError(null);
          onChanged(updated);
        }
      } catch (failure) {
        if (active) setError(failure instanceof Error ? failure : new Error("Document progress could not be checked. Reload the page."));
      }
    }, 2000);
    return () => { active = false; clearTimeout(timer); };
  }, [processing, stage, document.document_id, getToken, onChanged, error, isSignedIn]);

  async function resume() {
    if (retrying.current || !stage?.retry_action) return;
    retrying.current = true;
    setBusy(true);
    setError(null);
    try {
      const token = await getToken();
      if (stage.retry_action === "explain") {
        await startExplanations(token, document.document_id);
      } else {
        const latest = await getDocument(token, document.document_id);
        const scope = latest.classification_progress?.jurisdiction;
        if (!scope) throw new Error("Choose a jurisdiction on the document page to resume labelling.");
        await startClassification(token, document.document_id, scope);
      }
      onChanged(await getDocument(token, document.document_id));
    } catch (failure) {
      setError(failure instanceof Error ? failure : new Error("Document processing could not resume. Reopen the document."));
    } finally {
      retrying.current = false;
      setBusy(false);
    }
  }

  if (!stage) return null;
  // A failed stage gets a button only when the user can act on it from this card. The
  // explanation check's failure is not retryable, but its own sentence names the next step
  // ("Continue explaining"), and the documents list's card has no other control for it.
  let failedAction: string | null = null;
  if (stage.name === "failed" && stage.retry_action) {
    if (stage.error?.retryable) failedAction = "Try again";
    else if (stage.error?.code === "explanation_check_failed") failedAction = "Continue explaining";
  }
  return (
    <div className="jx-stack-sm" aria-label="Document processing">
      <p role="status" className={stage.name === "ready" ? "jx-result-tag jx-stage-ready" : "jx-small"}>
        {stage.name === "ready" ? "Ready" : stage.name === "failed"
          ? `Failed: ${stage.error?.message ?? "Processing did not finish. Reopen the document."}`
          : `${stage.name === "explaining" ? "Explaining" : "Labelling"} clauses (${stage.completed} of ${stage.total})`}
      </p>
      <p className="jx-small jx-muted">
        {stage.clause_count} {stage.clause_count === 1 ? "clause" : "clauses"} · {stage.explained_count === 0 ? "none" : stage.explained_count} explained · {stage.labelled_count} labelled · {stage.flagged_count} flagged
      </p>
      {failedAction && (
        <button type="button" className="jx-btn jx-btn-sm self-start" onClick={resume} disabled={busy}>
          {busy ? "Resuming…" : failedAction}
        </button>
      )}
      <ErrorNotice error={error} onRetry={() => {
        if (processing) setError(null);
        else void resume();
      }} retrying={busy} />
    </div>
  );
}
