"use client";

import { useAuth, useSignIn } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import React from "react";
import { API_URL } from "@/lib/api";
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
  const [errorMessage, setErrorMessage] = React.useState("");
  const [notice, setNotice] = React.useState("");

  // Step 1: Send the password reset code to the user's email
  const sendCode = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage("");
    setNotice("");

    if (!emailAddress.trim()) {
      setErrorMessage("Please enter your email address.");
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

        return;
      }

      router.push("/research");
    } catch (error) {
      console.error(error);
      setErrorMessage(
        "We couldn't reach the server. Check your connection and try again.",
      );
    }
  };

  // Step 3: Submit the new password
  const submitNewPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage("");
    setNotice("");

    if (!password) {
      setErrorMessage("Please enter a new password.");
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
      <main className="flex min-h-screen items-center justify-center bg-black text-white">
        <p className="text-neutral-400">Loading...</p>
      </main>
    );
  }

  // Password reset, waiting on the backend check (or it failed and can be retried)
  if (finishing) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-6 bg-black px-6 text-white">
        <p className="text-neutral-400">Signing you in...</p>

        {errorMessage && (
          <div
            role="alert"
            className="flex w-full max-w-xl items-start gap-3 rounded-[9px] border border-red-900/50 bg-red-950/40 px-4 py-3 text-sm text-red-300"
          >
            <p>{errorMessage}</p>
          </div>
        )}

        {errorMessage && (
          <button
            type="button"
            onClick={checkSession}
            className="flex h-[50px] w-full max-w-xl items-center justify-center gap-3 rounded-[9px] bg-white text-[16px] text-black transition hover:bg-[#d9d8d8] active:scale-[0.99]"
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
      <main className="min-h-screen bg-black px-6 text-white">
        <div className="mx-auto flex min-h-screen w-full max-w-xl flex-col">
          {/* Main content */}
          <div className="flex flex-1 flex-col justify-center py-12">
            {/* Header */}
            <div className="text-center">
              <h1 className="text-[40px] font-semibold leading-tight tracking-[-0.03em]">
                Set a new password
              </h1>

              <p className="mt-4 text-[16px] leading-6 text-neutral-400">
                Choose a new password for your account.
              </p>
            </div>

            {/* Form */}
            <div className="mt-12">
              <form
                className="space-y-6"
                onSubmit={submitNewPassword}
                noValidate
              >
                {/* Password */}
                <div>
                  <label
                    htmlFor="password"
                    className="mb-2 block text-[15px] font-medium"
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
                    className={`h-[52px] w-full rounded-[9px] border bg-neutral-900 px-4 text-[16px] text-white outline-none placeholder:text-neutral-500 transition focus:ring-2 focus:ring-white/10 ${
                      errorMessage
                        ? "border-red-700 focus:border-red-500"
                        : "border-neutral-800 focus:border-neutral-500"
                    }`}
                  />

                  <p className="mt-2 text-[13px] text-neutral-500">
                    Must be at least 8 characters.
                  </p>
                </div>

                {errorMessage && (
                  <div
                    role="alert"
                    className="flex items-start gap-3 rounded-[9px] border border-red-900/50 bg-red-950/40 px-4 py-3 text-sm text-red-300"
                  >
                    <p>{errorMessage}</p>
                  </div>
                )}

                {/* Set password */}
                <button
                  type="submit"
                  disabled={fetchStatus === "fetching"}
                  className="flex h-[50px] w-full items-center justify-center gap-3 rounded-[9px] bg-white text-[16px] text-black transition hover:bg-[#d9d8d8] active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-50"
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
      <main className="min-h-screen bg-black px-6 text-white">
        <div className="mx-auto flex min-h-screen w-full max-w-xl flex-col">
          {/* Main content */}
          <div className="flex flex-1 flex-col justify-center py-12">
            {/* Header */}
            <div className="text-center">
              <h1 className="text-[40px] font-semibold leading-tight tracking-[-0.03em]">
                Check your email
              </h1>

              <p className="mt-4 text-[16px] leading-6 text-neutral-400">
                We sent a password reset code to
              </p>

              <p className="mt-1 text-[16px] font-medium">{emailAddress}</p>
            </div>

            {/* Form */}
            <div className="mt-12">
              <form className="space-y-6" onSubmit={verifyCode} noValidate>
                {/* Code */}
                <div>
                  <label
                    htmlFor="code"
                    className="mb-2 block text-[15px] font-medium"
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
                      : "Verify code"}
                  </span>
                </button>

                {/* Back to email step */}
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

  // Step 1: Email
  return (
    <main className="min-h-screen bg-black px-6 text-white">
      <div className="mx-auto flex min-h-screen w-full max-w-xl flex-col">
        {/* Main content */}
        <div className="flex flex-1 flex-col justify-center py-12">
          {/* Header */}
          <div className="text-center">
            <h1 className="text-[40px] font-semibold leading-tight tracking-[-0.03em]">
              Reset your password
            </h1>

            <p className="mt-4 text-[16px] leading-6 text-neutral-400">
              Enter your email and we&apos;ll send you a reset code.
            </p>
          </div>

          {/* Form */}
          <div className="mt-12">
            <form className="space-y-6" onSubmit={sendCode} noValidate>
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

              {errorMessage && (
                <div
                  role="alert"
                  className="flex items-start gap-3 rounded-[9px] border border-red-900/50 bg-red-950/40 px-4 py-3 text-sm text-red-300"
                >
                  <p>{errorMessage}</p>
                </div>
              )}

              {/* Send code */}
              <button
                type="submit"
                disabled={fetchStatus === "fetching"}
                className="flex h-[50px] w-full items-center justify-center gap-3 rounded-[9px] bg-white text-[16px] text-black transition hover:bg-[#d9d8d8] active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-50"
              >
                <span>
                  {fetchStatus === "fetching"
                    ? "Sending..."
                    : "Send reset code"}
                </span>
              </button>
            </form>

            {/* Back to sign in */}
            <p className="mt-8 text-center text-[14px] text-neutral-500">
              Remembered your password?{" "}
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
    </main>
  );
}
