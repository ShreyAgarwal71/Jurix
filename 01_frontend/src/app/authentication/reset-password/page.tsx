"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth, useSignIn } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import React from "react";
import { ApiError, apiRequest } from "@/lib/api";
import { clerkErrorCode } from "@/lib/clerk-errors";
import Link from "next/link";

export default function Page() {
  const { signIn, fetchStatus } = useSignIn();
  const { getToken, isLoaded } = useAuth();
  const router = useRouter();

  const [emailAddress, setEmailAddress] = React.useState("");
  const [code, setCode] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [codeSent, setCodeSent] = React.useState(false);
  const [finishing, setFinishing] = React.useState(false);
  const [errorMessage, setErrorMessage] = React.useState<Error | string>("");
  const [notice, setNotice] = React.useState("");

  // Step 1: Send the password reset code to the user's email
  const sendCode = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage("");
    setNotice("");

    if (!emailAddress.trim()) {
      setErrorMessage("Email is required.");
      return;
    }

    const { error: createError } = await signIn.create({
      identifier: emailAddress,
    });

    if (createError) {
      console.warn(JSON.stringify(createError, null, 2));

      if (clerkErrorCode(createError) !== "form_identifier_not_found") {
        setErrorMessage("We couldn't send a reset code. Please try again.");
        return;
      }

      // Unknown email: behave exactly as if a code was sent
      setCodeSent(true);
      return;
    }

    const { error: sendCodeError } =
      await signIn.resetPasswordEmailCode.sendCode();

    if (sendCodeError) {
      console.warn(JSON.stringify(sendCodeError, null, 2));
      setErrorMessage("We couldn't send a reset code. Please try again.");
      return;
    }

    setCodeSent(true);
  };

  // Step 2: Verify the code provided by the user
  const verifyCode = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage("");
    setNotice("");

    if (code.length !== 6) {
      setErrorMessage("Please enter the 6-digit verification code.");
      return;
    }

    const { error } = await signIn.resetPasswordEmailCode.verifyCode({
      code,
    });

    if (error) {
      console.warn(JSON.stringify(error, null, 2));
      setErrorMessage(
        "That code didn't work. Check it and try again, or request a new one.",
      );

      return;
    }
  };

  // Same backend check as sign-in: 403 -> /terms, ok -> /research
  const checkSession = async () => {
    setErrorMessage("");

    try {
      const token = await getToken();

      if (!token) {
        console.error("No session token found");
        setErrorMessage(
          "We couldn't create your session. Please try signing in again.",
        );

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
    }
  };

  // Step 3: Submit the new password
  const submitNewPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage("");
    setNotice("");

    if (!password) {
      setErrorMessage("New password is required.");
      return;
    }

    if (password.length < 8) {
      setErrorMessage("Your password must be at least 8 characters.");
      return;
    }

    const { error } = await signIn.resetPasswordEmailCode.submitPassword({
      password,
      signOutOfOtherSessions: true,
    });

    if (error) {
      console.warn(JSON.stringify(error, null, 2));
      setErrorMessage(error.message);
      return;
    }

    if (signIn.status !== "complete") {
      console.warn("Sign-in attempt not complete:", signIn);
      setErrorMessage(
        "We couldn't finish resetting your password. Please try again.",
      );

      return;
    }

    // Set before finalize so the page doesn't blank when the session becomes active
    setFinishing(true);

    try {
      await signIn.finalize();
    } catch (error) {
      console.error(error);
      setFinishing(false);
      setErrorMessage(
        "We couldn't finish resetting your password. Please try again.",
      );

      return;
    }

    await checkSession();
  };

  const handleResend = async () => {
    setErrorMessage("");
    setNotice("");

    const { error } = await signIn.resetPasswordEmailCode.sendCode();

    if (error) {
      console.warn(JSON.stringify(error, null, 2));
      setErrorMessage("We couldn't send a new code. Please try again shortly.");
      return;
    }

    setCode("");
    setNotice("A new code is on its way.");
  };

  // Back to the email step
  const handleBack = () => {
    setCode("");
    setPassword("");
    setCodeSent(false);
    setErrorMessage("");
    setNotice("");
    signIn.reset();
  };

  if (!isLoaded) {
    return (
      <main className="jx-auth">
        <p className="jx-muted">Loading...</p>
      </main>
    );
  }

  // Password reset, waiting on the backend check (or it failed and can be retried)
  if (finishing) {
    return (
      <main className="jx-auth flex-col gap-6">
        <p className="jx-muted">Signing you in...</p>

        {errorMessage && (
          <ErrorNotice error={errorMessage} />
        )}

        {errorMessage && (
          <button
            type="button"
            onClick={checkSession}
            className="jx-btn jx-btn-primary"
          >
            <span>Try again</span>
          </button>
        )}
      </main>
    );
  }

  // Step 3: New password
  if (signIn.status === "needs_new_password") {
    return (
      <main className="jx-auth">
        <div className="jx-card jx-auth-card">
          {/* Main content */}
          <div className="jx-stack">
            {/* Header */}
            <div className="jx-stack-sm text-center">
              <span className="jx-seal mx-auto" aria-hidden="true">§</span>
              <h1>
                Set a new password
              </h1>

              <p className="jx-small jx-muted">
                Choose a new password for your account.
              </p>
            </div>

            {/* Form */}
            <div className="jx-stack">
              <form
                className="jx-stack"
                onSubmit={submitNewPassword}
                noValidate
              >
                {/* Password */}
                <div className="jx-field">
                  <label
                    htmlFor="password"
                    className="jx-label"
                  >
                    New password
                  </label>

                  <input
                    id="password"
                    name="password"
                    type="password"
                    placeholder="Create a new password"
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

                  <p className="jx-hint">
                    Must be at least 8 characters.
                  </p>
                </div>

                {errorMessage && (
                  <ErrorNotice error={errorMessage} />
                )}

                {/* Set password */}
                <button
                  type="submit"
                  disabled={fetchStatus === "fetching"}
                  className="jx-btn jx-btn-primary w-full"
                >
                  <span>
                    {fetchStatus === "fetching"
                      ? "Saving..."
                      : "Set new password"}
                  </span>
                </button>
              </form>
            </div>
          </div>
        </div>
      </main>
    );
  }

  // Step 2: Verify code
  if (codeSent) {
    return (
      <main className="jx-auth">
        <div className="jx-card jx-auth-card">
          {/* Main content */}
          <div className="jx-stack">
            {/* Header */}
            <div className="jx-stack-sm text-center">
              <span className="jx-seal mx-auto" aria-hidden="true">§</span>
              <h1>
                Check your email
              </h1>

              <p className="jx-small jx-muted">
                We sent a password reset code to
              </p>

              <p className="jx-label">{emailAddress}</p>
            </div>

            {/* Form */}
            <div className="jx-stack">
              <form className="jx-stack" onSubmit={verifyCode} noValidate>
                {/* Code */}
                <div className="jx-field">
                  <label
                    htmlFor="code"
                    className="jx-label"
                  >
                    Reset code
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
                      : "Verify code"}
                  </span>
                </button>

                {/* Back to email step */}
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

  // Step 1: Email
  return (
    <main className="jx-auth">
      <div className="jx-card jx-auth-card">
        {/* Main content */}
        <div className="jx-stack">
          {/* Header */}
          <div className="jx-stack-sm text-center">
            <span className="jx-seal mx-auto" aria-hidden="true">§</span>
            <h1>
              Reset your password
            </h1>

            <p className="jx-small jx-muted">
              Enter your email and we&apos;ll send you a reset code.
            </p>
          </div>

          {/* Form */}
          <div className="jx-stack">
            <form className="jx-stack" onSubmit={sendCode} noValidate>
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

              {errorMessage && (
                <ErrorNotice error={errorMessage} />
              )}

              {/* Send code */}
              <button
                type="submit"
                disabled={fetchStatus === "fetching"}
                className="jx-btn jx-btn-primary w-full"
              >
                <span>
                  {fetchStatus === "fetching"
                    ? "Sending..."
                    : "Send reset code"}
                </span>
              </button>
            </form>

            {/* Back to sign in */}
            <p className="jx-small jx-muted text-center">
              Remembered your password?{" "}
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
    </main>
  );
}
