"use client";

import { useAuth, useSignIn } from "@clerk/nextjs";
import { OAuthStrategy } from "@clerk/nextjs/types";
import { useRouter } from "next/navigation";
import React from "react";
import { API_URL } from "@/lib/api";
import Link from "next/link";

export default function Page() {
  const { signIn, errors, fetchStatus } = useSignIn();
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const router = useRouter();

  const [emailAddress, setEmailAddress] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [errorMessage, setErrorMessage] = React.useState("");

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
      console.error(JSON.stringify(error, null, 2));
      setErrorMessage(
        error.code === "form_identifier_not_found" ||
          error.code === "form_password_incorrect"
          ? "Incorrect email or password."
          : error.message,
      );
      return;
    }
    if (signIn.status !== "complete") {
      console.error("Sign-in attempt not complete:", signIn);
      return;
    }

    try {
      await signIn.finalize();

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
    }
  };

  const signInWith = async (strategy: OAuthStrategy) => {
    const { error } = await signIn.sso({
      strategy,
      redirectCallbackUrl: "/authentication/sso-callback",
      redirectUrl: "/",
    });
    console.log(error);
    if (error) {
      console.error(JSON.stringify(error, null, 2));
      setErrorMessage(
        "Something went wrong while signing in with Google. Please try again.",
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
  // Account created, waiting on the backend check (or it failed and can be retried)
  if (signIn.status === "complete" || isSignedIn) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-6 bg-black px-6 text-white">
        <p className="text-neutral-400">You&apos;re already signed in.</p>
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
              onClick={() => signInWith("oauth_google")}
              className="flex h-[50px] w-full items-center justify-center gap-3 rounded-[9px] border border-neutral-800 bg-neutral-900 text-[16px] transition hover:bg-neutral-800"
            >
              <span>Continue with Google</span>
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
