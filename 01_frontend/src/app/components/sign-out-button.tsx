"use client";

import { useAuth, useClerk } from "@clerk/nextjs";

import { clearLastFailure } from "@/lib/failure-context";

export const SignOutButton = () => {
  const { signOut } = useClerk();
  const { isSignedIn } = useAuth();

  if (!isSignedIn) return null;

  return (
    <button
      onClick={() => {
        clearLastFailure();
        void signOut({ redirectUrl: "/" });
      }}
      className="jx-btn whitespace-nowrap sm:px-4"
    >
      Sign out
    </button>
  );
};
