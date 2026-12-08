"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { apiRequest } from "@/lib/api";
import { getSettings } from "@/lib/settings";
import { DisclaimerBanner } from "../components/disclaimer-banner";
import type { Jurisdiction, Urgency } from "@/lib/urgency";
import { UrgencyBanner } from "../components/urgency-banner";
import { ErrorNotice } from "../components/error-notice";
import { TopBarSlot } from "../components/site-shell";
import {
  Badge,
  Button,
  ButtonLink,
  EmptyState,
  Loading,
  PageHead,
  ResearchSteps,
  Textarea,
} from "@/app/components/ui";

type Intake = {
  query_id: string;
  jurisdiction: Jurisdiction;
  issue_category: string;
  description: string;
};

type Fact = {
  fact_id: string;
  text: string;
};

type Extraction = {
  query_id: string;
  status: "ready_for_review" | "needs_detail";
  facts: Fact[];
  clarifying_questions: string[];
  disclaimer: string;
  urgency: Urgency;
};

type Confirmation = {
  query_id: string;
  facts: Fact[];
  facts_status: "confirmed";
  facts_revision: number;
};

const MAX_FACT_LENGTH = 500;

const JURISDICTIONS: Partial<Record<string, string>> = {
  "US-IN": "Indiana + federal law",
  "US-FED": "Federal law only",
};

const CATEGORIES: Partial<Record<string, string>> = {
  housing: "Housing",
  employment: "Employment",
  contracts: "Contracts",
  other: "Other",
};

const EXAMPLES: {
  label: string;
  jurisdiction: Jurisdiction;
  category: string;
  description: string;
}[] = [
  {
    label: "My landlord kept my security deposit",
    jurisdiction: "US-IN",
    category: "housing",
    description:
      "I moved out of my apartment in Indianapolis six weeks ago and left it clean. My landlord has not returned my $900 security deposit or sent me a list of damages.",
  },
  {
    label: "My employer didn't pay my overtime",
    jurisdiction: "US-FED",
    category: "employment",
    description:
      "I work hourly at a warehouse and worked about 50 hours a week for the last two months. My paychecks only pay my regular rate for every hour, with no overtime.",
  },
  {
    label: "A gym won't let me cancel my contract",
    jurisdiction: "US-IN",
    category: "contracts",
    description:
      "I signed a one-year gym membership in Fort Wayne. I moved to another city and asked to cancel, but the gym says I must keep paying until the year ends.",
  },
];

type FailedStep = "account" | "intake" | "extraction" | "confirmation";

