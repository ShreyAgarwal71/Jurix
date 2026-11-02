"use client";

import { useAuth, useClerk } from "@clerk/nextjs";

export const SignOutButton = () => {
  const { signOut } = useClerk();
  const { isSignedIn } = useAuth();

  if (!isSignedIn) return null;

  return (
    <button
      onClick={() => signOut({ redirectUrl: "/" })}
      className="whitespace-nowrap rounded-lg border px-2 py-2 font-semibold sm:px-4"
    >
      Sign out
    </button>
  );
};
