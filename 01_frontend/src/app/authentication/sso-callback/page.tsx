"use client";

import { useAuth, useClerk, useSignIn, useSignUp } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";

export default function Page() {
  const clerk = useClerk();
  const { signIn } = useSignIn();
  const { signUp } = useSignUp();
  const { getToken } = useAuth();
  const router = useRouter();
  const hasRun = useRef(false);

  const syncUserWithBackend = async () => {
    const token = await getToken();
    if (!token) {
      console.error("No Clerk session token found");
      return false;
    }
    try {
      const response = await fetch("http://localhost:8000/auth/me", {
        method: "GET",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
      });
      if (!response.ok) {
        console.error("Backend authentication failed:", response.status);
        return false;
      }

      const user = await response.json();
      console.log("User: ", user);
      router.push("/");
    } catch (error) {
      console.error(error);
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

      if (signIn.status === "complete") {
        await finalizeSignIn();
        return;
      }

      // Transfer signup to signin for registered accounts
      if (signUp.isTransferable) {
        await signIn.create({ transfer: true });
        const signInStatus = signIn.status as typeof signIn.status | "complete";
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
          console.log("Herffe");
          await finalizeSignUp();
          return;
        }
        return router.push("/");
      }

      if (signUp.status === "complete") {
        await finalizeSignUp();
        return;
      }

      // If signin/signup account with already active seesion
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
    })();
  }, [clerk, signIn, signUp]);

  return (
    <div>
      <div id="clerk-captcha"></div>
    </div>
  );
}
