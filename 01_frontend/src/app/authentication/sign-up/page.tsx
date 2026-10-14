"use client";

import { useAuth, useSignUp } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import React from "react";
import { API_URL } from "@/lib/api";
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
  const [errorMessage, setErrorMessage] = React.useState("");
  const [notice, setNotice] = React.useState("");
  const [postAuth, setPostAuth] = React.useState<"idle" | "working" | "failed">(
    "idle",
  );

  // Load the current terms version (public endpoint)
  React.useEffect(() => {
    (async () => {
      try {
        const response = await fetch(`${API_URL}/terms/current`);

        if (!response.ok) {
          return;
        }

        const terms = await response.json();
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
      setErrorMessage("Please enter your email address.");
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
        const accept = await fetch(`${API_URL}/terms/accept`, {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ version: termsVersion, accepted: true }),
        });

        if (!accept.ok) {
          const body = await accept.json().catch(() => null);

          // Terms changed since the box was ticked: let them review the new version
          if (body?.error?.code === "terms_version_changed") {
            router.push("/terms");
            return;
          }

          console.log("Terms acceptance failed", accept.status);
          // The API's message when it has one (a reused address, for example)
          setErrorMessage(
            body?.error?.message ??
              "We couldn't record your acceptance of the terms. Please try again.",
          );
          setPostAuth("failed");

          return;
        }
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
          "Something went wrong while setting up your account. Please try again.",
        );
        setPostAuth("failed");

        return;
      }

      router.push("/");
    } catch (error) {
      console.error(error);
      setErrorMessage(
        "We couldn't reach the server. Check your connection and try again.",
      );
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
      <main className="flex min-h-screen items-center justify-center bg-black text-white">
        <p className="text-neutral-400">Loading...</p>
      </main>
    );
  }

  // Account created, recording terms and checking the backend
  if (postAuth === "working") {
    return (
      <main className="flex min-h-screen items-center justify-center bg-black text-white">
        <p className="text-neutral-400">Setting up your account...</p>
      </main>
    );
  }

  // Clerk signed them in but the backend step failed: retry, don't dead-end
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
            onClick={finishSignUp}
            className="flex h-[50px] w-full items-center justify-center gap-3 rounded-[9px] bg-white text-[16px] text-black transition hover:bg-[#d9d8d8] active:scale-[0.99]"
          >
            <span>Try again</span>
          </button>
        </div>
      </main>
    );
  }

  // Account created
  if (signUp.status === "complete" || isSignedIn) {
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
        <Link href="/" className="underline">Go to homepage</Link>
      </main>
    );
  }

  if (
    signUp.status === "missing_requirements" &&
    signUp.unverifiedFields.includes("email_address") &&
    signUp.missingFields.length === 0
  ) {
    return (
      <main className="min-h-screen bg-black px-6 text-white">
        <div className="mx-auto flex min-h-screen w-full max-w-xl flex-col">
          {/* Main content */}
          <div className="flex flex-1 flex-col justify-center py-12">
            {/* Header */}
            <div className="text-center">
              <h1 className="text-[40px] font-semibold leading-tight tracking-[-0.03em]">
                Verify your email
              </h1>

              <p className="mt-4 text-[16px] leading-6 text-neutral-400">
                We sent a verification code to
              </p>

              <p className="mt-1 text-[16px] font-medium">{emailAddress}</p>
            </div>

            {/* Form */}
            <div className="mt-12">
              {/* Each step's form has its own key, so that React builds a new form instead of
                  reusing this one's elements. Reused, the clicked "Use a different email"
                  button turned into the sign-up form's submit button before the browser
                  finished the click, and the browser then submitted the sign-up form itself. */}
              <form key="verify-email" className="space-y-6" onSubmit={handleVerify}>
                {/* Code */}
                <div>
                  <label
                    htmlFor="code"
                    className="mb-2 block text-[15px] font-medium"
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
                    className={`h-[52px] w-full rounded-[9px] border bg-neutral-900 px-4 text-center text-[18px] tracking-[0.2em] text-white outline-none placeholder:text-neutral-500 placeholder:tracking-normal transition focus:ring-2 focus:ring-white/10 ${
                      errorMessage
                        ? "border-red-700 focus:border-red-500"
                        : "border-neutral-800 focus:border-neutral-500"
                    }`}
                  />
                </div>

                {errorMessage && (
                  <div
                    role="alert"
                    className="flex items-start gap-3 rounded-[9px] border border-red-900/50 bg-red-950/40 px-4 py-3 text-sm text-red-300"
                  >
                    <p>{errorMessage}</p>
                  </div>
                )}

                {notice && (
                  <p className="text-[14px] text-neutral-400">{notice}</p>
                )}

                {/* Verify */}
                <button
                  type="submit"
                  disabled={fetchStatus === "fetching" || code.length !== 6}
                  className="flex h-[50px] w-full items-center justify-center gap-3 rounded-[9px] bg-white text-[16px] text-black transition hover:bg-[#d9d8d8] active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-50"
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
                  className="flex h-[50px] w-full items-center justify-center gap-3 rounded-[9px] border border-neutral-800 bg-neutral-900 text-[16px] transition hover:bg-neutral-800 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <span>Use a different email</span>
                </button>
              </form>

              {/* Resend */}
              <div className="mt-6 text-center">
                <p className="text-[14px] text-neutral-500">
                  Didn&apos;t receive the code?
                </p>

                <button
                  type="button"
                  onClick={handleResend}
                  disabled={fetchStatus === "fetching"}
                  className="mt-1 text-[14px] font-medium text-white underline underline-offset-4 transition hover:text-neutral-300 disabled:cursor-not-allowed disabled:opacity-50"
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
    <main className="min-h-screen bg-black px-6 text-white">
      <div className="mx-auto flex min-h-screen w-full max-w-xl flex-col">
        {/* Main content */}
        <div className="flex flex-1 flex-col justify-center py-12">
          {/* Header */}
          <div className="text-center">
            <h1 className="text-[40px] font-semibold leading-tight tracking-[-0.03em]">
              Create an account
            </h1>

            <p className="mt-4 text-[16px] leading-6 text-neutral-400">
              Get started with Jurix.
            </p>
          </div>

          {/* Form */}
          <div className="mt-12">
            {/* Its own key: the verify-email form above says why */}
            <form key="create-account" className="space-y-6" onSubmit={handleSubmit} noValidate>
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
                  onChange={(e) => {
                    setEmailAddress(e.target.value);

                    if (errorMessage) {
                      setErrorMessage("");
                    }
                  }}
                  className={`h-[52px] w-full rounded-[9px] border bg-neutral-900 px-4 text-[16px] text-white outline-none placeholder:text-neutral-500 transition focus:ring-2 focus:ring-white/10 ${
                    errorMessage
                      ? "border-red-700 focus:border-red-500"
                      : "border-neutral-800 focus:border-neutral-500"
                  }`}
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
                    placeholder="Create a password"
                    autoComplete="new-password"
                    value={password}
                    onChange={(e) => {
                      setPassword(e.target.value);

                      if (errorMessage) {
                        setErrorMessage("");
                      }
                    }}
                    className={`h-[52px] w-full rounded-[9px] border bg-neutral-900 px-4 text-[16px] text-white outline-none placeholder:text-neutral-500 transition focus:ring-2 focus:ring-white/10 ${
                      errorMessage
                        ? "border-red-700 focus:border-red-500"
                        : "border-neutral-800 focus:border-neutral-500"
                    }`}
                  />
                </div>

                <p className="mt-2 text-[13px] text-neutral-500">
                  Must be at least 8 characters.
                </p>
              </div>

              {/* Terms */}
              <label className="flex cursor-pointer items-start gap-3 pt-2">
                <input
                  type="checkbox"
                  checked={acceptedTerms}
                  onChange={(e) => {
                    setAcceptedTerms(e.target.checked);

                    if (errorMessage) {
                      setErrorMessage("");
                    }
                  }}
                  className="mt-1 h-4 w-4 shrink-0 accent-white"
                />

                <span className="text-[14px] leading-5 text-neutral-400">
                  I accept the{" "}
                  <Link
                    className="text-white underline underline-offset-2 hover:text-neutral-300"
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
                <div
                  role="alert"
                  className="flex items-start gap-3 rounded-[9px] border border-red-900/50 bg-red-950/40 px-4 py-3 text-sm text-red-300"
                >
                  <p>{errorMessage}</p>
                </div>
              )}

              {/* Create account */}
              <button
                type="submit"
                disabled={!acceptedTerms || fetchStatus === "fetching"}
                className="flex h-[50px] w-full items-center justify-center gap-3 rounded-[9px] bg-white text-[16px] text-black transition hover:bg-[#d9d8d8] active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-50"
              >
                <span>
                  {fetchStatus === "fetching"
                    ? "Creating account..."
                    : "Create account"}
                </span>
              </button>
            </form>

            {/* Sign in */}
            <p className="mt-8 text-center text-[14px] text-neutral-500">
              Already have an account?{" "}
              <Link
                href="/authentication/sign-in"
                className="font-medium text-white underline underline-offset-2 hover:text-neutral-300"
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
