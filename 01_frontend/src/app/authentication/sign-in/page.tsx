"use client";

import { useAuth, useSignIn } from "@clerk/nextjs";
import { OAuthStrategy } from "@clerk/nextjs/types";
import { useRouter } from "next/navigation";
import React from "react";
import { API_URL } from "@/lib/api";
import { clerkErrorCode } from "@/lib/clerk-errors";
import Link from "next/link";

export default function Page() {
  const { signIn, errors, fetchStatus } = useSignIn();
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const router = useRouter();

  const [emailAddress, setEmailAddress] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [errorMessage, setErrorMessage] = React.useState("");
  const [postAuth, setPostAuth] = React.useState<"idle" | "working" | "failed">(
    "idle",
  );

  // Clerk's sso() starts a new sign-in attempt only when this browser holds none, so an attempt
  // left unfinished by an earlier try (a wrong password, for example) made "Continue with Google"
  // do nothing. Discard it when the page opens; the email form starts its own attempt anyway.
  // reset() clears local state only: if Clerk brings the server's copy back with a later
  // response, this runs again and discards it again.
  React.useEffect(() => {
    if (isLoaded && signIn.id && signIn.status !== "complete") signIn.reset();
  }, [isLoaded, signIn]);

  // Clerk signed them in; check the Jurix profile and send them on (mirrors sign-up's finishSignUp)
  const finishSignIn = async () => {
    setPostAuth("working");
    setErrorMessage("");

    try {
      const token = await getToken();

      if (!token) {
        console.error("No session token found");
        setErrorMessage(
          "We couldn't create your session. Please try signing in again.",
        );
        setPostAuth("failed");

        return;
      }

      const response = await fetch(`${API_URL}/auth/me`, {
        method: "GET",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-type": "application/json",
        },
      });

      if (response.status === 403) {
        router.push("/terms");
        return;
      }

      if (!response.ok) {
        console.log("Authentication failed", response.status);
        setErrorMessage(
          "Something went wrong while signing you in. Please try again.",
        );
        setPostAuth("failed");

        return;
      }

      router.push("/research");
    } catch (error) {
      console.error(error);
      setErrorMessage(
        "We couldn't reach the server. Check your connection and try again.",
      );
      setPostAuth("failed");
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage("");

    if (!emailAddress.trim()) {
      setErrorMessage("Please enter your email address.");
      return;
    }

    if (!password) {
      setErrorMessage("Please enter your password.");
      return;
    }

    const { error } = await signIn.password({
      emailAddress,
      password,
    });

    if (error) {
      console.warn(JSON.stringify(error, null, 2));
      const code = clerkErrorCode(error);
      setErrorMessage(
        code === "form_identifier_not_found" ||
          code === "form_password_incorrect"
          ? "Incorrect email or password."
          : error.message,
      );
      return;
    }
    if (signIn.status !== "complete") {
      // A second factor or a new-device check: this page has no step for it, so say so
      // instead of doing nothing (the Clerk instance's settings decide whether it happens).
      console.warn("Sign-in attempt not complete:", signIn.status);
      setErrorMessage(
        "Signing in needs another step that this page doesn't support yet. Please contact the team.",
      );
      return;
    }

    // Set before finalize so the page shows "Signing you in" instead of "already signed in"
    setPostAuth("working");

    try {
      // Clerk 7 reports a failed finalize in its result, not by throwing
      const { error: finalizeError } = await signIn.finalize();
      if (finalizeError) throw finalizeError;
    } catch (error) {
      console.error(error);
      setPostAuth("idle");
      setErrorMessage("We couldn't finish signing you in. Please try again.");
      return;
    }

    await finishSignIn();
  };

  const signInWithGoogle = async (strategy: OAuthStrategy) => {
    const { error } = await signIn.sso({
      strategy,
      redirectCallbackUrl: "/authentication/sso-callback",
      redirectUrl: "/",
    });
    console.log(error);
    if (error) {
      console.warn(JSON.stringify(error, null, 2));
      setErrorMessage(
        "Something went wrong while signing in with Google authentication. Please try again.",
      );

      return;
    }
    console.log("hi");
  };

  const signInWithLinkedIn = async (strategy: OAuthStrategy) => {
    const { error } = await signIn.sso({
      strategy,
      redirectCallbackUrl: "/authentication/sso-callback",
      redirectUrl: "/",
    });
    console.log(error);
    if (error) {
      console.warn(JSON.stringify(error, null, 2));
      setErrorMessage(
        "Something went wrong while signing in with LinkedIn authentication. Please try again.",
      );

      return;
    }
    console.log("hi");
  };
  if (!isLoaded) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-black text-white">
        <p className="text-neutral-400">Loading...</p>
      </main>
    );
  }
  // Clerk signed them in; checking the Jurix profile
  if (postAuth === "working") {
    return (
      <main className="flex min-h-screen items-center justify-center bg-black text-white">
        <p className="text-neutral-400">Signing you in...</p>
      </main>
    );
  }

  // Clerk signed them in but the profile check failed: retry, don't dead-end
  if (postAuth === "failed") {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-6 bg-black px-6 text-white">
        <div className="w-full max-w-xl space-y-6">
          {errorMessage && (
            <div
              role="alert"
              className="flex items-start gap-3 rounded-[9px] border border-red-900/50 bg-red-950/40 px-4 py-3 text-sm text-red-300"
            >
              <p>{errorMessage}</p>
            </div>
          )}

          <button
            type="button"
            onClick={finishSignIn}
            className="flex h-[50px] w-full items-center justify-center gap-3 rounded-[9px] bg-white text-[16px] text-black transition hover:bg-[#d9d8d8] active:scale-[0.99]"
          >
            <span>Try again</span>
          </button>
        </div>
      </main>
    );
  }

  // Already signed in: give them a way on instead of a dead end
  if (signIn.status === "complete" || isSignedIn) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-6 bg-black px-6 text-white">
        {errorMessage && (
          <div
            role="alert"
            className="flex items-start gap-3 rounded-[9px] border border-red-900/50 bg-red-950/40 px-4 py-3 text-sm text-red-300"
          >
            <p>{errorMessage}</p>
          </div>
        )}

        <p className="text-neutral-400">You&apos;re already signed in.</p>
        <Link href="/" className="underline">
          Go to homepage
        </Link>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-black px-6 text-white">
      <div className="mx-auto flex min-h-screen w-full max-w-xl flex-col">
        {/* Main content */}
        <div className="flex flex-1 flex-col justify-center py-12">
          {/* Header */}
          <div className="text-center">
            <h1 className="text-[40px] font-semibold leading-tight tracking-[-0.03em]">
              Sign in
            </h1>
          </div>

          {/* Form */}
          <div className="mt-12">
            {/* Google */}
            <button
              type="button"
              onClick={() => signInWithGoogle("oauth_google")}
              className="mb-5 flex h-[50px] w-full items-center justify-center gap-3 rounded-[9px] border border-neutral-800 bg-neutral-900 text-[16px] transition hover:bg-neutral-800"
            >
              <span>Continue with Google</span>
            </button>

            {/* LinkedIn */}
            <button
              type="button"
              onClick={() => signInWithLinkedIn("oauth_linkedin_oidc")}
              className="flex h-[50px] w-full items-center justify-center gap-3 rounded-[9px] border border-neutral-800 bg-neutral-900 text-[16px] transition hover:bg-neutral-800"
            >
              <span>Continue with LinkedIn</span>
            </button>

            {/* Divider */}
            <div className="my-9 flex items-center gap-4">
              <div className="h-px flex-1 bg-gray-200" />
              <span className="text-[14px] text-text-gray-400">
                or sign in with email
              </span>
              <div className="h-px flex-1 bg-gray-200" />
            </div>

            <form className="space-y-6" onSubmit={handleSubmit}>
              {/* Email */}
              <div>
                <label
                  htmlFor="email"
                  className="mb-2 block text-[15px] font-medium"
                >
                  Email address
                </label>

                <input
                  id="email"
                  name="email"
                  type="email"
                  placeholder="you@example.com"
                  autoComplete="email"
                  value={emailAddress}
                  onChange={(e) => setEmailAddress(e.target.value)}
                  className="h-[52px] w-full rounded-[9px] border border-neutral-800 bg-neutral-900 px-4 text-[16px] text-white outline-none placeholder:text-neutral-500 transition focus:border-neutral-500 focus:ring-2 focus:ring-white/10"
                />
              </div>

              {/* Password */}
              <div>
                <label
                  htmlFor="password"
                  className="mb-2 block text-[15px] font-medium"
                >
                  Password
                </label>

                <div className="relative">
                  <input
                    id="password"
                    name="password"
                    type="password"
                    placeholder="Enter your password"
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="h-[52px] w-full rounded-[9px] border border-neutral-800 bg-neutral-900 px-4 text-[16px] text-white outline-none placeholder:text-neutral-500 transition focus:border-neutral-500 focus:ring-2 focus:ring-white/10"
                  />
                </div>
              </div>

              {errorMessage && (
                <div
                  role="alert"
                  className="flex items-start gap-3 rounded-[9px] border border-red-900/50 bg-red-950/40 px-4 py-3 text-sm text-red-300"
                >
                  <p>{errorMessage}</p>
                </div>
              )}

              {/* Forgot / Create account */}
              <div className="flex items-center justify-between">
                <Link
                  href="/authentication/reset-password"
                  className="text-[14px] transition hover:text-gray-700"
                >
                  Forgot password?
                </Link>

                <Link
                  href="/authentication/sign-up"
                  className="flex items-center gap-2 text-[14px] font-semibold transition hover:opacity-70 underline"
                >
                  Create an account
                </Link>
              </div>

              {/* Sign in */}
              <button
                type="submit"
                disabled={fetchStatus === "fetching"}
                className="flex h-[50px] w-full items-center justify-center gap-3 rounded-[9px] bg-white text-[16px] text-black transition hover:bg-[#d9d8d8] active:scale-[0.99]"
              >
                <span>
                  {fetchStatus === "fetching" ? "Signing in..." : "Sign in"}
                </span>
              </button>
            </form>
          </div>
        </div>
      </div>
    </main>
  );
}
