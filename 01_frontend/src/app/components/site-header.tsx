"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { SignOutButton } from "./sign-out-button";

export function SiteHeader() {
  const { isLoaded, isSignedIn } = useAuth();
  const pathname = usePathname();

  if (pathname.startsWith("/authentication")) {
    return null;
  }

  return (
    <header className="border-b border-neutral-200 dark:border-neutral-800">
      <div className="mx-auto flex min-h-16 w-full max-w-4xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <Link href="/" className="text-xl font-bold">
          Jurix
        </Link>

        {isLoaded &&
          (isSignedIn ? (
            <nav
              aria-label="Account"
              className="flex flex-wrap items-center gap-2 text-sm sm:gap-4 sm:text-base"
            >
              <details key={pathname} className="relative">
                <summary className="cursor-pointer font-semibold">
                  Research
                </summary>

                <div className="absolute right-0 top-full z-20 mt-2 grid w-52 gap-3 rounded-lg border bg-background p-4 shadow-lg">
                  <Link href="/research" className="underline">
                    Start research
                  </Link>

                  <Link href="/research/results" className="underline">
                    Research results
                  </Link>

                  <Link
                    href="/research/history"
                    className="underline"
                    aria-current={
                      pathname.startsWith("/research/history")
                        ? "page"
                        : undefined
                    }
                  >
                    Past searches
                  </Link>
                </div>
              </details>

              <Link
                href="/matters"
                data-tour="nav-matters"
                className="font-semibold"
              >
                Matters
              </Link>

              <Link
                href="/documents"
                data-tour="nav-documents"
                className="font-semibold"
              >
                Documents
              </Link>

              <Link
                href="/settings"
                data-tour="nav-settings"
                className="font-semibold"
              >
                Settings
              </Link>

              <SignOutButton />
            </nav>
          ) : (
            <Link
              href="/authentication/sign-in"
              className="rounded-lg border px-4 py-2 font-semibold"
            >
              Sign in
            </Link>
          ))}
      </div>
    </header>
  );
}
