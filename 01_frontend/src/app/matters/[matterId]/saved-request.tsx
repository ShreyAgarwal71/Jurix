"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { JURISDICTIONS } from "@/lib/matters";
import type { Jurisdiction } from "@/lib/settings";
import { Loading } from "@/app/components/ui";

// The research request a matter was saved from (US-01-F, T-57): its scope and description from
// GET /intake/{query_id}, and a link to its results, where its answer opens.

const CATEGORIES: Partial<Record<string, string>> = {
  housing: "Housing",
  employment: "Employment",
  contracts: "Contracts",
  other: "Other",
};

type SavedIntake = {
  query_id: string;
  jurisdiction: Jurisdiction;
  issue_category: string;
  description: string;
};

export function SavedRequest({ queryId }: { queryId: string }) {
  const { getToken } = useAuth();
  const [intake, setIntake] = useState<SavedIntake | null>(null);
  const [error, setError] = useState<Error | string | null>(null);
  const [loadRetry, setLoadRetry] = useState(0);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const loaded: SavedIntake = await apiRequest(
          `/intake/${encodeURIComponent(queryId)}`,
          await getToken(),
        );
        if (active) setIntake(loaded);
      } catch (e) {
        if (active) setError(e instanceof Error ? e : "Unable to load the saved request. Reload the page or check your input.");
      }
    }
    load();
    return () => { active = false; };
  }, [getToken, queryId, loadRetry]);

  return (
    <section aria-labelledby="saved-request" className="jx-card jx-stack-sm">
      <h2 id="saved-request">Saved research request</h2>
      {error && <ErrorNotice error={error} onRetry={() => { setError(null); setLoadRetry(n => n + 1); }} />}
      {!intake && !error && <Loading label="Loading the saved request…" />}
      {intake && (
        <>
          <p className="jx-small">
            {JURISDICTIONS[intake.jurisdiction] ?? intake.jurisdiction}
            {" · "}
            {CATEGORIES[intake.issue_category] ?? intake.issue_category}
          </p>
          <p className="whitespace-pre-wrap wrap-break-word">{intake.description}</p>
          <Link
            className="jx-link"
            href={`/research/results?query_id=${encodeURIComponent(intake.query_id)}`}
          >
            Open this request&apos;s results and answer
          </Link>
        </>
      )}
    </section>
  );
}
