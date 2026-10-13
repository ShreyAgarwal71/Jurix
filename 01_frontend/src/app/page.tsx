import Link from "next/link";
import { DisclaimerBanner } from "./components/disclaimer-banner";
import { SignOutButton } from "./components/sign-out-button";

export default function Home() {
  return (
    <main className="mx-auto w-full max-w-4xl space-y-8 px-6 py-10">
      <header className="flex items-center justify-between">
        <Link href="/" className="text-2xl font-bold">Jurix</Link>
        <SignOutButton />
      </header>
      <section className="space-y-4">
        <p className="text-sm font-semibold uppercase tracking-wide">Legal research made understandable</p>
        <h1 className="text-4xl font-bold">Start with your situation. Understand the sources.</h1>
        <p className="max-w-2xl text-lg">Jurix explains statutes and court opinions in plain language, with a citation on every sentence, so you can check the original sources yourself.</p>
        <DisclaimerBanner />
        <p>Jurix is not a lawyer. It cannot recommend what you should do or guarantee that a source is current.</p>
        <nav className="flex flex-wrap gap-4" aria-label="Get started">
          <Link className="rounded-lg bg-blue-700 px-5 py-3 font-semibold text-white" href="/authentication/sign-up">Create account</Link>
          <Link className="rounded-lg border px-5 py-3" href="/authentication/sign-in">Sign in</Link>
          <Link className="rounded-lg border px-5 py-3" href="/research">Start research</Link>
        </nav>
      </section>
      <section className="grid gap-6 sm:grid-cols-3" aria-label="How research works">
        <div><h2 className="font-bold">1. Set your scope</h2><p>Select a jurisdiction and issue category.</p></div>
        <div><h2 className="font-bold">2. Describe the situation</h2><p>Jurix extracts the facts from your description, and you review and correct them before anything else happens.</p></div>
        <div><h2 className="font-bold">3. Check the evidence</h2><p>Every sentence of the answer cites a source, and each citation opens the exact source text.</p></div>
      </section>
      <footer><Link className="underline" href="/terms">Read the research terms</Link></footer>
    </main>
  );
}
