"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth, useClerk, useSignIn, useSignUp } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { ApiError, apiRequest } from "@/lib/api";

export default function Page() {
  const clerk = useClerk();
  const { signIn } = useSignIn();
  const { signUp } = useSignUp();
  const { getToken } = useAuth();
  const router = useRouter();

  // Reuse the same operation across rerenders and StrictMode effects.
  const completion = useRef<Promise<string> | null>(null);
  const [errorMessage, setErrorMessage] = useState<Error | string>("");

  useEffect(() => {
    if (!clerk.loaded) return;

    let cancelled = false;

    async function completeSignIn(): Promise<string> {
      try {
        // Existing account: transfer sign-up into sign-in.
        if (signUp.isTransferable) {
          const result = await signIn.create({
            transfer: true,
          });

          if (result.error) throw result.error;
        } else if (signIn.isTransferable) {
          // New account: transfer sign-in into sign-up.
          const result = await signUp.create({
            transfer: true,
          });

          if (result.error) throw result.error;
        }

        const navigate = async ({
          session,
        }: {
          session: { currentTask?: unknown } | null;
        }) => {
          if (session?.currentTask) {
            throw new Error("Additional verification required");
          }
        };

        if (signIn.status === "complete") {
          const result = await signIn.finalize({
            navigate,
          });

          if (result.error) throw result.error;
        } else if (signUp.status === "complete") {
          const result = await signUp.finalize({
            navigate,
          });

          if (result.error) throw result.error;
        } else {
          const sessionId =
            signIn.existingSession?.sessionId ||
            signUp.existingSession?.sessionId;

          if (!sessionId) {
            throw new Error("Incomplete social sign-in");
          }

          await clerk.setActive({
            session: sessionId,
            navigate,
          });
        }

        const token = await getToken();

        if (!token) {
          throw new Error("Missing session token");
        }

        const body = await apiRequest("/auth/sync", token, {method: "POST"});

        if (typeof body.terms_accepted !== "boolean") {
          throw new Error("Invalid backend response");
        }

        // Existing users go home; new users review terms first.
        return body.terms_accepted ? "/" : "/terms";
      } catch (error) {
        // Finalization may have activated a session before sync failed.
        try {
          await clerk.signOut();
        } catch {
          // Still show the retry path if Clerk cannot be reached.
        }

        if (error instanceof ApiError) throw error;
        throw new Error("Social sign-in was cancelled or failed. Please try again.");
      }
    }

    completion.current ??= completeSignIn();

    void completion.current.then(
      (destination) => {
        if (!cancelled) {
          router.push(destination);
        }
      },
      () => {
        if (!cancelled) {
          setErrorMessage(
            "Social sign-in was cancelled or failed. Please try again.",
          );
        }
      },
    );

    return () => {
      cancelled = true;
    };
  }, [clerk, signIn, signUp, getToken, router]);

  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-6 bg-black px-6 text-white">
      {errorMessage ? (
        <>
          <ErrorNotice messageClassName="text-red-300" error={errorMessage} />

          <a
            href="/authentication/sign-in"
            className="rounded-lg border border-neutral-800 px-4 py-3"
          >
            Try signing in again
          </a>
        </>
      ) : (
        <p className="text-neutral-400">Signing you in...</p>
      )}

      <div id="clerk-captcha" />
    </main>
  );
}
