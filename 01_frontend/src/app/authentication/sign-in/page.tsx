"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth, useSignIn } from "@clerk/nextjs";
import { OAuthStrategy } from "@clerk/nextjs/types";
import { useRouter } from "next/navigation";
import React from "react";
import { ApiError, apiRequest } from "@/lib/api";
import { clerkErrorCode } from "@/lib/clerk-errors";
import Link from "next/link";

export default function Page() {
  const { signIn, fetchStatus } = useSignIn();
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const router = useRouter();

  const [emailAddress, setEmailAddress] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [errorMessage, setErrorMessage] = React.useState<Error | string>("");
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
        setErrorMessage(
          "We couldn't create your session. Please try signing in again.",
        );
        setPostAuth("failed");

        return;
      }

      try {
        await apiRequest("/auth/me", token);
      } catch (error) {
        if (error instanceof ApiError && error.status === 403) {
          router.push("/terms");
          return;
        }
        throw error;
      }

      router.push("/research");
    } catch (error) {
      setErrorMessage(error instanceof Error ? error : "The account check failed. Sign in again.");
      setPostAuth("failed");
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage("");

    if (!emailAddress.trim()) {
      setErrorMessage("Email is required.");
      return;
    }

    if (!password) {
      setErrorMessage("Password is required.");
      return;
    }

    const { error } = await signIn.password({
      emailAddress,
      password,
    });

    if (error) {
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
    } catch {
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
    if (error) {
      setErrorMessage(
        "Something went wrong while signing in with Google authentication. Please try again.",
      );
    }
  };

  const signInWithLinkedIn = async (strategy: OAuthStrategy) => {
    const { error } = await signIn.sso({
      strategy,
      redirectCallbackUrl: "/authentication/sso-callback",
      redirectUrl: "/",
    });
    if (error) {
      setErrorMessage(
        "Something went wrong while signing in with LinkedIn authentication. Please try again.",
      );
    }
  };
  if (!isLoaded) {
    return (
      <main className="jx-auth">
        <p className="jx-muted">Loading...</p>
      </main>
    );
  }
  // Clerk signed them in; checking the Jurix profile
  if (postAuth === "working") {
    return (
      <main className="jx-auth">
        <p className="jx-muted">Signing you in...</p>
      </main>
    );
  }

  // Clerk signed them in but the profile check failed: retry, don't dead-end
  if (postAuth === "failed") {
    return (
      <main className="jx-auth flex-col gap-6">
        <div className="jx-card jx-auth-card jx-stack">
          {errorMessage && (
            <ErrorNotice error={errorMessage} onRetry={finishSignIn} />
          )}

          <Link href="/authentication/sign-in" className="jx-link">Return to sign in</Link>
        </div>
      </main>
    );
  }

  // Already signed in: give them a way on instead of a dead end
  if (signIn.status === "complete" || isSignedIn) {
    return (
      <main className="jx-auth flex-col gap-6">
        {errorMessage && (
          <ErrorNotice error={errorMessage} />
        )}

        <p className="jx-muted">You&apos;re already signed in.</p>
        <Link href="/" className="jx-link">
          Go to homepage
        </Link>
      </main>
    );
  }

  return (
    <main className="jx-auth">
      <div className="jx-card jx-auth-card">
        {/* Main content */}
        <div className="jx-stack">
          {/* Header */}
          <div className="jx-stack-sm text-center">
            <span className="jx-seal mx-auto" aria-hidden="true">§</span>
            <h1>
              Sign in
            </h1>
          </div>

          {/* Form */}
          <div className="jx-stack">
            {/* Google */}
            <button
              type="button"
              onClick={() => signInWithGoogle("oauth_google")}
              className="jx-btn w-full"
            >
              <span>Continue with Google</span>
            </button>

            {/* LinkedIn */}
            <button
              type="button"
              onClick={() => signInWithLinkedIn("oauth_linkedin_oidc")}
              className="jx-btn w-full"
            >
              <span>Continue with LinkedIn</span>
            </button>

            {/* Divider */}
            <div className="flex items-center gap-4">
              <div className="h-px flex-1 bg-(--jx-rule)" />
              <span className="jx-xs jx-muted">
                or sign in with email
              </span>
              <div className="h-px flex-1 bg-(--jx-rule)" />
            </div>

            <form className="jx-stack" onSubmit={handleSubmit}>
              {/* Email */}
              <div className="jx-field">
                <label
                  htmlFor="email"
                  className="jx-label"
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
                  className="jx-input"
                />
              </div>

              {/* Password */}
              <div className="jx-field">
                <label
                  htmlFor="password"
                  className="jx-label"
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
                    className="jx-input"
                  />
                </div>
              </div>

              {errorMessage && (
                <ErrorNotice error={errorMessage} />
              )}

              {/* Forgot / Create account */}
              <div className="jx-spread jx-small">
                <Link
                  href="/authentication/reset-password"
                  className="jx-link"
                >
                  Forgot password?
                </Link>

                <Link
                  href="/authentication/sign-up"
                  className="jx-link font-semibold"
                >
                  Create an account
                </Link>
              </div>

              {/* Sign in */}
              <button
                type="submit"
                disabled={fetchStatus === "fetching"}
                className="jx-btn jx-btn-primary w-full"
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
