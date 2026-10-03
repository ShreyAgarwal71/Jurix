"use client";

import { useAuth, useClerk } from "@clerk/nextjs";

export const SignOutButton = () => {
  const { signOut } = useClerk();
  const { isSignedIn } = useAuth();

  if (!isSignedIn) return null;

  return (
    <button onClick={() => signOut({ redirectUrl: "/authentication/sign-in" })}>
      Sign out
    </button>
  );
};
