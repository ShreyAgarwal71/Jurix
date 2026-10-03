"use client";

import { useAuth, useSignUp } from "@clerk/nextjs";
import { isClerkAPIResponseError } from "@clerk/nextjs/errors";
import { redirect, useRouter } from "next/navigation";
import React from "react";

export default function Page() {
  const { signUp, errors, fetchStatus } = useSignUp();
  const { isSignedIn } = useAuth();
  const router = useRouter();

  const [emailAddress, setEmailAddress] = React.useState("");
  // Only current requirements for password are 8 characters min and not a compromised password.
  const [password, setPassword] = React.useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    const { error } = await signUp.password({
      emailAddress,
      password,
    });
    if (error) {
      // If email is already signed up, return this email cannot be used for signing up.
      console.error(JSON.stringify(error, null, 2));
    }

    if (!error) await signUp.verifications.sendEmailCode();
  };

  const handleVerify = async (formData: FormData) => {
    const code = formData.get("code") as string;

    await signUp.verifications.verifyEmailCode({
      code,
    });

    if (signUp.status === "complete") {
      await signUp.finalize({
        // Redirect the user to the home page after signing up
        navigate: ({ session, decorateUrl }) => {
          if (session?.currentTask) {
            console.log(session?.currentTask);
            return;
          }

          // If no session tasks, navigate the signed-in user to the home page
          const url = decorateUrl("/");
          if (url.startsWith("http")) {
            window.location.href = url;
          } else {
            router.push(url);
          }
        },
      });
    } else {
      // Fallback: sign-up not complete
      console.error("Sign-up attempt not complete:", signUp);
    }
  };

  if (signUp.status === "complete" || isSignedIn) {
    return null;
  }

  if (
    signUp.status === "missing_requirements" &&
    signUp.unverifiedFields.includes("email_address") &&
    signUp.missingFields.length === 0
  ) {
    return (
      <>
        <h1>Verify your account</h1>
        <form action={handleVerify}>
          <div>
            <label htmlFor="code">Code</label>
            <input id="code" name="code" type="text" />
          </div>
          # If code is wrong, return text: "Code is wrong, try again.", else
          return "Something went wrong"
          {errors.fields.code && <p>{errors.fields.code.message}</p>}
          <button type="submit" disabled={fetchStatus === "fetching"}>
            Verify
          </button>
        </form>
        <button onClick={() => signUp.verifications.sendEmailCode()}>
          I need a new code
        </button>
      </>
    );
  }

  return (
    <>
      <h1>Sign up</h1>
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
        {/* TODO: Add a password-specific error */}
        <button type="submit" disabled={fetchStatus === "fetching"}>
          Sign-up
        </button>
        {(errors.fields.emailAddress || errors.fields.password) && (
          <p>Email or password is incorrect.</p>
        )}
      </form>

      {/* Debugging */}
      {errors && <p>{JSON.stringify(errors, null, 2)}</p>}

      <div id="clerk-captcha" />
    </>
  );
}
