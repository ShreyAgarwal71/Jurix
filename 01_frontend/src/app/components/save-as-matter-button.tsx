"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { createMatter } from "@/lib/matters";

// "Save as a matter" on the results and answer pages (US-01-F, T-55): the server names the new
// matter from the research request, and its page opens.
export function SaveAsMatterButton({ queryId, primary = false }: { queryId: string; primary?: boolean }) {
  const { getToken } = useAuth();
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<Error | string | null>(null);

  async function save() {
    if (saving) return;
    setSaving(true);
    setError("");
    try {
      const matter = await createMatter(await getToken(), { research_query_id: queryId });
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
