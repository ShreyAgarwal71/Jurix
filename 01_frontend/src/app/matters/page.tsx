"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import { getMatters, JURISDICTIONS, type Matter } from "@/lib/matters";
import { Badge } from "../components/badge";
import { DisclaimerBanner } from "../components/disclaimer-banner";
import { NewMatterForm } from "./new-matter-form";

// The matter board (US-01-F, T-56): one card per matter from GET /matters, open matters first and
// archived matters listed below them, with the "New matter" form above the cards.

export default function MattersPage() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [matters, setMatters] = useState<Matter[] | null>(null);
  const [error, setError] = useState("");
  const [needsTerms, setNeedsTerms] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [creating, setCreating] = useState(false);

  // attempt is a dependency only so that "Try again" or a new matter re-runs the load.
  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;
    let active = true;
    async function load() {
      try {
        const loaded = await getMatters(await getToken());
        if (active) setMatters(loaded);
      } catch (e) {
        if (!active) return;
        if (e instanceof ApiError && e.code === "terms_acceptance_required") setNeedsTerms(true);
        else setError(e instanceof Error ? e.message : "Unable to load your matters.");
      }
    }
    load();
    return () => { active = false; };
  }, [attempt, getToken, isLoaded, isSignedIn]);

  function retry() {
    setError("");
    setAttempt((n) => n + 1);
  }

  function saved() {
    setCreating(false);
    retry();
  }

  return (
    <main className="mx-auto w-full max-w-4xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold">Matters</h1>
      <DisclaimerBanner />
      {needsTerms && (
        <p>
          Accept the <Link className="underline" href="/terms">current research terms</Link> to
          see your matters.
        </p>
      )}
      {error && (
        <div className="space-y-2">
          <p role="alert" className="text-red-700 dark:text-red-300">{error}</p>
          <button type="button" className="rounded-lg border px-4 py-2" onClick={retry}>
            Try again
          </button>
        </div>
      )}
      {!matters && !error && !needsTerms && <p role="status">Loading your matters…</p>}
      {matters && matters.length > 0 && !creating && (
        <button
          type="button"
          className="rounded-lg border px-4 py-2 font-semibold"
          onClick={() => setCreating(true)}
        >
          New matter
        </button>
      )}
      {creating && <NewMatterForm onSaved={saved} onCancel={() => setCreating(false)} />}
      {matters && !(creating && matters.length === 0) && (
        <Board matters={matters} onNew={() => setCreating(true)} />
      )}
    </main>
  );
}

// Open matters above archived ones. The API sorts each group by last update, newest first. With
// no matters yet, one sentence on what a matter is and a button that starts one (US-02-B, T-80).
function Board({ matters, onNew }: { matters: Matter[]; onNew: () => void }) {
  if (matters.length === 0) {
    return (
      <div className="space-y-3 rounded-lg border p-4">
        <p>
          A matter keeps the research answers, cases, statutes, documents and notes about one
          legal situation together in one place.
        </p>
        <button
          type="button"
          className="rounded-lg bg-blue-700 px-5 py-3 font-semibold text-white"
          onClick={onNew}
        >
          Start a new matter
        </button>
      </div>
    );
  }
  const open = matters.filter((matter) => matter.status === "open");
  const archived = matters.filter((matter) => matter.status === "archived");
  return (
    <>
      {open.length > 0 && <MatterGroup id="open-matters" heading="Open" matters={open} />}
      {archived.length > 0 && (
        <MatterGroup id="archived-matters" heading="Archived" matters={archived} />
      )}
    </>
  );
}

function MatterGroup({ id, heading, matters }: { id: string; heading: string; matters: Matter[] }) {
  return (
    <section aria-labelledby={id} className="space-y-3">
      <h2 id={id} className="text-xl font-semibold">{heading}</h2>
      <ul className="space-y-3">
        {matters.map((matter) => (
          <MatterCard key={matter.id} matter={matter} />
        ))}
      </ul>
    </section>
  );
}

// One matter: its name, status, jurisdiction, tags and last-updated date.
function MatterCard({ matter }: { matter: Matter }) {
  return (
    <li className="space-y-2 rounded-lg border p-4">
      <h3 className="font-semibold wrap-break-word">
        <Link className="underline" href={`/matters/${encodeURIComponent(matter.id)}`}>
          {matter.name}
        </Link>
      </h3>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge>{matter.status === "open" ? "Open" : "Archived"}</Badge>
        {matter.jurisdiction && <Badge>{JURISDICTIONS[matter.jurisdiction]}</Badge>}
        {matter.tags.map((tag) => (
          <Badge key={tag}>{tag}</Badge>
        ))}
      </div>
      <p className="text-sm">
        Last updated{" "}
        <time dateTime={matter.updated_at}>
          {new Date(matter.updated_at).toLocaleDateString()}
        </time>
      </p>
    </li>
  );
}
