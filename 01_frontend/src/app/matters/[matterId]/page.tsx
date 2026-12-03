"use client";

import { ErrorNotice } from "@/app/components/error-notice";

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
import { LoadAndCopyAllSources } from "../../components/source-citations";
import { Loading } from "../../components/ui";
import { loadMatterCitations, matterHasSources } from "@/lib/matter-export";

// One matter's page (US-01-F, US-04-F and US-03-F): its details from GET /matters/{id}, the edit
// form, the request it was saved from, its saved items and its notes, or "Matter not found" for a
// matter that is missing or belongs to another account.

// What the last load found, kept with its id so another matter's details never stay on screen.
type LoadResult = {
  id: string;
  matter?: Matter;
  error?: Error | string;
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
          setResult({ id: matterId, notFound: true, error: e });
        } else if (e instanceof ApiError && e.code === "terms_acceptance_required") {
          setResult({ id: matterId, needsTerms: true, error: e });
        } else {
          setResult({
            id: matterId,
            error: e instanceof Error ? e : "Unable to load this matter. Reload the page or check your input.",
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
    <div className="jx-stack">
      <nav aria-label="Breadcrumb" className="jx-breadcrumb mb-0">
        <span aria-hidden="true">← </span>
        <Link href="/matters">Back to matters</Link>
      </nav>
      {!current && <Loading label="Loading your matter…" />}
      {current?.notFound && (
        <section className="jx-card jx-stack-sm">
          <h1>Matter not found</h1>
          <p className="jx-small jx-muted">
            This matter is unavailable or isn&apos;t accessible to your account.
          </p>
          <Link className="jx-btn jx-btn-primary self-start" href="/matters">
            Your matters
          </Link>
        </section>
      )}
      {current?.needsTerms && (
        <p className="jx-callout">
          Accept the <Link className="jx-link" href="/terms">current research terms</Link> to
          see this matter.
        </p>
      )}
      {current?.error && (
        <div className="jx-stack-sm">
          <ErrorNotice error={current.error} onRetry={retry} />
        </div>
      )}
      {current?.matter && (
        <>
          <MatterDetails matter={current.matter} />
          <DisclaimerBanner />
          <div className="jx-grid jx-split items-start">
            <div className="jx-stack">
              {current.matter.research_query_id && (
                <SavedRequest
                  key={current.matter.research_query_id}
                  queryId={current.matter.research_query_id}
                />
              )}
              <MatterItems key={`items-${current.matter.id}`} matterId={current.matter.id} />
            </div>
            <div className="jx-stack">
              <EditMatterForm key={current.matter.id} matter={current.matter} onSaved={saved} />
              <MatterNotes key={`notes-${current.matter.id}`} matterId={current.matter.id} />
            </div>
          </div>
        </>
      )}
      {!current?.matter && <DisclaimerBanner />}
    </div>
  );
}

function MatterDetails({ matter }: { matter: Matter }) {
  const { getToken } = useAuth();
  const [noSources, setNoSources] = useState(false);

  useEffect(() => {
    let active = true;
    async function check() {
      try {
        const has = await matterHasSources(await getToken(), matter.id);
        if (active) setNoSources(!has);
      } catch {}
    }
    check();
    return () => { active = false; };
  }, [getToken, matter.id]);

  return (
    <section className="jx-page-head mb-0">
      <div className="jx-stack-sm min-w-0">
        <h1 className="wrap-break-word">{matter.name}</h1>
        <div className="jx-row">
          <Badge tone={matter.status === "open" ? "success" : "neutral"}>
            {matter.status === "open" ? "Open" : "Archived"}
          </Badge>
          {matter.jurisdiction && <Badge>{JURISDICTIONS[matter.jurisdiction]}</Badge>}
          {matter.tags.map((tag) => (
            <Badge key={tag}>{tag}</Badge>
          ))}
        </div>
        {matter.description && (
          <p className="whitespace-pre-wrap wrap-break-word">{matter.description}</p>
        )}
        <p className="jx-xs jx-muted">
          Last updated{" "}
          <time dateTime={matter.updated_at}>
            {new Date(matter.updated_at).toLocaleDateString()}
          </time>
        </p>
      </div>
      <div className="jx-actions items-start">
        <LoadAndCopyAllSources
          load={async () => loadMatterCitations(await getToken(), matter.id)}
          empty={noSources}
        />
        <Link className="jx-btn jx-btn-primary" href={`/matters/${encodeURIComponent(matter.id)}/export`}>
          Export
        </Link>
      </div>
    </section>
  );
}
