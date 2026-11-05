"use client";

import { useAuth } from "@clerk/nextjs";
import { useState, useEffect } from "react";

import { LegalAidContacts } from "./legal-aid-contacts";

import { ApiError } from "@/lib/api";
import {
  updateUrgencyDismissal,
  type Urgency,
  type UrgencyFlag,
  type Jurisdiction,
  getIntakeUrgency,
  type IntakeUrgency,
} from "@/lib/urgency";

type Props = {
  queryId: string;
  jurisdiction: Jurisdiction;
  urgency: Urgency;
  onChanged: (urgency: Urgency) => void;
};

const REASON_LABELS: Record<UrgencyFlag["kind"], string> = {
  deadline: "Possible deadline",
  court_date: "Possible court date or hearing",
  eviction_notice: "Possible eviction notice",
};

export function UrgencyBanner({
  queryId,
  jurisdiction,
  urgency,
  onChanged,
}: Props) {
  const { getToken } = useAuth();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function dismiss() {
    if (saving) return;

    setSaving(true);
    setError("");

    try {
      const token = await getToken();

      if (!token) {
        throw new Error("Sign in again before dismissing this notice.");
      }

      const result = await updateUrgencyDismissal(token, queryId, true);
      onChanged(result.urgency);
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : "Unable to save dismissal. Please try again.",
      );
    } finally {
      setSaving(false);
    }
  }

  if (urgency.dismissed || urgency.flags.length === 0) {
    return null;
  }

  return (
    <aside
      aria-label="Urgency notice"
      className="space-y-3 rounded-lg border border-amber-400 bg-amber-50 p-4 text-amber-950 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
    >
      <h2 className="text-lg font-semibold">
        Your description may need prompt legal attention
      </h2>

      <ul className="list-disc space-y-2 pl-5">
        {urgency.flags.map((flag, index) => (
          <li key={`${flag.kind}-${index}`}>
            <strong>{REASON_LABELS[flag.kind]}:</strong>{" "}
            <q className="whitespace-pre-wrap break-words">{flag.evidence}</q>
          </li>
        ))}
      </ul>

      <p>
        Consider contacting a licensed attorney promptly. Jurix cannot determine
        your legal deadlines or replace legal advice.
      </p>

      <LegalAidContacts jurisdiction={jurisdiction} />

      <button
        type="button"
        disabled={saving}
        onClick={dismiss}
        className="rounded-lg border px-4 py-2 font-semibold disabled:opacity-50"
      >
        {saving ? "Saving dismissal…" : "Dismiss notice"}
      </button>

      {error && <p role="alert">{error}</p>}
    </aside>
  );
}

export function SavedUrgencyBanner({ queryId }: { queryId: string }) {
  const { getToken } = useAuth();
  const [request, setRequest] = useState<IntakeUrgency | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  const current = request?.query_id === queryId ? request : null;

  useEffect(() => {
    let active = true;

    async function load() {
      try {
        const token = await getToken();

        if (!token) {
          throw new Error("Sign in again to load the urgency notice.");
        }

        const result = await getIntakeUrgency(token, queryId);

        if (active) {
          setRequest(result);
        }
      } catch (error) {
        if (active) {
          // The caller has no such request (the shared demo answer's, for one),
          // so there is no notice to show.
          if (error instanceof ApiError && error.code === "query_not_found") {
            setNotFound(true);
          } else {
            setError(
              error instanceof Error
                ? error.message
                : "Unable to load the urgency notice.",
            );
          }
        }
      }
    }

    load();

    return () => {
      active = false;
    };
  }, [getToken, queryId, retry]);

  if (notFound) {
    return null;
  }

  if (error) {
    return (
      <div className="space-y-2">
        <p role="alert">{error}</p>
        <button
          type="button"
          className="underline"
          onClick={() => {
            setError("");
            setRetry((previous) => previous + 1);
          }}
        >
          Retry loading urgency notice
        </button>
      </div>
    );
  }

  if (!current) {
    return <p role="status">Loading urgency notice…</p>;
  }

  // A saved request without urgency data shows no notice, so a missing field
  // cannot crash the answer page around it.
  if (!current.urgency) {
    return null;
  }

  return (
    <UrgencyBanner
      key={queryId}
      queryId={queryId}
      jurisdiction={current.jurisdiction}
      urgency={current.urgency}
      onChanged={(urgency) => {
        setRequest((previous) =>
          previous?.query_id === queryId ? { ...previous, urgency } : previous,
        );
      }}
    />
  );
}
