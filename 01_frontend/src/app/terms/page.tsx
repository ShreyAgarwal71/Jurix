"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiRequest } from "@/lib/api";
import { DisclaimerBanner } from "../components/disclaimer-banner";

type Terms = { version: string; content: string };

export default function TermsPage() {
  const { getToken, isSignedIn, isLoaded } = useAuth();
  const router = useRouter();
  const [terms, setTerms] = useState<Terms | null>(null);
  const [accepted, setAccepted] = useState(false);
  const [alreadyAccepted, setAlreadyAccepted] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const current = await apiRequest("/terms/current");
        if (active) setTerms(current);
        if (isLoaded && isSignedIn) {
          const status = await apiRequest("/terms/status", await getToken());
          if (active) setAlreadyAccepted(status.accepted && status.version === current.version);
        }
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Unable to load terms.");
      }
    }
    load();
    return () => { active = false; };
  }, [getToken, isLoaded, isSignedIn]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!terms || !accepted || saving) return;
    setSaving(true);
    setError("");
    try {
      await apiRequest("/terms/accept", await getToken(), {
        method: "POST", body: JSON.stringify({ version: terms.version, accepted }),
      });
      router.push("/research");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to save acceptance.");
    } finally { setSaving(false); }
  }

  return (
    <main className="mx-auto w-full max-w-2xl space-y-6 px-6 py-10">
      <Link href="/" className="font-bold">Jurix</Link>
      <h1 className="text-3xl font-bold">Research terms</h1>
      <DisclaimerBanner />
      {error && <p role="alert" className="text-red-700 dark:text-red-300">{error} Refresh this page to reload the current terms.</p>}
      {!terms && !error && <p role="status">Loading terms…</p>}
      {terms && <section className="space-y-3"><p className="text-sm">Version {terms.version}</p><p>{terms.content}</p></section>}
      {isLoaded && isSignedIn && terms && !alreadyAccepted && (
        <form onSubmit={submit} className="space-y-4">
          <p>Confirm the current terms to finish setting up your Jurix profile or continue using research.</p>
          <label className="flex items-start gap-3"><input type="checkbox" checked={accepted} onChange={e => setAccepted(e.target.checked)} className="mt-1" />I accept these terms and understand that Jurix provides research, not legal advice.</label>
          <button disabled={!accepted || saving} className="rounded-lg bg-blue-700 px-5 py-3 text-white disabled:opacity-50">{saving ? "Saving…" : "Accept and continue"}</button>
        </form>
      )}
      {alreadyAccepted && <Link href="/research" className="underline">Current terms accepted. Continue to research.</Link>}
      {isLoaded && !isSignedIn && <p><Link className="underline" href="/authentication/sign-up">Create an account</Link> or <Link className="underline" href="/authentication/sign-in">sign in</Link> to continue.</p>}
    </main>
  );
}
