"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { addMatterItem, createMatter, type Matter } from "@/lib/matters";

// "Save as a matter" on the results and answer pages (US-01-F, T-55): the server names the new
// matter from the research request, the answer page's answer is saved in it, and its page opens.
// A matter created by an earlier try is kept, so a retry never makes a second one.
export function SaveAsMatterButton({
  queryId,
  answerId,
  primary = false,
}: {
  queryId: string;
  answerId?: string;
  primary?: boolean;
}) {
  const { getToken } = useAuth();
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [created, setCreated] = useState<Matter | null>(null);
  const [error, setError] = useState<Error | string | null>(null);

  async function save() {
    if (saving) return;
    setSaving(true);
    setError("");
    try {
      const token = await getToken();
      const matter = created ?? (await createMatter(token, { research_query_id: queryId }));
      setCreated(matter);
      if (answerId) await addMatterItem(token, matter.id, "answer", answerId);
      router.push(`/matters/${encodeURIComponent(matter.id)}`);
    } catch (e) {
      setError(e instanceof Error ? e : "Unable to save this matter. Reload the page or check your input.");
      setSaving(false);
    }
  }

  return (
    <>
      <button
        type="button"
        className={`jx-btn ${primary ? "jx-btn-primary" : ""}`.trim()}
        onClick={save}
        disabled={saving}
      >
        {saving ? "Saving…" : "Save as a matter"}
      </button>
      {error && <ErrorNotice error={error} onRetry={save} retrying={saving} />}
    </>
  );
}
