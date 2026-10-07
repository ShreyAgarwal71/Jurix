"use client";

import { useAuth, useClerk, useSignIn, useSignUp } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { API_URL } from "@/lib/api";

export default function Page() {
  const clerk = useClerk();
  const { signIn } = useSignIn();
  const { signUp } = useSignUp();
  const { getToken } = useAuth();
  const router = useRouter();
  const hasRun = useRef(false);
  const [errorMessage, setErrorMessage] = useState("");

  const syncUserWithBackend = async () => {
    setErrorMessage("");

    try {
      const token = await getToken();

      if (!token) {
        console.error("No Clerk session token found");
        setErrorMessage(
          "We couldn't create your session. Please try signing in again.",
        );

        return false;
      }

      const response = await fetch(`${API_URL}/auth/me`, {
        method: "GET",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
      });

      // Signed in with Clerk but hasn't accepted the current terms yet
      if (response.status === 403) {
        router.push("/terms");
        return true;
      }

      if (!response.ok) {
        console.error("Backend authentication failed:", response.status);
        setErrorMessage(
          "Something went wrong while signing you in. Please try again.",
        );

        return false;
      }

      router.push("/research");
      return true;
    } catch (error) {
      console.error(error);
      setErrorMessage(
        "We couldn't reach the server. Check your connection and try again.",
      );

      return false;
    }
  };

  const navigateToSignIn = () => {
    router.push("/authentication/sign-in");
  };

  const finalizeSignIn = async () => {
    await signIn.finalize({
      navigate: async ({ session }) => {
        if (session?.currentTask) {
          console.log(session?.currentTask);
          return;
        }
      },
    });
    await syncUserWithBackend();
  };

  const finalizeSignUp = async () => {
    await signUp.finalize({
      navigate: async ({ session }) => {
        if (session?.currentTask) {
          console.log(session?.currentTask);
          return;
        }
      },
    });
    await syncUserWithBackend();
  };

  useEffect(() => {
    (async () => {
      if (!clerk.loaded || hasRun.current) {
        return;
      }

      // Prevent rerunning during active session
      hasRun.current = true;

      try {
        if (signIn.status === "complete") {
          await finalizeSignIn();
          return;
        }

        // Transfer signup to signin for registered accounts
        if (signUp.isTransferable) {
          await signIn.create({ transfer: true });
          const signInStatus = signIn.status as
            | typeof signIn.status
            | "complete";
          if (signInStatus === "complete") {
            await finalizeSignIn();
            return;
          }

          return navigateToSignIn();
        }

        if (
          signIn.status === "needs_first_factor" &&
          !signIn.supportedFirstFactors?.every(
            (f) => f.strategy === "enterprise_sso",
          )
        ) {
          return navigateToSignIn();
        }

        // Transfer to signup if user signs in with unregistered account
        if (signIn.isTransferable) {
          await signUp.create({ transfer: true });
          if (signUp.status === "complete") {
            await finalizeSignUp();
            return;
          }
          return router.push("/");
        }

        if (signUp.status === "complete") {
          await finalizeSignUp();
          return;
        }

        // If signin/signup account with already active session
        if (signIn.existingSession || signUp.existingSession) {
          const sessionId =
            signIn.existingSession?.sessionId ||
            signUp.existingSession?.sessionId;
          if (sessionId) {
            await clerk.setActive({
              session: sessionId,
              navigate: async ({ session }) => {
                if (session?.currentTask) {
                  console.log(session?.currentTask);
                  return;
                }
              },
            });
            await syncUserWithBackend();
            return;
          }
        }
      } catch (error) {
        console.error(error);
        setErrorMessage(
          "Something went wrong while signing you in with Google. Please try again.",
        );
      }
    })();
  }, [clerk, signIn, signUp]);

  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-6 bg-black px-6 text-white">
      {!errorMessage && <p className="text-neutral-400">Signing you in...</p>}

      {errorMessage && (
        <div className="w-full max-w-xl space-y-6">
          <div
            role="alert"
            className="flex items-start gap-3 rounded-[9px] border border-red-900/50 bg-red-950/40 px-4 py-3 text-sm text-red-300"
          >
            <p>{errorMessage}</p>
          </div>

          <button
            type="button"
            onClick={syncUserWithBackend}
            className="flex h-[50px] w-full items-center justify-center gap-3 rounded-[9px] bg-white text-[16px] text-black transition hover:bg-[#d9d8d8] active:scale-[0.99]"
          >
            <span>Try again</span>
          </button>

          <button
            type="button"
            onClick={navigateToSignIn}
            className="flex h-[50px] w-full items-center justify-center gap-3 rounded-[9px] border border-neutral-800 bg-neutral-900 text-[16px] transition hover:bg-neutral-800"
          >
            <span>Back to sign in</span>
          </button>
        </div>
      )}

      <div id="clerk-captcha"></div>
    </main>
  );
}
