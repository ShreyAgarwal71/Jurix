"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiRequest } from "@/lib/api";
import { DisclaimerBanner } from "../components/disclaimer-banner";

type Intake = { query_id: string; jurisdiction: string; issue_category: string; description: string };

export default function ResearchPage() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const [jurisdiction, setJurisdiction] = useState("");
  const [category, setCategory] = useState("");
  const [description, setDescription] = useState("");
  const [saved, setSaved] = useState<Intake | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const length = Array.from(description.trim()).length;
  const valid = Boolean(jurisdiction && category && length >= 20 && length <= 2000);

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
        if (active) setError(e instanceof Error ? e.message : "Unable to check your account.");
      }
    }
    checkTerms();
    return () => { active = false; };
  }, [getToken, isLoaded, isSignedIn, router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!valid || saving) return;
    setSaving(true);
    setError("");
    try {
      const intake = await apiRequest("/intake", await getToken(), {
        method: "POST", body: JSON.stringify({ jurisdiction, issue_category: category, description }),
      });
      setSaved(intake);
    } catch (e) { setError(e instanceof Error ? e.message : "Unable to save intake."); }
    finally { setSaving(false); }
  }

  return (
    <main className="mx-auto w-full max-w-2xl space-y-6 px-6 py-10">
      <Link href="/" className="font-bold">Jurix</Link>
      <h1 className="text-3xl font-bold">Start your research</h1>
      <DisclaimerBanner />
      {error && <p role="alert" className="text-red-700 dark:text-red-300">{error}</p>}
      {!isLoaded && <p role="status">Loading…</p>}
      {isLoaded && !isSignedIn && <p><Link className="underline" href="/authentication/sign-in">Sign in</Link> to save a research request.</p>}
      {isSignedIn && !ready && !error && <p role="status">Checking your research terms…</p>}
      {ready && !saved && (
        <form onSubmit={submit} className="space-y-5">
          <div><label htmlFor="jurisdiction" className="block font-semibold">Jurisdiction</label>
            <select id="jurisdiction" required value={jurisdiction} onChange={e => setJurisdiction(e.target.value)} className="mt-2 w-full rounded-lg border p-3 bg-background">
              <option value="">Choose a jurisdiction</option><option value="US-IN">Indiana + federal law</option><option value="US-FED">Federal law only</option>
            </select>
          </div>
          <div><label htmlFor="category" className="block font-semibold">Issue category</label>
            <select id="category" required value={category} onChange={e => setCategory(e.target.value)} className="mt-2 w-full rounded-lg border p-3 bg-background">
              <option value="">Choose an issue category</option><option value="housing">Housing</option><option value="employment">Employment</option><option value="contracts">Contracts</option><option value="other">Other</option>
            </select>
          </div>
          <div><label htmlFor="description" className="block font-semibold">Describe your situation</label>
            <textarea id="description" required value={description} onChange={e => setDescription(e.target.value)} rows={6} aria-describedby="description-help" className="mt-2 w-full rounded-lg border p-3" />
            <p id="description-help" className="text-sm">{length}/2,000 characters. Use at least 20 characters; surrounding spaces do not count.</p>
          </div>
          {!jurisdiction && <p className="text-sm">Choose a jurisdiction to continue.</p>}
          {!category && <p className="text-sm">Choose an issue category to continue.</p>}
          <button disabled={!valid || saving} className="rounded-lg bg-blue-700 px-5 py-3 text-white disabled:opacity-50">{saving ? "Saving…" : "Save research request"}</button>
        </form>
      )}
      {saved && <section className="space-y-3" role="status"><h2 className="text-xl font-bold">Research request saved</h2><p>Scope: {saved.jurisdiction === "US-IN" ? "Indiana + federal law" : "Federal law only"} · {saved.issue_category}</p><p>{saved.description}</p><p>Fact extraction and cited answers are the next development step. No search has run yet.</p><button className="underline" onClick={() => { setSaved(null); setDescription(""); }}>Start another request</button></section>}
    </main>
  );
}
