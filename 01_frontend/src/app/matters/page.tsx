"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import { getMatters, JURISDICTIONS, type Matter } from "@/lib/matters";
import { Badge } from "../components/badge";
import { MatterMenu } from "./matter-menu";
import { NewMatterForm } from "./new-matter-form";
import { Loading, PageHead } from "../components/ui";

// The matter board (US-01-F, T-56): one card per matter from GET /matters, open matters first and
// archived matters listed below them, with the "New matter" form above the cards.

export default function MattersPage() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [matters, setMatters] = useState<Matter[] | null>(null);
  const [error, setError] = useState<Error | string | null>(null);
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
        setError(e instanceof Error ? e : "Unable to load your matters. Reload the page or check your input.");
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
    <>
      <PageHead
        title="Matters"
        description="Your saved answers, sources, documents and notes, grouped by situation. Open a matter to add notes or export it."
        actions={
          matters &&
          matters.length > 0 &&
          !creating && (
            <button
              type="button"
              className="jx-btn jx-btn-primary"
              onClick={() => setCreating(true)}
            >
              New matter
            </button>
          )
        }
      />
      <div className="jx-stack">
        {needsTerms && (
          <p className="jx-callout">
            Accept the <Link className="jx-link" href="/terms">current research terms</Link> to
            see your matters.
          </p>
        )}
        {error && (
          <div className="jx-stack-sm">
            <ErrorNotice error={error} onRetry={retry} />
          </div>
        )}
        {!matters && !error && !needsTerms && <Loading label="Loading your matters…" />}
        {creating && <NewMatterForm onSaved={saved} onCancel={() => setCreating(false)} />}
        {matters && !(creating && matters.length === 0) && (
          <Board matters={matters} onNew={() => setCreating(true)} onChanged={retry} />
        )}
      </div>
    </>
  );
}

// Open matters above archived ones. The API sorts each group by last update, newest first. With
// no matters yet, one sentence on what a matter is and a button that starts one (US-02-B, T-80).
function Board({ matters, onNew, onChanged }: { matters: Matter[]; onNew: () => void; onChanged: () => void }) {
  if (matters.length === 0) {
    return (
      <div className="jx-empty">
        <p>
          A matter keeps the research answers, cases, statutes, documents and notes about one
          legal situation together in one place.
        </p>
        <button
          type="button"
          className="jx-btn jx-btn-primary"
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
      {open.length > 0 && <MatterGroup id="open-matters" heading="Open" matters={open} onChanged={onChanged} />}
      {archived.length > 0 && (
        <MatterGroup id="archived-matters" heading="Archived" matters={archived} onChanged={onChanged} />
      )}
    </>
  );
}

function MatterGroup({ id, heading, matters, onChanged }: { id: string; heading: string; matters: Matter[]; onChanged: () => void }) {
  return (
    <section aria-labelledby={id} className="jx-stack">
      <h2 id={id}>{heading}</h2>
      <ul className="jx-grid jx-grid-2">
        {matters.map((matter) => (
          <MatterCard key={matter.id} matter={matter} onChanged={onChanged} />
        ))}
      </ul>
    </section>
  );
}

// One matter: its name, status, jurisdiction, tags and last-updated date.
function MatterCard({ matter, onChanged }: { matter: Matter; onChanged: () => void }) {
  return (
    <li className="jx-card jx-card-click jx-matter-card jx-stack-sm">
      <MatterMenu matter={matter} onChanged={onChanged} />
      <h3 className="jx-card-title wrap-break-word">
        <Link className="jx-card-open" href={`/matters/${encodeURIComponent(matter.id)}`}>
          {matter.name}
        </Link>
      </h3>
      <div className="jx-row">
        <span className="jx-visually-hidden">{matter.status === "open" ? "Open" : "Archived"}</span>
        {matter.jurisdiction && <Badge>{JURISDICTIONS[matter.jurisdiction]}</Badge>}
        {matter.tags.map((tag) => (
          <Badge key={tag}>{tag}</Badge>
        ))}
      </div>
      <p className="jx-xs jx-muted">
        Last updated{" "}
        <time dateTime={matter.updated_at}>
          {new Date(matter.updated_at).toLocaleDateString()}
        </time>
      </p>
    </li>
  );
}
