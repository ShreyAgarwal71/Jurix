"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiError, apiRequest } from "@/lib/api";
import { DisclaimerBanner } from "../components/disclaimer-banner";
import { Loading, PageHead } from "../components/ui";

type Terms = { version: string; content: string };

export default function TermsPage() {
  const { getToken, isSignedIn, isLoaded } = useAuth();
  const router = useRouter();
  const [terms, setTerms] = useState<Terms | null>(null);
  const [accepted, setAccepted] = useState(false);
  const [alreadyAccepted, setAlreadyAccepted] = useState(false);
  const [saving, setSaving] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);
  const [loadRetry, setLoadRetry] = useState(0);
  const [failedStep, setFailedStep] = useState<"load" | "accept">("load");
  const [error, setError] = useState<Error | string | null>(null);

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
        if (active) { setFailedStep("load"); setError(e instanceof Error ? e : "Terms could not be loaded. Reload the page."); }
      }
    }
    load();
    return () => { active = false; };
  }, [getToken, isLoaded, isSignedIn, loadRetry]);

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
      setFailedStep("accept");
      setError(e instanceof Error ? e : "Acceptance could not be saved. Check the form.");
    } finally { setSaving(false); }
  }

  return (
    <>
      <PageHead
        title="Research terms"
        description="Read what Jurix is and isn't before you start. Accept the terms to save research requests and documents."
      />
      <div className="jx-stack jx-read">
        <DisclaimerBanner />
        <ErrorNotice error={error} retrying={saving} onRetry={() => {
          if (failedStep === "accept") formRef.current?.requestSubmit();
          else { setError(null); setLoadRetry(n => n + 1); }
        }} />
        {error instanceof ApiError && error.code === "terms_version_changed" && (
          <button type="button" className="jx-btn jx-btn-sm jx-btn-ghost" onClick={() => {
            setAccepted(false); setTerms(null); setError(null); setLoadRetry(n => n + 1);
          }}>Review updated terms</button>
        )}
        {!terms && !error && <Loading label="Loading terms…" />}
        {terms && <section className="jx-stack"><p className="jx-small">Version {terms.version}</p><p>{terms.content}</p></section>}
        {isLoaded && isSignedIn && terms && !alreadyAccepted && (
          <form ref={formRef} onSubmit={submit} className="jx-stack">
            <p>Confirm the current terms to finish setting up your Jurix profile or continue using research.</p>
            <label className="jx-check"><input type="checkbox" checked={accepted} onChange={e => setAccepted(e.target.checked)} />I accept these terms and understand that Jurix provides research, not legal advice.</label>
            <button disabled={!accepted || saving} className="jx-btn jx-btn-primary">{saving ? "Saving…" : "Accept and continue"}</button>
          </form>
        )}
        {alreadyAccepted && <Link href="/research" className="jx-link">Current terms accepted. Continue to research.</Link>}
        {isLoaded && !isSignedIn && <p><Link className="jx-link" href="/authentication/sign-up">Create an account</Link> or <Link className="jx-link" href="/authentication/sign-in">sign in</Link> to continue.</p>}
      </div>
    </>
  );
}
