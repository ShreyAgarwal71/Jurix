"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiError, apiRequest } from "@/lib/api";
import { DisclaimerBanner } from "../components/disclaimer-banner";

type Intake = {
  query_id: string;
  jurisdiction: string;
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
};
type Confirmation = {
  query_id: string;
  facts: Fact[];
  facts_status: "confirmed";
  facts_revision: number;
};

export default function ResearchPage() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const [jurisdiction, setJurisdiction] = useState("");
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
  const [error, setError] = useState("");
  const [needsDetail, setNeedsDetail] = useState(false);
  const length = Array.from(description.trim()).length;
  const valid = Boolean(
    jurisdiction && category && length >= 20 && length <= 2000,
  );
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [answering, setAnswering] = useState(false);
  const [flagged, setFlagged] = useState(false);

  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;
    let active = true;
    async function checkTerms() {
      try {
        const status = await apiRequest("/terms/status", await getToken());
        if (!active) return;
        if (!status.accepted) router.replace("/terms");
        else setReady(true);
      } catch (e) {
        if (active)
          setError(
            e instanceof Error ? e.message : "Unable to check your account.",
          );
      }
    }
    checkTerms();
    return () => {
      active = false;
    };
  }, [getToken, isLoaded, isSignedIn, router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!valid || saving) return;
    setSaving(true);
    setError("");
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
      setError(e instanceof Error ? e.message : "Unable to save intake.");
    } finally {
      setSaving(false);
    }
  }

  async function loadFacts(queryId: string) {
    setExtracting(true);
    setError("");
    setNeedsDetail(false);
    try {
      const result: Extraction = await apiRequest(
        `/intake/${encodeURIComponent(queryId)}/extract`,
        await getToken(),
        { method: "POST" },
      );
      setFacts(result.facts);
      setQuestions(result.clarifying_questions);
      setNeedsDetail(result.status === "needs_detail");
      setFactsLoaded(true);
    } catch (e) {
      // 422: the description was too vague for facts (description_needs_detail). The message
      // asks for a new request, so the review text and Retry make no sense.
      if (e instanceof ApiError && e.status === 422) setNeedsDetail(true);
      setError(
        e instanceof Error ? e.message : "Unable to extract facts. Try again.",
      );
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
    setError("");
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
          ? e.message
          : "Unable to save reviewed facts. Try again.",
      );
    } finally {
      setConfirming(false);
    }
  }

  async function loadAnswer() {
    if (!saved || answering) return;
    setAnswering(true);
    setError("");
    setFlagged(false);
    try {
      const result: Answer = await apiRequest(
        `/intake/${encodeURIComponent(saved.query_id)}/answer`,
        await getToken(),
        { method: "POST" },
      );
      setAnswer(result);
    } catch (e) {
      if (e instanceof ApiError && e.code === "advice_language_detected")
        setFlagged(true);
      else
        setError(
          e instanceof Error
            ? e.message
            : "Unable to generate an answer. Try again.",
        );
    } finally {
      setAnswering(false);
    }
  }

  return (
    <main className="mx-auto w-full max-w-2xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold">Start your research</h1>
      {!answer && <DisclaimerBanner />}
      {error && (
        <p role="alert" className="text-red-700 dark:text-red-300">
          {error}
        </p>
      )}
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
        <form onSubmit={submit} className="space-y-5">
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
              <option value="housing">Housing</option>
              <option value="employment">Employment</option>
              <option value="contracts">Contracts</option>
              <option value="other">Other</option>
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
            · {saved.issue_category}
          </p>
          <p>{saved.description}</p>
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
          {!factsLoaded && !extracting && !needsDetail && (
            <button
              type="button"
              className="underline"
              onClick={() => loadFacts(saved.query_id)}
            >
              Retry extraction
            </button>
          )}
          {questions.length > 0 && (
            <div role="status">
              <p>Please add more detail in a new request:</p>
              <ul className="list-disc pl-5">
                {questions.map((question) => (
                  <li key={question}>{question}</li>
                ))}
              </ul>
            </div>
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
              No facts remain. Start another request and add details about your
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
                href={`/research/results?query_id=${encodeURIComponent(saved.query_id)}`}
                className="inline-block rounded-lg bg-blue-700 px-5 py-3 text-white"
              >
                Search relevant law
              </Link>
            </div>
          )}
          {flagged && (
            <section
              role="alert"
              aria-label="Answer flagged"
              className="space-y-1 border-l-4 border-red-700 bg-red-50 p-4 text-red-950 dark:bg-red-950/30 dark:text-red-50"
            >
              <h3 className="font-bold">Answer flagged and held back</h3>
              <p>
                Jurix's check found wording that tells the reader what to do, so
                this answer was not shown. Jurix explains what the law says and
                does not give directions. You can try again.
              </p>
            </section>
          )}
          {answer && (
            <section className="space-y-4" aria-label="Answer">
              <h3 className="text-lg font-semibold">Answer</h3>
              <p className="text-xs font-bold uppercase tracking-wide">
                AI-generated summary, check it against the quoted sources
              </p>
              <CitedAnswer
                answer={answer.answer}
                citations={answer.citations}
              />
            </section>
          )}
          <button
            disabled={saving || extracting || confirming}
            className="underline disabled:opacity-50"
            onClick={() => {
              setSaved(null);
              setQuestions([]);
              setNeedsDetail(false);
              setFacts([]);
              setFactsLoaded(false);
              setConfirmed(false);
              setError("");
              setFlagged(false);
            }}
          >
            Start another request
          </button>
        </section>
      )}
    </main>
  );
}
