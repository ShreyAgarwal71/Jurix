"use client";

import { useAuth, useSignIn, useSignUp } from "@clerk/nextjs";
import { isClerkAPIResponseError } from "@clerk/nextjs/errors";
import { redirect, useRouter } from "next/navigation";
import React from "react";

export default function Page() {
  const { signIn, errors, fetchStatus } = useSignIn();
  const { getToken, isLoaded } = useAuth();
  const router = useRouter();

  const [emailAddress, setEmailAddress] = React.useState("");
  const [password, setPassword] = React.useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    const { error } = await signIn.password({
      emailAddress,
      password,
    });
    if (error) {
      console.error(JSON.stringify(error, null, 2));

      //  For consideration: redirects when an user is not signed up
      // if (
      //   isClerkAPIResponseError(error) &&
      //   error.errors[0]?.code === "form_identifier_not_found"
      // ) {
      //   redirect("/authentication/sign-up");
      // }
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
        return;
      }

      const response = await fetch("http://localhost:8000/auth/me", {
        method: "GET",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-type": "application/json",
        },
      });

      if (!response.ok) {
        console.log("Authentication failed", response.status);
        return;
      }

      const user = await response.json();
      console.log("User: ", user);

      router.push("/");
    } catch (error) {
      console.error(error);
    }
  };

  if (!isLoaded) {
    return <div>Loading...</div>;
  }

  return (
    <>
      <h1>Sign in</h1>
      <form onSubmit={handleSubmit}>
        <div>
          <label htmlFor="email">Enter email address</label>
          <input
            id="email"
            name="email"
            type="email"
            value={emailAddress}
            onChange={(e) => setEmailAddress(e.target.value)}
          />
        </div>
        <div>
          <label htmlFor="password">Enter password</label>
          <input
            id="password"
            name="password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <button type="submit" disabled={fetchStatus === "fetching"}>
          Sign-in
        </button>
        {errors && <p>Email or password is incorrect.</p>}
      </form>

      {/* Debugging */}
      {errors && <p>{JSON.stringify(errors, null, 2)}</p>}
    </>
  );
}
