"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import { getMatter, JURISDICTIONS, type Matter } from "@/lib/matters";
import { Badge } from "../../components/badge";
import { DisclaimerBanner } from "../../components/disclaimer-banner";
import { EditMatterForm } from "./edit-matter-form";
import { MatterItems } from "./matter-items";
import { MatterNotes } from "./matter-notes";
import { SavedRequest } from "./saved-request";

// One matter's page (US-01-F, US-04-F and US-03-F): its details from GET /matters/{id}, the edit
// form, the request it was saved from, its saved items and its notes, or "Matter not found" for a
// matter that is missing or belongs to another account.

// What the last load found, kept with its id so another matter's details never stay on screen.
type LoadResult = {
  id: string;
  matter?: Matter;
  error?: string;
  needsTerms?: boolean;
  notFound?: boolean;
};

export default function MatterPage() {
  const { matterId } = useParams<{ matterId: string }>();
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [result, setResult] = useState<LoadResult | null>(null);
  const [attempt, setAttempt] = useState(0);

  const current = result?.id === matterId ? result : null;

  // attempt is a dependency only so that a "Try again" click re-runs the load.
  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;
    let active = true;
    async function load() {
      try {
        const matter = await getMatter(await getToken(), matterId);
        if (active) setResult({ id: matterId, matter });
      } catch (e) {
        if (!active) return;
        if (e instanceof ApiError && e.status === 404) {
          setResult({ id: matterId, notFound: true });
        } else if (e instanceof ApiError && e.code === "terms_acceptance_required") {
          setResult({ id: matterId, needsTerms: true });
        } else {
          setResult({
            id: matterId,
            error: e instanceof Error ? e.message : "Unable to load this matter.",
          });
        }
      }
    }
    load();
    return () => { active = false; };
  }, [attempt, getToken, isLoaded, isSignedIn, matterId]);

  function retry() {
    setResult(null);
    setAttempt((n) => n + 1);
  }

  function saved(matter: Matter) {
    setResult({ id: matter.id, matter });
  }

  return (
    <main className="mx-auto w-full max-w-4xl space-y-6 px-6 py-10">
      <Link className="font-semibold underline" href="/matters">Back to matters</Link>
      <DisclaimerBanner />
      {!current && <p role="status">Loading your matter…</p>}
      {current?.notFound && (
        <div className="space-y-2">
          <h1 className="text-3xl font-bold">Matter not found</h1>
          <p>This matter is unavailable or isn&apos;t accessible to your account.</p>
        </div>
      )}
      {current?.needsTerms && (
        <p>
          Accept the <Link className="underline" href="/terms">current research terms</Link> to
          see this matter.
        </p>
      )}
      {current?.error && (
        <div className="space-y-2">
          <p role="alert" className="text-red-700 dark:text-red-300">{current.error}</p>
          <button type="button" className="rounded-lg border px-4 py-2" onClick={retry}>
            Try again
          </button>
        </div>
      )}
      {current?.matter && (
        <>
          <MatterDetails matter={current.matter} />
          <EditMatterForm key={current.matter.id} matter={current.matter} onSaved={saved} />
          {current.matter.research_query_id && (
            <SavedRequest
              key={current.matter.research_query_id}
              queryId={current.matter.research_query_id}
            />
          )}
          <MatterItems key={`items-${current.matter.id}`} matterId={current.matter.id} />
          <MatterNotes key={`notes-${current.matter.id}`} matterId={current.matter.id} />
        </>
      )}
    </main>
  );
}

function MatterDetails({ matter }: { matter: Matter }) {
  return (
    <section className="space-y-3">
      <h1 className="text-3xl font-bold wrap-break-word">{matter.name}</h1>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge>{matter.status === "open" ? "Open" : "Archived"}</Badge>
        {matter.jurisdiction && <Badge>{JURISDICTIONS[matter.jurisdiction]}</Badge>}
        {matter.tags.map((tag) => (
          <Badge key={tag}>{tag}</Badge>
        ))}
      </div>
      {matter.description && (
        <p className="whitespace-pre-wrap wrap-break-word">{matter.description}</p>
      )}
      <p className="text-sm">
        Last updated{" "}
        <time dateTime={matter.updated_at}>
          {new Date(matter.updated_at).toLocaleDateString()}
        </time>
      </p>
    </section>
  );
}
