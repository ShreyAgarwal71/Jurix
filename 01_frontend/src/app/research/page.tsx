"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { apiRequest } from "@/lib/api";
import { getSettings } from "@/lib/settings";
import { DisclaimerBanner } from "../components/disclaimer-banner";
import type { Jurisdiction, Urgency } from "@/lib/urgency";
import { UrgencyBanner } from "../components/urgency-banner";
import { ErrorNotice } from "../components/error-notice";

type Intake = {
  query_id: string;
  jurisdiction: Jurisdiction;
  issue_category: string;
  description: string;
};
type Fact = { fact_id: string; text: string };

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

// The server's limit for one fact (FactText in 02_backend/app/schemas/extraction.py). The
// textareas' maxLength counts UTF-16 units, never fewer than the server's characters (code
// points), so it is never looser than the server.
const MAX_FACT_LENGTH = 500;
// The Issue category dropdown's options, and the label the scope line shows for a stored value.
const CATEGORIES: Partial<Record<string, string>> = {
  housing: "Housing",
  employment: "Employment",
  contracts: "Contracts",
  other: "Other",
};
// The example situations on the empty form (US-02-B, T-80). A click fills the form, and every
// field stays editable.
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
  const length = Array.from(description.trim()).length;
  const valid = Boolean(
    jurisdiction && category && length >= 20 && length <= 2000,
  );
  // The buttons under the review wait while a request is in flight.
  const busy = saving || extracting || confirming;
  const [urgency, setUrgency] = useState<Urgency | null>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const [accountRetry, setAccountRetry] = useState(0);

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
    checkTerms();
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
    )
      return;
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

  // Shows the form again, fields untouched; saving it then makes a new request.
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

  function retryFailedStep() {
    if (busy) return;

    switch (failedStep) {
      case "account":
        setError(null);
        setFailedStep(null);
        setAccountRetry((previous) => previous + 1);
        break;

      case "intake":
        if (!saved) {
          formRef.current?.requestSubmit();
        }
        break;

      case "extraction":
        if (saved) {
          void loadFacts(saved.query_id);
        }
        break;

      case "confirmation":
        void confirmFacts();
        break;
    }
  }

  return (
    <main className="mx-auto w-full max-w-2xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold">Start your research</h1>
      <DisclaimerBanner />
      <ErrorNotice
        error={error}
        onRetry={failedStep ? retryFailedStep : undefined}
        retrying={busy}
      />
      {!isLoaded && <p role="status">Loading…</p>}
      {isLoaded && !isSignedIn && (
        <p>
          <Link className="underline" href="/authentication/sign-in">
            Sign in
          </Link>{" "}
          to save a research request.
        </p>
      )}
      {isSignedIn && !ready && !error && (
        <p role="status">Checking your research terms…</p>
      )}
      {ready && !saved && (
        <form ref={formRef} onSubmit={submit} className="space-y-5">
          {!category && !description.trim() && (
            <section aria-labelledby="examples" className="space-y-2">
              <h2 id="examples" className="font-semibold">
                Not sure where to start? Try an example
              </h2>
              <ul className="flex flex-col gap-2">
                {EXAMPLES.map((example) => (
                  <li key={example.label}>
                    <button
                      type="button"
                      className="w-full rounded-lg border px-4 py-3 text-left"
                      onClick={() => {
                        setJurisdiction(example.jurisdiction);
                        setCategory(example.category);
                        setDescription(example.description);
                      }}
                    >
                      {example.label}
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}
          <div>
            <label htmlFor="jurisdiction" className="block font-semibold">
              Jurisdiction
            </label>
            <select
              id="jurisdiction"
              required
              value={jurisdiction}
              onChange={(e) => setJurisdiction(e.target.value)}
              className="mt-2 w-full rounded-lg border p-3 bg-background"
            >
              <option value="">Choose a jurisdiction</option>
              <option value="US-IN">Indiana + federal law</option>
              <option value="US-FED">Federal law only</option>
            </select>
          </div>
          <div>
            <label htmlFor="category" className="block font-semibold">
              Issue category
            </label>
            <select
              id="category"
              required
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="mt-2 w-full rounded-lg border p-3 bg-background"
            >
              <option value="">Choose an issue category</option>
              {Object.entries(CATEGORIES).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="description" className="block font-semibold">
              Describe your situation
            </label>
            <textarea
              id="description"
              required
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={6}
              aria-describedby="description-help"
              className="mt-2 w-full rounded-lg border p-3"
            />
            <p id="description-help" className="text-sm">
              {length}/2,000 characters. Use at least 20 characters; surrounding
              spaces do not count.
            </p>
          </div>
          {!jurisdiction && (
            <p className="text-sm">Choose a jurisdiction to continue.</p>
          )}
          {!category && (
            <p className="text-sm">Choose an issue category to continue.</p>
          )}
          <button
            disabled={!valid || saving}
            className="rounded-lg bg-blue-700 px-5 py-3 text-white disabled:opacity-50"
          >
            {saving ? "Saving…" : "Save research request"}
          </button>
        </form>
      )}
      {saved && (
        <section className="space-y-4">
          <h2 className="text-xl font-bold">Research request saved</h2>
          <p>
            Scope:{" "}
            {saved.jurisdiction === "US-IN"
              ? "Indiana + federal law"
              : "Federal law only"}{" "}
            · {CATEGORIES[saved.issue_category] ?? saved.issue_category}
          </p>
          <p>{saved.description}</p>
          {urgency && (
            <UrgencyBanner
              key={saved.query_id}
              queryId={saved.query_id}
              jurisdiction={saved.jurisdiction}
              urgency={urgency}
              onChanged={setUrgency}
            />
          )}
          {!needsDetail && (
            <>
              <h3 className="text-lg font-semibold">Review extracted facts</h3>
              <p>
                These statements were extracted from your description and may
                contain mistakes. Edit or delete rows, then confirm to save your
                reviewed facts. No search has run.
              </p>
            </>
          )}
          {extracting && <p role="status">Extracting facts…</p>}
          {/* Keyed by index: the model can repeat a question, and this list never reorders. */}
          {questions.length > 0 && (
            <div role="status">
              <p>Please add more detail in a new request:</p>
              <ul className="list-disc pl-5">
                {questions.map((question, index) => (
                  <li key={index}>{question}</li>
                ))}
              </ul>
            </div>
          )}
          {facts.length > 0 && (
            <p id="fact-help" className="text-sm">
              Each fact can be up to {MAX_FACT_LENGTH} characters.
            </p>
          )}
          {facts.map((fact, index) => (
            <div key={fact.fact_id} className="space-y-2">
              <label
                htmlFor={`fact-${fact.fact_id}`}
                className="block font-semibold"
              >
                Fact {index + 1}
              </label>
              <textarea
                id={`fact-${fact.fact_id}`}
                value={fact.text}
                maxLength={MAX_FACT_LENGTH}
                aria-describedby="fact-help"
                disabled={confirming || confirmed}
                onChange={(e) => {
                  const text = e.target.value;
                  setFacts((current) =>
                    current.map((item) =>
                      item.fact_id === fact.fact_id ? { ...item, text } : item,
                    ),
                  );
                }}
                rows={2}
                className="w-full rounded-lg border p-3"
              />
              <button
                type="button"
                disabled={confirming || confirmed}
                aria-label={`Delete fact ${index + 1}`}
                className="underline disabled:opacity-50"
                onClick={() => {
                  setFacts((current) =>
                    current.filter((item) => item.fact_id !== fact.fact_id),
                  );
                }}
              >
                Delete
              </button>
            </div>
          ))}
          {factsLoaded && questions.length === 0 && facts.length === 0 && (
            <p>
              No facts remain. Choose Edit details to add more about your
              situation.
            </p>
          )}
          {factsLoaded && questions.length === 0 && !confirmed && (
            <button
              type="button"
              disabled={
                confirming ||
                !facts.length ||
                facts.some((fact) => !fact.text.trim())
              }
              className="rounded-lg bg-blue-700 px-5 py-3 text-white disabled:opacity-50"
              onClick={confirmFacts}
            >
              {confirming ? "Saving facts…" : "Confirm reviewed facts"}
            </button>
          )}
          {confirmed && (
            <div className="space-y-3">
              <p role="status">Reviewed facts saved.</p>
              <Link
                className="inline-block rounded-lg bg-blue-700 px-5 py-3 text-white"
                href={`/research/results?query_id=${encodeURIComponent(saved.query_id)}`}
              >
                Search for relevant law →
              </Link>
            </div>
          )}
          <div className="flex gap-4">
            <button
              type="button"
              disabled={busy}
              className="underline disabled:opacity-50"
              onClick={backToForm}
            >
              Edit details
            </button>
            <button
              type="button"
              disabled={busy}
              className="underline disabled:opacity-50"
              onClick={() => {
                setJurisdiction(defaultJurisdiction);
                setCategory("");
                setDescription("");
                backToForm();
              }}
            >
              Restart
            </button>
          </div>
        </section>
      )}
    </main>
  );
}
