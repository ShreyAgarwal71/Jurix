"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth, useSignUp } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import React from "react";
import { ApiError, apiRequest } from "@/lib/api";
import { clerkErrorCode } from "@/lib/clerk-errors";
import Link from "next/link";

export default function Page() {
  const { signUp, fetchStatus } = useSignUp();
  const { getToken, isSignedIn, isLoaded } = useAuth();
  const router = useRouter();

  const [emailAddress, setEmailAddress] = React.useState("");
  // Only current requirements for password are 8 characters min and not a compromised password.
  const [password, setPassword] = React.useState("");
  const [acceptedTerms, setAcceptedTerms] = React.useState(false);
  // Version of the terms on screen when the box was ticked
  const [termsVersion, setTermsVersion] = React.useState<string | null>(null);
  const [code, setCode] = React.useState("");
  const [errorMessage, setErrorMessage] = React.useState<Error | string>("");
  const [notice, setNotice] = React.useState("");
  const [postAuth, setPostAuth] = React.useState<"idle" | "working" | "failed">(
    "idle",
  );

  // Load the current terms version (public endpoint)
  React.useEffect(() => {
    (async () => {
      try {
        const terms = await apiRequest("/terms/current");
        setTermsVersion(terms.version);
      } catch (error) {
        console.error(error);
      }
    })();
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage("");
    setNotice("");

    if (!emailAddress.trim()) {
      setErrorMessage("Email is required.");
      return;
    }

    if (!password) {
      setErrorMessage("Please enter a password.");
      return;
    }

    if (password.length < 8) {
      setErrorMessage("Your password must be at least 8 characters.");
      return;
    }

    if (!acceptedTerms) {
      setErrorMessage(
        "You must accept the research terms before creating an account.",
      );

      return;
    }

    const { error } = await signUp.password({
      emailAddress,
      password,
      legalAccepted: acceptedTerms,
    });

    if (error) {
      console.warn(JSON.stringify(error, null, 2));
      // Don't reveal whether an email is already registered
      setErrorMessage(
        clerkErrorCode(error) === "form_identifier_exists"
          ? "We couldn't create an account with those details."
          : error.message,
      );
      return;
    }

    const { error: sendError } = await signUp.verifications.sendEmailCode();

    if (sendError) {
      console.warn(JSON.stringify(sendError, null, 2));
      setErrorMessage(
        "We couldn't send a verification code. Please try again.",
      );
    }
  };

  const finishSignUp = async () => {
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

      // Skipped if the version never loaded: /auth/me below will send them to /terms
      if (acceptedTerms && termsVersion) {
        try {
          await apiRequest("/terms/accept", token, {
            method: "POST",
            body: JSON.stringify({version: termsVersion, accepted: true}),
          });
        } catch (error) {
          if (error instanceof ApiError && error.code === "terms_version_changed") {
            router.push("/terms");
            return;
          }
          throw error;
        }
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

      router.push("/");
    } catch (error) {
      setErrorMessage(error instanceof Error ? error : "The account check failed. Sign in again.");
      setPostAuth("failed");
    }
  };

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage("");
    setNotice("");

    if (code.length !== 6) {
      setErrorMessage("Please enter the 6-digit verification code.");
      return;
    }

    const { error } = await signUp.verifications.verifyEmailCode({ code });

    if (error) {
      console.warn(JSON.stringify(error, null, 2));
      setErrorMessage(
        "That code didn't work. Check it and try again, or request a new one.",
      );

      return;
    }

    if (signUp.status !== "complete") {
      console.warn("Sign-up attempt not complete:", signUp);
      setErrorMessage(
        "We couldn't finish creating your account. Please try again.",
      );

      return;
    }

    // Set before finalize so the page doesn't flash "already signed in"
    setPostAuth("working");

    try {
      // Clerk 7 reports a failed finalize in its result, not by throwing
      const { error: finalizeError } = await signUp.finalize();
      if (finalizeError) throw finalizeError;
    } catch (error) {
      console.error(error);
      setPostAuth("idle");
      setErrorMessage(
        "We couldn't finish creating your account. Please try again.",
      );

      return;
    }

    await finishSignUp();
  };

  const handleResend = async () => {
    setErrorMessage("");
    setNotice("");

    const { error } = await signUp.verifications.sendEmailCode();

    if (error) {
      console.warn(JSON.stringify(error, null, 2));
      setErrorMessage("We couldn't send a new code. Please try again shortly.");
      return;
    }

    setCode("");
    setNotice("A new code is on its way.");
  };

  // Back to the original sign-up form
  const handleBack = () => {
    setCode("");
    setErrorMessage("");
    setNotice("");
    signUp.reset();
  };

  if (!isLoaded) {
    return (
      <main className="jx-auth">
        <p className="jx-muted">Loading...</p>
      </main>
    );
  }

  // Account created, recording terms and checking the backend
  if (postAuth === "working") {
    return (
      <main className="jx-auth">
        <p className="jx-muted">Setting up your account...</p>
      </main>
    );
  }

  // Clerk signed them in but the backend step failed: retry, don't dead-end
  if (postAuth === "failed") {
    return (
      <main className="jx-auth flex-col gap-6">
        <div className="jx-card jx-auth-card jx-stack">
          {errorMessage && (
            <ErrorNotice error={errorMessage} onRetry={finishSignUp} />
          )}

          <Link href="/authentication/sign-in" className="jx-link">Return to sign in</Link>
        </div>
      </main>
    );
  }

  // Account created
  if (signUp.status === "complete" || isSignedIn) {
    return (
      <main className="jx-auth flex-col gap-6">
        {errorMessage && (
          <ErrorNotice error={errorMessage} />
        )}

        <p className="jx-muted">You&apos;re already signed in.</p>
        <Link href="/" className="jx-link">Go to homepage</Link>
      </main>
    );
  }

  if (
    signUp.status === "missing_requirements" &&
    signUp.unverifiedFields.includes("email_address") &&
    signUp.missingFields.length === 0
  ) {
    return (
      <main className="jx-auth">
        <div className="jx-card jx-auth-card">
          {/* Main content */}
          <div className="jx-stack">
            {/* Header */}
            <div className="jx-stack-sm text-center">
              <span className="jx-seal mx-auto" aria-hidden="true">§</span>
              <h1>
                Verify your email
              </h1>

              <p className="jx-small jx-muted">
                We sent a verification code to
              </p>

              <p className="jx-label">{emailAddress}</p>
            </div>

            {/* Form */}
            <div className="jx-stack">
              {/* Each step's form has its own key, so that React builds a new form instead of
                  reusing this one's elements. Reused, the clicked "Use a different email"
                  button turned into the sign-up form's submit button before the browser
                  finished the click, and the browser then submitted the sign-up form itself. */}
              <form key="verify-email" className="jx-stack" onSubmit={handleVerify}>
                {/* Code */}
                <div className="jx-field">
                  <label
                    htmlFor="code"
                    className="jx-label"
                  >
                    Verification code
                  </label>

                  <input
                    id="code"
                    name="code"
                    type="text"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={6}
                    placeholder="Enter your 6-digit code"
                    value={code}
                    onChange={(e) => {
                      setCode(e.target.value.replace(/\D/g, "").slice(0, 6));

                      if (errorMessage) {
                        setErrorMessage("");
                      }
                    }}
                    className="jx-input text-center tracking-[0.2em]"
                    aria-invalid={Boolean(errorMessage)}
                  />
                </div>

                {errorMessage && (
                  <ErrorNotice error={errorMessage} />
                )}

                {notice && (
                  <p className="jx-small jx-muted">{notice}</p>
                )}

                {/* Verify */}
                <button
                  type="submit"
                  disabled={fetchStatus === "fetching" || code.length !== 6}
                  className="jx-btn jx-btn-primary w-full"
                >
                  <span>
                    {fetchStatus === "fetching"
                      ? "Verifying..."
                      : "Verify email"}
                  </span>
                </button>

                {/* Back to sign up */}
                <button
                  type="button"
                  onClick={handleBack}
                  disabled={fetchStatus === "fetching"}
                  className="jx-btn w-full"
                >
                  <span>Use a different email</span>
                </button>
              </form>

              {/* Resend */}
              <div className="jx-stack-sm text-center">
                <p className="jx-small jx-muted">
                  Didn&apos;t receive the code?
                </p>

                <button
                  type="button"
                  onClick={handleResend}
                  disabled={fetchStatus === "fetching"}
                  className="jx-btn jx-btn-sm jx-btn-ghost"
                >
                  Send a new code
                </button>
              </div>
            </div>
          </div>
        </div>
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
              Create an account
            </h1>

            <p className="jx-small jx-muted">
              Get started with Jurix.
            </p>
          </div>

          {/* Form */}
          <div className="jx-stack">
            {/* Its own key: the verify-email form above says why */}
            <form key="create-account" className="jx-stack" onSubmit={handleSubmit} noValidate>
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
                  onChange={(e) => {
                    setEmailAddress(e.target.value);

                    if (errorMessage) {
                      setErrorMessage("");
                    }
                  }}
                  className="jx-input"
                    aria-invalid={Boolean(errorMessage)}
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
                    placeholder="Create a password"
                    autoComplete="new-password"
                    value={password}
                    onChange={(e) => {
                      setPassword(e.target.value);

                      if (errorMessage) {
                        setErrorMessage("");
                      }
                    }}
                    className="jx-input"
                    aria-invalid={Boolean(errorMessage)}
                  />
                </div>

                <p className="jx-hint">
                  Must be at least 8 characters.
                </p>
              </div>

              {/* Terms */}
              <label className="jx-check">
                <input
                  type="checkbox"
                  checked={acceptedTerms}
                  onChange={(e) => {
                    setAcceptedTerms(e.target.checked);

                    if (errorMessage) {
                      setErrorMessage("");
                    }
                  }}
                  className="mt-1 h-4 w-4 shrink-0 accent-(--jx-primary)"
                />

                <span className="jx-small jx-muted">
                  I accept the{" "}
                  <Link
                    className="jx-link"
                    href="/terms"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    research terms
                  </Link>{" "}
                  and understand that Jurix provides research, not legal advice.
                </span>
              </label>

              {errorMessage && (
                <ErrorNotice error={errorMessage} />
              )}

              {/* Create account */}
              <button
                type="submit"
                disabled={!acceptedTerms || fetchStatus === "fetching"}
                className="jx-btn jx-btn-primary w-full"
              >
                <span>
                  {fetchStatus === "fetching"
                    ? "Creating account..."
                    : "Create account"}
                </span>
              </button>
            </form>

            {/* Sign in */}
            <p className="jx-small jx-muted text-center">
              Already have an account?{" "}
              <Link
                href="/authentication/sign-in"
                className="jx-link font-semibold"
              >
                Sign in
              </Link>
            </p>
          </div>
        </div>
      </div>

      <div id="clerk-captcha" />
    </main>
  );
}