export default function ResearchPage() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const router = useRouter();

  const [ready, setReady] = useState(false);
  const [historyPaused, setHistoryPaused] = useState(false);
  const [jurisdiction, setJurisdiction] = useState("");
  const [defaultJurisdiction, setDefaultJurisdiction] = useState("");
  const [category, setCategory] = useState("");
  const [description, setDescription] = useState("");
  const [saved, setSaved] = useState<Intake | null>(null);
  const [facts, setFacts] = useState<Fact[]>([]);
  const [extracting, setExtracting] = useState(false);
  const [factsLoaded, setFactsLoaded] = useState(false);
  const [questions, setQuestions] = useState<string[]>([]);
  const [confirming, setConfirming] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [failedStep, setFailedStep] = useState<FailedStep | null>(null);
  const [needsDetail, setNeedsDetail] = useState(false);
  const [urgency, setUrgency] = useState<Urgency | null>(null);
  const [accountRetry, setAccountRetry] = useState(0);
  const formRef = useRef<HTMLFormElement>(null);

  const length = Array.from(description.trim()).length;
  const valid = Boolean(
    jurisdiction && category && length >= 20 && length <= 2000,
  );
  const busy = saving || extracting || confirming;

  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;

    let active = true;

    async function checkTerms() {
      try {
        const status = await apiRequest("/terms/status", await getToken());

        if (!active) return;

        if (!status.accepted) {
          router.replace("/terms");
          return;
        }

        try {
          const settings = await getSettings(await getToken());

          if (!active) return;

          setHistoryPaused(settings.history_paused === true);

          const saved = settings.default_jurisdiction ?? "";
          setDefaultJurisdiction(saved);
          setJurisdiction((current) => current || saved);
        } catch {}

        if (active) setReady(true);
      } catch (e) {
        if (active) {
          setError(
            e instanceof Error
              ? e
              : new Error(
                  "Your account could not be checked. Reload the page.",
                ),
          );
          setFailedStep("account");
        }
      }
    }

    void checkTerms();

    return () => {
      active = false;
    };
  }, [getToken, isLoaded, isSignedIn, router, accountRetry]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();

    if (!valid || saving) return;

    setSaving(true);
    setError(null);
    setFailedStep(null);

    try {
      const intake = await apiRequest("/intake", await getToken(), {
        method: "POST",
        body: JSON.stringify({
          jurisdiction,
          issue_category: category,
          description,
        }),
      });

      setSaved(intake);
      await loadFacts(intake.query_id);
    } catch (e) {
      setError(
        e instanceof Error
          ? e
          : new Error(
              "Your research request could not be saved. Check the form.",
            ),
      );
      setFailedStep("intake");
    } finally {
      setSaving(false);
    }
  }

  async function loadFacts(queryId: string) {
    setExtracting(true);
    setError(null);
    setFailedStep(null);
    setNeedsDetail(false);

    try {
      const result: Extraction = await apiRequest(
        `/intake/${encodeURIComponent(queryId)}/extract`,
        await getToken(),
        { method: "POST" },
      );

      setFacts(result.facts);
      setUrgency(result.urgency);
      setQuestions(result.clarifying_questions);
      setNeedsDetail(result.status === "needs_detail");
      setFactsLoaded(true);
    } catch (e) {
      setError(
        e instanceof Error
          ? e
          : new Error(
              "Facts could not be extracted. Reopen the research request.",
            ),
      );
      setFailedStep("extraction");
    } finally {
      setExtracting(false);
    }
  }

  async function confirmFacts() {
    if (
      !saved ||
      confirming ||
      !facts.length ||
      facts.some((fact) => !fact.text.trim())
    ) {
      return;
    }

    setConfirming(true);
    setFailedStep(null);
    setError(null);

    try {
      const result: Confirmation = await apiRequest(
        `/intake/${encodeURIComponent(saved.query_id)}/facts`,
        await getToken(),
        {
          method: "PUT",
          body: JSON.stringify({ facts }),
        },
      );

      setFacts(result.facts);
      setConfirmed(true);
    } catch (e) {
      setError(
        e instanceof Error
          ? e
          : new Error(
              "Your reviewed facts could not be saved. Check the facts.",
            ),
      );
      setFailedStep("confirmation");
    } finally {
      setConfirming(false);
    }
  }

  function backToForm() {
    setSaved(null);
    setQuestions([]);
    setNeedsDetail(false);
    setFacts([]);
    setFactsLoaded(false);
    setConfirmed(false);
    setFailedStep(null);
    setError(null);
    setUrgency(null);
  }

  function restart() {
    setJurisdiction(defaultJurisdiction);
    setCategory("");
    setDescription("");
    backToForm();
  }

  function retryFailedStep() {
    if (busy) return;

    switch (failedStep) {
      case "account":
        setError(null);
        setFailedStep(null);
        setAccountRetry((previous) => previous + 1);
        break;

      case "intake":
        if (!saved) formRef.current?.requestSubmit();
        break;

      case "extraction":
        if (saved) void loadFacts(saved.query_id);
        break;

      case "confirmation":
        void confirmFacts();
        break;
    }
  }

  return (
    <div className="jx-read mx-auto">
      {ready && (
        <TopBarSlot side="right">
          <Button disabled={busy} onClick={restart}>
            New search
          </Button>
        </TopBarSlot>
      )}

      {ready && <ResearchSteps current={saved ? 1 : 0} />}

      <PageHead
        title={saved ? "Review extracted facts" : "Start your research"}
        description={
          saved
            ? "Jurix read your description and pulled out these facts. Correct anything that's wrong; the search uses only what you confirm."
            : "Tell Jurix where you are and what happened. You'll check the facts before any law is searched."
        }
      />

      <div className="jx-stack">
        <DisclaimerBanner />

        {ready && historyPaused && (
          <aside role="status" className="jx-callout jx-callout-warning">
            <div>
              <p className="jx-callout-title">History recording is paused</p>
              <p>
                New requests stay out of Past searches and are removed when you
                start your next request. Save a request in a matter to keep it.
                You can resume recording in Settings.
              </p>
            </div>
          </aside>
        )}

        <ErrorNotice
          error={error}
          onRetry={failedStep ? retryFailedStep : undefined}
          retrying={busy}
        />

        {!isLoaded && <Loading label="Loading…" />}

        {isLoaded && !isSignedIn && (
          <EmptyState
            sentence="Sign in to save a research request."
            action="Sign in"
            href="/authentication/sign-in"
          />
        )}

        {isSignedIn && !ready && !error && (
          <Loading label="Checking your research terms…" />
        )}

        {ready && !saved && (
          <>
            <TopBarSlot side="left">
              <select
                id="jurisdiction"
                form="research-request"
                className="jx-scope-select"
                aria-label="Jurisdiction"
                required
                value={jurisdiction}
                onChange={(e) => setJurisdiction(e.target.value)}
              >
                <option value="">Jurisdiction</option>
                {Object.entries(JURISDICTIONS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>

              <select
                id="category"
                form="research-request"
                className="jx-scope-select"
                aria-label="Issue category"
                required
                value={category}
                onChange={(e) => setCategory(e.target.value)}
              >
                <option value="">Issue category</option>
                {Object.entries(CATEGORIES).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </TopBarSlot>

            <form
              id="research-request"
              ref={formRef}
              onSubmit={submit}
              className="jx-intake-box"
            >
              <textarea
                id="description"
                className="jx-intake-textarea"
                aria-label="Describe your situation"
                aria-describedby="description-count description-help"
                rows={2}
                placeholder="Describe your situation in plain language..."
                required
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />

              <div className="jx-intake-footer">
                <div className="jx-intake-tools">
                  <Link href="/documents" className="jx-upload-mini">
                    <svg
                      width="13"
                      height="13"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="1.75"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      aria-hidden="true"
                    >
                      <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
                    </svg>
                    Upload contract
                  </Link>

                  <span id="description-count" className="jx-char-hint">
                    {length} / 2,000
                  </span>
                </div>

                <button
                  type="submit"
                  className="jx-submit-circle"
                  aria-label={saving ? "Saving…" : "Save research request"}
                  disabled={!valid || saving}
                >
                  <svg
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                  >
                    <line x1="5" y1="12" x2="19" y2="12" />
                    <polyline points="12 5 19 12 12 19" />
                  </svg>
                </button>
              </div>
            </form>

            <p id="description-help" className="jx-intake-help">
              {!jurisdiction || !category
                ? "Choose a jurisdiction and an issue category above. "
                : ""}
              Use at least 20 characters, and leave out names and account
              numbers.
            </p>

            {!category && !description.trim() && (
              <section aria-labelledby="examples">
                <div className="jx-section-head">
                  <h2 id="examples" className="jx-section-title">
                    Not sure where to start? Try an example
                  </h2>
                </div>

                <ul className="jx-examples">
                  {EXAMPLES.map((example, index) => (
                    <li key={example.label}>
                      <button
                        type="button"
                        className="jx-example"
                        aria-labelledby={`example-${index}`}
                        aria-describedby={`example-${index}-text`}
                        onClick={() => {
                          setJurisdiction(example.jurisdiction);
                          setCategory(example.category);
                          setDescription(example.description);
                        }}
                      >
                        <span
                          id={`example-${index}`}
                          className="jx-example-title"
                        >
                          {example.label}
                        </span>

                        <span
                          id={`example-${index}-text`}
                          className="jx-example-text"
                        >
                          {example.description}
                        </span>

                        <span className="jx-example-foot">
                          <span className="jx-result-tag">
                            {CATEGORIES[example.category]}
                          </span>

                          <span className="jx-result-tag">
                            {JURISDICTIONS[example.jurisdiction]}
                          </span>
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </>
        )}

        {saved && (
          <section aria-label="Review extracted facts">
            {urgency && (
              <UrgencyBanner
                key={saved.query_id}
                queryId={saved.query_id}
                jurisdiction={saved.jurisdiction}
                urgency={urgency}
                onChanged={setUrgency}
              />
            )}

            <div className="jx-intake-box">
              <p className="jx-intake-textarea whitespace-pre-wrap wrap-break-word">
                {saved.description}
              </p>

              <div className="jx-intake-footer">
                <Badge tone="success">Research request saved</Badge>
              </div>
            </div>

            <p className="jx-visually-hidden">
              Scope: {JURISDICTIONS[saved.jurisdiction] ?? saved.jurisdiction} ·{" "}
              {CATEGORIES[saved.issue_category] ?? saved.issue_category}
            </p>

            <div className="jx-facts-strip" aria-hidden="true">
              <span className="jx-fact-pill">
                <span className="jx-fact-label">Jurisdiction</span>
                <span className="jx-fact-value">
                  {JURISDICTIONS[saved.jurisdiction] ?? saved.jurisdiction}
                </span>
              </span>

              <span className="jx-fact-pill">
                <span className="jx-fact-label">Issue</span>
                <span className="jx-fact-value">
                  {CATEGORIES[saved.issue_category] ?? saved.issue_category}
                </span>
              </span>
            </div>

            <article
              className="jx-answer-card jx-stack"
              aria-label="Extracted facts"
            >
              <div className="jx-answer-header">
                <span className="jx-answer-label">Extracted facts</span>
              </div>

              {!needsDetail && (
                <p className="jx-small jx-muted">
                  These statements were extracted from your description and may
                  contain mistakes. Edit or delete rows, then confirm to save
                  your reviewed facts. No search has run.
                </p>
              )}

              {extracting && <Loading label="Extracting facts…" />}

              {questions.length > 0 && (
                <div role="status" className="jx-callout">
                  <div>
                    <strong>Please add more detail in a new request:</strong>

                    <ul className="jx-bullets">
                      {questions.map((question, index) => (
                        <li key={index}>{question}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}

              {facts.length > 0 && (
                <p id="fact-help" className="jx-hint">
                  Each fact can be up to {MAX_FACT_LENGTH} characters.
                </p>
              )}

              {facts.map((fact, index) => (
                <div key={fact.fact_id} className="jx-field">
                  <div className="jx-spread">
                    <label
                      htmlFor={`fact-${fact.fact_id}`}
                      className="jx-label"
                    >
                      Fact {index + 1}
                    </label>

                    <Button
                      small
                      variant="ghost"
                      disabled={confirming || confirmed}
                      aria-label={`Delete fact ${index + 1}`}
                      onClick={() => {
                        setFacts((current) =>
                          current.filter(
                            (item) => item.fact_id !== fact.fact_id,
                          ),
                        );
                      }}
                    >
                      Delete
                    </Button>
                  </div>

                  <Textarea
                    id={`fact-${fact.fact_id}`}
                    value={fact.text}
                    maxLength={MAX_FACT_LENGTH}
                    aria-describedby="fact-help"
                    disabled={confirming || confirmed}
                    onChange={(e) => {
                      const text = e.target.value;

                      setFacts((current) =>
                        current.map((item) =>
                          item.fact_id === fact.fact_id
                            ? { ...item, text }
                            : item,
                        ),
                      );
                    }}
                    rows={2}
                    className="min-h-0"
                  />
                </div>
              ))}

              {factsLoaded && questions.length === 0 && facts.length === 0 && (
                <EmptyState sentence="No facts remain. Choose Edit details to add more about your situation." />
              )}

              {confirmed && (
                <p role="status" className="jx-callout jx-callout-success">
                  Reviewed facts saved.
                </p>
              )}

              <div className="jx-answer-footer">
                <span className="jx-actions">
                  <Button variant="ghost" disabled={busy} onClick={backToForm}>
                    Edit details
                  </Button>

                  <Button variant="ghost" disabled={busy} onClick={restart}>
                    Restart
                  </Button>
                </span>

                {factsLoaded && questions.length === 0 && !confirmed && (
                  <Button
                    variant="primary"
                    disabled={
                      confirming ||
                      !facts.length ||
                      facts.some((fact) => !fact.text.trim())
                    }
                    onClick={confirmFacts}
                  >
                    {confirming ? "Saving facts…" : "Confirm reviewed facts"}
                  </Button>
                )}

                {confirmed && (
                  <ButtonLink
                    variant="primary"
                    href={`/research/results?query_id=${encodeURIComponent(saved.query_id)}`}
                  >
                    Search for relevant law →
                  </ButtonLink>
                )}
              </div>
            </article>
          </section>
        )}
      </div>
    </div>
  );
}
