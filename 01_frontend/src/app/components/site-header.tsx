"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { SignOutButton } from "./sign-out-button";

// The bar at the top of every page: the Jurix link, and Sign in or Sign out for the visitor's
// state. The authentication pages have their own full-screen design, so it stays off them.
// The row has a fixed height so the page does not jump when Clerk finishes loading.
export function SiteHeader() {
  const { isLoaded, isSignedIn } = useAuth();
  const pathname = usePathname();

  if (pathname.startsWith("/authentication")) return null;

  return (
    <header className="border-b border-neutral-200 dark:border-neutral-800">
      <div className="mx-auto flex h-16 w-full max-w-4xl items-center justify-between px-4 sm:px-6">
        <Link href="/" className="text-xl font-bold">
          Jurix
        </Link>
        {isLoaded &&
          (isSignedIn ? (
            <nav aria-label="Account" className="flex items-center gap-2 text-sm sm:gap-4 sm:text-base">
              <Link href="/matters" data-tour="nav-matters" className="font-semibold">
                Matters
              </Link>
              <Link href="/documents" data-tour="nav-documents" className="font-semibold">
                Documents
              </Link>
              <Link href="/settings" data-tour="nav-settings" className="font-semibold">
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
