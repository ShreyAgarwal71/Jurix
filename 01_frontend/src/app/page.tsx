"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";
import { getSettings, updateSettings } from "@/lib/settings";
import { getMatters, type Matter } from "@/lib/matters";
import {
  OUTCOMES,
  historyHref,
  loadHistory,
  scopeLabel,
  type HistoryEntry,
} from "@/lib/research-history";
import { Badge, ButtonLink, Callout, PageHead } from "./components/ui";
import { AccountDeletedNotice } from "./components/account-deleted-notice";
import { AdminLinks } from "./components/admin-links";
import { DisclaimerBanner } from "./components/disclaimer-banner";
import { Walkthrough } from "./components/walkthrough";

export default function Home() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [displayName, setDisplayName] = useState<string | null>(null);
  const [touring, setTouring] = useState(false);
  const [recent, setRecent] = useState<HistoryEntry[] | null>(null);
  const [matters, setMatters] = useState<Matter[] | null>(null);

  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;
    let active = true;
    async function load() {
      try {
        const settings = await getSettings(await getToken());
        if (!active) return;
        setDisplayName(settings.display_name);
        setTouring(settings.walkthrough_seen === false);
      } catch {
        if (active) setDisplayName(null);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken, isLoaded, isSignedIn]);

  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;
    let active = true;
    async function load() {
      const token = await getToken();
      const [history, saved] = await Promise.allSettled([loadHistory(token), getMatters(token)]);
      if (!active) return;
      setRecent(history.status === "fulfilled" ? history.value.queries.slice(0, 3) : []);
      setMatters(
        saved.status === "fulfilled" && Array.isArray(saved.value)
          ? saved.value.filter((matter) => matter.status === "open").slice(0, 3)
          : [],
      );
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken, isLoaded, isSignedIn]);

  // Closes the walkthrough and saves that it was seen, so it is not shown on later visits.
  async function closeTour() {
    setTouring(false);
    try {
      await updateSettings(await getToken(), { walkthrough_seen: true });
    } catch {}
  }

  if (!isSignedIn) {
    return (
      <>
        <AccountDeletedNotice />
        <PageHead
          title="Start with your situation. Understand the sources."
          description="Jurix explains statutes and court opinions in plain language, with a citation on every sentence, so you can check the original sources yourself."
        />
        <div className="jx-stack">
          <DisclaimerBanner />
          <p className="jx-small jx-muted">
            Jurix is not a lawyer. It cannot recommend what you should do or
            guarantee that a source is current.
          </p>
          <nav className="jx-actions" aria-label="Get started">
            <ButtonLink variant="primary" href="/authentication/sign-up">
              Create account
            </ButtonLink>
          </nav>
        </div>
        <section className="jx-grid jx-grid-3 jx-section" aria-label="How research works">
          {HOW_IT_WORKS.map((step) => (
            <div key={step.title} className={`jx-tile jx-tile-static jx-tile-${step.tone}`}>
              <h2 className="jx-tile-title">{step.title}</h2>
              <p className="jx-small jx-muted">{step.text}</p>
            </div>
          ))}
        </section>
      </>
    );
  }

  return (
    <>
      <AccountDeletedNotice />
      <PageHead
        title={displayName ? `Welcome back, ${displayName}.` : "What would you like to do?"}
        description="Every main task is one click from here."
      />
      <div className="jx-stack">
        <DisclaimerBanner />
        <nav className="jx-grid jx-grid-3" aria-label="Get started">
          {ACTIONS.map((action) => (
            <Link
              key={action.href}
              href={action.href}
              data-tour={action.tour}
              aria-label={action.title}
              className={`jx-tile jx-tile-action jx-tile-${action.tone}`}
            >
              <span className="jx-tile-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
                  {action.icon}
                </svg>
              </span>
              <span className="jx-tile-body">
                <h2 className="jx-tile-title">{action.title}</h2>
                <p className="jx-tile-desc">{action.text}</p>
              </span>
              <span className="jx-tile-meta">
                <span>{action.meta}</span>
                <span className="jx-tile-go" aria-hidden="true">↗</span>
              </span>
            </Link>
          ))}
        </nav>
      </div>

      <div className="jx-grid jx-split jx-section">
        <section aria-labelledby="recent-heading" className="jx-stack-sm">
          <div className="jx-spread">
            <h2 id="recent-heading">Recent research</h2>
            <Link href="/research/history" className="jx-link jx-small">
              All past searches
            </Link>
          </div>
          {recent === null ? null : recent.length === 0 ? (
            <div className="jx-empty">
              <p>You have no research yet.</p>
              <ButtonLink href="/research" small>
                Describe your situation
              </ButtonLink>
            </div>
          ) : (
            <ul className="jx-list">
              {recent.map((entry) => (
                <li key={entry.query_id} className="jx-spread flex-nowrap items-start">
                  <div className="min-w-0 flex-1">
                    <Link href={historyHref(entry)} className="jx-link wrap-break-word">
                      {entry.description_first_line || entry.description}
                    </Link>
                    <p className="jx-xs jx-muted">{scopeLabel(entry.jurisdiction, entry.issue_category)}</p>
                  </div>
                  <Badge
                    tone={
                      entry.outcome === "answered"
                        ? "success"
                        : entry.outcome === "no_answer"
                          ? "warning"
                          : "neutral"
                    }
                  >
                    {OUTCOMES[entry.outcome] ?? entry.outcome}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </section>
        <section aria-labelledby="active-heading" className="jx-stack-sm">
          <div className="jx-spread">
            <h2 id="active-heading">Active matters</h2>
            <Link href="/matters" className="jx-link jx-small">
              All matters
            </Link>
          </div>
          {matters !== null && matters.length === 0 && (
            <p className="jx-small jx-muted">
              No open matters. Save a result or an answer as a matter to keep it here.
            </p>
          )}
          {matters?.map((matter) => (
            <Link
              key={matter.id}
              href={`/matters/${encodeURIComponent(matter.id)}`}
              className="jx-card-link"
            >
              <div className="jx-card jx-stack-sm">
                <h3 className="jx-card-title wrap-break-word">{matter.name}</h3>
                <p className="jx-xs jx-muted">
                  Updated {new Date(matter.updated_at).toLocaleDateString()}
                </p>
              </div>
            </Link>
          ))}
          <Callout tone="brass" title="New to Jurix?">
            <p className="jx-small">
              The walkthrough highlights each of these buttons. Restart it any time from Settings.
            </p>
          </Callout>
        </section>
      </div>
      <div className="jx-section">
        <AdminLinks />
      </div>
      {touring && <Walkthrough onClose={closeTour} />}
    </>
  );
}

const ACTIONS = [
  {
    href: "/research",
    tour: "start-research",
    title: "Start research",
    text: "Describe your situation and find the statutes and cases that apply, with a source on every sentence.",
    meta: "Indiana + federal law",
    icon: <><circle cx="11" cy="11" r="7" /><line x1="21" y1="21" x2="16.65" y2="16.65" /></>,
    tone: "blue",
  },
  {
    href: "/research/results",
    tour: "research-results",
    title: "Your research results",
    text: "Go back to the sources and answers from your latest search.",
    meta: "Latest search",
    icon: <><path d="M9 11l3 3L22 4" /><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11" /></>,
    tone: "mint",
  },
  {
    href: "/documents",
    tour: undefined,
    title: "Upload a document",
    text: "Add a lease, terms of service or offer letter and get each clause explained in plain language.",
    meta: "PDF, DOCX or TXT",
    icon: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" /><polyline points="14 2 14 8 20 8" /><line x1="12" y1="18" x2="12" y2="12" /><polyline points="9 15 12 12 15 15" /></>,
    tone: "butter",
  },
];

const HOW_IT_WORKS = [
  { title: "Set your scope", text: "Pick a jurisdiction and topic.", tone: "blue" },
  { title: "Describe the situation", text: "Review the facts Jurix pulls out.", tone: "mint" },
  { title: "Check the evidence", text: "Every sentence links to its source.", tone: "butter" },
];
