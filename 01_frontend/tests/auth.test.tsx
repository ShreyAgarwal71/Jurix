import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import SignInPage from "../src/app/authentication/sign-in/page";
import SignUpPage from "../src/app/authentication/sign-up/page";
import ResetPasswordPage from "../src/app/authentication/reset-password/page";

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(),
  push: vi.fn(),
  fetch: vi.fn(),
  signedIn: false,
  signUp: {
    status: null as string | null,
    unverifiedFields: [] as string[],
    missingFields: [] as string[],
    password: vi.fn(),
    sso: vi.fn(),
    finalize: vi.fn(),
    reset: vi.fn(),
    verifications: { sendEmailCode: vi.fn(), verifyEmailCode: vi.fn() },
  },
  signIn: {
    status: null as string | null,
    password: vi.fn(),
    sso: vi.fn(),
    create: vi.fn(),
    finalize: vi.fn(),
    reset: vi.fn(),
    resetPasswordEmailCode: {
      sendCode: vi.fn(),
      verifyCode: vi.fn(),
      submitPassword: vi.fn(),
    },
  },
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    isLoaded: true,
    isSignedIn: mocks.signedIn,
    getToken: mocks.getToken,
  }),
  useSignUp: () => ({
    signUp: mocks.signUp,
    errors: { fields: {} },
    fetchStatus: "idle",
  }),
  useSignIn: () => ({
    signIn: mocks.signIn,
    errors: { fields: {} },
    fetchStatus: "idle",
  }),
}));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mocks.push, replace: vi.fn() }),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));
vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()), API_URL: "http://localhost:8000" }));

const ok = { error: null };
// What Clerk 7 returns for a refused field: the field's code sits in `errors`, the
// error's own code is always "api_response_error"
const clerkRefusal = (code: string, message: string) => ({
  code: "api_response_error",
  message,
  errors: [{ code, message }],
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal("fetch", mocks.fetch);
  mocks.signedIn = false;
  mocks.getToken.mockResolvedValue("test-token");
  mocks.fetch.mockResolvedValue({ status: 200, ok: true, json: async () => ({}) });
  Object.assign(mocks.signUp, {
    status: null,
    unverifiedFields: [],
    missingFields: [],
  });
  Object.assign(mocks.signIn, { id: undefined, status: null });
  mocks.signUp.password.mockResolvedValue(ok);
  mocks.signUp.sso.mockResolvedValue(ok);
  mocks.signUp.finalize.mockResolvedValue(ok);
  mocks.signUp.verifications.sendEmailCode.mockResolvedValue(ok);
  mocks.signUp.verifications.verifyEmailCode.mockResolvedValue(ok);
  mocks.signIn.password.mockResolvedValue(ok);
  mocks.signIn.sso.mockResolvedValue(ok);
  mocks.signIn.create.mockResolvedValue(ok);
  mocks.signIn.finalize.mockResolvedValue(ok);
  mocks.signIn.resetPasswordEmailCode.sendCode.mockResolvedValue(ok);
  mocks.signIn.resetPasswordEmailCode.verifyCode.mockResolvedValue(ok);
  mocks.signIn.resetPasswordEmailCode.submitPassword.mockResolvedValue(ok);
});

const button = (name: string) =>
  screen.getByRole("button", { name }) as HTMLButtonElement;
const submitForm = (name: string) =>
  fireEvent.submit(button(name).closest("form")!);
const change = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
const alertText = async () => (await screen.findByRole("alert")).textContent;

function expectBackendCheck() {
  expect(mocks.fetch).toHaveBeenCalledWith(
    "http://localhost:8000/auth/me",
    expect.objectContaining({
      headers: expect.any(Headers),
    }),
  );
  const call = mocks.fetch.mock.calls.find(([url]) => url.endsWith("/auth/me"));
  expect(call![1].headers.get("Authorization")).toBe("Bearer test-token");
}

describe("sign-up", () => {
  it("validates email and password before calling Clerk", async () => {
    render(<SignUpPage />);
    fireEvent.click(screen.getByRole("checkbox"));
    for (const [email, password, message] of [
      ["", "some-password", "Email is required."],
      ["test@example.com", "", "Please enter a password."],
    ] as const) {
      change("Email address", email);
      change("Password", password);
      submitForm("Create account");
      expect(await alertText()).toContain(message);
    }
    expect(mocks.signUp.password).not.toHaveBeenCalled();
  });

  it("does not reveal that an email is already registered", async () => {
    mocks.signUp.password.mockResolvedValue({
      error: clerkRefusal(
        "form_identifier_exists",
        "That email address is taken. Please try another.",
      ),
    });
    render(<SignUpPage />);
    change("Email address", "taken@example.com");
    change("Password", "some-password");
    fireEvent.click(screen.getByRole("checkbox"));
    submitForm("Create account");
    const text = await alertText();
    expect(text).toContain("We couldn't create an account with those details.");
    expect(text).not.toContain("taken");
    expect(mocks.signUp.verifications.sendEmailCode).not.toHaveBeenCalled();
  });

  it("shows a way on when already signed in", () => {
    mocks.signedIn = true;
    render(<SignUpPage />);
    const link = screen.getByRole("link", { name: "Go to homepage" });
    expect(link.getAttribute("href")).toBe("/");
  });

  // The terms calls the sign-up page makes after the code; `accept` is what
  // POST /terms/accept answers. Anything else (GET /auth/me) answers 200.
  const termsApi = (accept: { ok: boolean; status: number; json?: () => Promise<unknown> }) =>
    mocks.fetch.mockImplementation(async (url: string) => {
      if (url.endsWith("/terms/current"))
        return { ok: true, status: 200, json: async () => ({ version: "2026-10-04" }) };
      if (url.endsWith("/terms/accept")) return {json: async () => ({}), ...accept};
      return { ok: true, status: 200, json: async () => ({}) };
    });

  // Fills the form, waits for the code step and submits a code: the steps every
  // end-to-end sign-up test shares
  async function signUpThroughTheCode() {
    // Clerk's resource re-renders the page itself; the mock is a plain object
    mocks.signUp.password.mockImplementation(async () => {
      Object.assign(mocks.signUp, {
        status: "missing_requirements",
        unverifiedFields: ["email_address"],
      });
      return ok;
    });
    mocks.signUp.verifications.verifyEmailCode.mockImplementation(async () => {
      mocks.signUp.status = "complete";
      return ok;
    });
    const { rerender } = render(<SignUpPage />);
    change("Email address", "test@example.com");
    change("Password", "some-password");
    fireEvent.click(screen.getByRole("checkbox"));
    submitForm("Create account");
    // handleVerify keeps the state of the render it came from: the terms version must be
    // loaded before the code step renders, or /terms/accept is skipped
    await waitFor(() =>
      expect(mocks.signUp.verifications.sendEmailCode).toHaveBeenCalled(),
    );
    rerender(<SignUpPage />);
    change("Verification code", "123456");
    submitForm("Verify email");
  }

  it("records the terms acceptance after the code and opens the homepage", async () => {
    termsApi({ ok: true, status: 200, json: async () => ({}) });
    await signUpThroughTheCode();
    await waitFor(() => expect(mocks.push).toHaveBeenCalledWith("/"));
    expect(mocks.fetch).toHaveBeenCalledWith(
      "http://localhost:8000/terms/accept",
      expect.objectContaining({
        body: JSON.stringify({ version: "2026-10-04", accepted: true }),
      }),
    );
  });

  it("shows the API's message when the terms acceptance fails", async () => {
    termsApi({
      ok: false,
      status: 409,
      json: async () => ({
        error: {
          code: "email_already_registered",
          message: "This email address is already linked to another Jurix profile.",
        },
      }),
    });
    await signUpThroughTheCode();
    expect(await alertText()).toContain("already linked to another Jurix profile");
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
    expect(screen.getByRole("link", {name: "Return to sign in"})).toBeTruthy();
    expect(mocks.push).not.toHaveBeenCalled();
  });
});

describe("email verification", () => {
  beforeEach(() => {
    Object.assign(mocks.signUp, {
      status: "missing_requirements",
      unverifiedFields: ["email_address"],
    });
  });

  function enterCode(code = "123456") {
    render(<SignUpPage />);
    change("Verification code", code);
    submitForm("Verify email");
  }

  it("rejects an incorrect code without signing in", async () => {
    mocks.signUp.verifications.verifyEmailCode.mockResolvedValue({
      error: { code: "form_code_incorrect", message: "Incorrect code" },
    });
    enterCode();
    expect(await alertText()).toContain("That code didn't work.");
    expect(mocks.signUp.finalize).not.toHaveBeenCalled();
    expect(mocks.push).not.toHaveBeenCalled();
  });

  it("handles an expired code and lets the user request a new one", async () => {
    mocks.signUp.verifications.verifyEmailCode.mockResolvedValue({
      error: { code: "verification_expired", message: "Expired" },
    });
    enterCode();
    expect(await alertText()).toContain("request a new one");
    expect(mocks.signUp.finalize).not.toHaveBeenCalled();
    fireEvent.click(button("Send a new code"));
    await screen.findByText("A new code is on its way.");
    expect(mocks.signUp.verifications.sendEmailCode).toHaveBeenCalledTimes(1);
  });

  it.each([
    [403, "/terms"],
    [200, "/"],
  ])(
    "routes to the right page when /auth/me returns %i",
    async (status, route) => {
      mocks.signUp.verifications.verifyEmailCode.mockImplementation(
        async () => {
          mocks.signUp.status = "complete";
          return ok;
        },
      );
      mocks.fetch.mockResolvedValue({ status, ok: status === 200, json: async () => ({}) });
      enterCode();
      await waitFor(() => expect(mocks.push).toHaveBeenCalledWith(route));
      expect(mocks.signUp.finalize).toHaveBeenCalled();
      expectBackendCheck();
    },
  );

  it("returns to a new sign-up form with 'Use a different email'", () => {
    // Clerk's reset() hands the page an empty attempt and re-renders it; the mock is a plain
    // object, so the test empties it and re-renders by hand
    mocks.signUp.reset.mockImplementationOnce(() => {
      Object.assign(mocks.signUp, { status: null, unverifiedFields: [] });
    });
    const { rerender } = render(<SignUpPage />);
    const back = button("Use a different email");
    fireEvent.click(back);
    rerender(<SignUpPage />);
    expect(mocks.signUp.reset).toHaveBeenCalled();
    // The clicked button must leave the page with its form. Reused, it became the Create
    // account submit button before the browser finished the click, and the browser then
    // submitted the sign-up form by itself.
    expect(back.isConnected).toBe(false);
    expect(button("Create account")).not.toBe(back);
  });
});

describe("sign-in", () => {
  function signInWith(email: string, password: string) {
    render(<SignInPage />);
    change("Email address", email);
    change("Password", password);
    submitForm("Sign in");
  }

  it("validates email and password before calling Clerk", async () => {
    render(<SignInPage />);
    for (const [email, password, message] of [
      ["", "some-password", "Email is required."],
      ["test@example.com", "", "Password is required."],
    ] as const) {
      change("Email address", email);
      change("Password", password);
      submitForm("Sign in");
      expect(await alertText()).toContain(message);
    }
    expect(mocks.signIn.password).not.toHaveBeenCalled();
  });

  describe("with correct credentials", () => {
    beforeEach(() => {
      mocks.signIn.password.mockImplementation(async () => {
        mocks.signIn.status = "complete";
        return ok;
      });
    });

    it("sends the Clerk token to the backend and opens research", async () => {
      signInWith("test@example.com", "some-password");
      await waitFor(() => expect(mocks.push).toHaveBeenCalledWith("/research"));
      expect(mocks.signIn.password).toHaveBeenCalledWith({
        emailAddress: "test@example.com",
        password: "some-password",
      });
      expect(mocks.signIn.finalize).toHaveBeenCalled();
      expectBackendCheck();
    });

    it("sends users who have not accepted the terms to /terms", async () => {
      mocks.fetch.mockResolvedValue({ status: 403, ok: false, json: async () => ({}) });
      signInWith("test@example.com", "some-password");
      await waitFor(() => expect(mocks.push).toHaveBeenCalledWith("/terms"));
    });

    it("offers Try again when the backend check fails", async () => {
      mocks.fetch.mockResolvedValue({ status: 503, ok: false, json: async () => ({error:{code:"model_unavailable", message:"Sign-in verification is unavailable. Try again.", retryable:true}}) });
      signInWith("test@example.com", "some-password");
      await screen.findByRole("button", { name: "Try again" });
      expect(await alertText()).toContain(
        "Sign-in verification is unavailable.",
      );
      expect(mocks.push).not.toHaveBeenCalled();
      fireEvent.click(button("Try again"));
      await waitFor(() => expect(mocks.fetch).toHaveBeenCalledTimes(2));
    });
  });

  it.each([
    [
      "wrong password",
      "form_password_incorrect",
      "Password is incorrect. Try again.",
    ],
    [
      "unknown email",
      "form_identifier_not_found",
      "Couldn't find your account.",
    ],
  ])(
    "shows the same generic message for %s",
    async (_label, code, clerkMessage) => {
      mocks.signIn.password.mockResolvedValue({
        error: clerkRefusal(code, clerkMessage),
      });
      signInWith("someone@example.com", "wrong-password");
      const text = await alertText();
      expect(text).toContain("Incorrect email or password.");
      expect(text).not.toContain(clerkMessage);
      expect(mocks.signIn.finalize).not.toHaveBeenCalled();
      expect(mocks.fetch).not.toHaveBeenCalled();
      expect(mocks.push).not.toHaveBeenCalled();
    },
  );

  it("starts Google sign-in with the Google strategy", async () => {
    render(<SignInPage />);
    fireEvent.click(button("Continue with Google"));
    await waitFor(() =>
      expect(mocks.signIn.sso).toHaveBeenCalledWith(
        expect.objectContaining({ strategy: "oauth_google" }),
      ),
    );
  });

  it("discards a sign-in attempt left unfinished by an earlier try when the page opens", () => {
    // A wrong password leaves an attempt on Clerk's client; sso() would then do nothing
    Object.assign(mocks.signIn, { id: "attempt-left-over", status: "needs_first_factor" });
    render(<SignInPage />);
    expect(mocks.signIn.reset).toHaveBeenCalledTimes(1);
  });

  it("leaves a completed sign-in attempt alone when the page opens", () => {
    Object.assign(mocks.signIn, { id: "attempt-done", status: "complete" });
    render(<SignInPage />);
    expect(mocks.signIn.reset).not.toHaveBeenCalled();
  });

  it("shows a way on when already signed in", () => {
    mocks.signedIn = true;
    render(<SignInPage />);
    const link = screen.getByRole("link", { name: "Go to homepage" });
    expect(link.getAttribute("href")).toBe("/");
  });

  it("asks for help when Clerk needs another step", async () => {
    mocks.signIn.password.mockImplementation(async () => {
      mocks.signIn.status = "needs_second_factor";
      return ok;
    });
    signInWith("test@example.com", "some-password");
    expect(await alertText()).toContain("needs another step");
    expect(mocks.signIn.finalize).not.toHaveBeenCalled();
    expect(mocks.push).not.toHaveBeenCalled();
  });

  it("shows the message when finalize fails", async () => {
    mocks.signIn.password.mockImplementation(async () => {
      mocks.signIn.status = "complete";
      return ok;
    });
    mocks.signIn.finalize.mockResolvedValue({
      error: { code: "session_exists", message: "boom" },
    });
    signInWith("test@example.com", "some-password");
    expect(await alertText()).toContain("We couldn't finish signing you in.");
    expect(screen.getByRole("link", { name: "Go to homepage" })).toBeTruthy();
    expect(mocks.fetch).not.toHaveBeenCalled();
  });
});

describe("reset password", () => {
  const reset = mocks.signIn.resetPasswordEmailCode;

  async function requestCode(email = "test@example.com") {
    render(<ResetPasswordPage />);
    change("Email address", email);
    submitForm("Send reset code");
    await screen.findByText("Check your email");
  }

  it("requires an email before contacting Clerk", async () => {
    render(<ResetPasswordPage />);
    submitForm("Send reset code");
    expect(await alertText()).toContain("Email is required.");
    expect(mocks.signIn.create).not.toHaveBeenCalled();
  });

  it.each([
    ["registered email", ok],
    [
      "unregistered email",
      {
        error: clerkRefusal(
          "form_identifier_not_found",
          "Couldn't find your account.",
        ),
      },
    ],
  ])("shows the same next step for a %s", async (_label, result) => {
    mocks.signIn.create.mockResolvedValue(result);
    await requestCode();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByLabelText("Reset code")).toBeTruthy();
  });

  it("shows a generic error when the code cannot be sent", async () => {
    reset.sendCode.mockResolvedValue({
      error: { code: "internal_error", message: "boom" },
    });
    render(<ResetPasswordPage />);
    change("Email address", "test@example.com");
    submitForm("Send reset code");
    expect(await alertText()).toContain(
      "We couldn't send a reset code. Please try again.",
    );
  });

  it("handles an expired reset code and lets the user request a new one", async () => {
    reset.verifyCode.mockResolvedValue({
      error: { code: "verification_expired", message: "Expired" },
    });
    await requestCode();
    change("Reset code", "123456");
    submitForm("Verify code");
    expect(await alertText()).toContain("request a new one");
    fireEvent.click(button("Send a new code"));
    await screen.findByText("A new code is on its way.");
    expect(reset.sendCode).toHaveBeenCalledTimes(2);
  });

  it("goes back to the email step with 'Use a different email'", async () => {
    await requestCode();
    fireEvent.click(button("Use a different email"));
    expect(mocks.signIn.reset).toHaveBeenCalled();
    expect(screen.getByLabelText("Email address")).toBeTruthy();
  });

  describe("new password step", () => {
    beforeEach(() => {
      mocks.signIn.status = "needs_new_password";
    });

    it("rejects a password shorter than 8 characters", async () => {
      render(<ResetPasswordPage />);
      change("New password", "short");
      submitForm("Set new password");
      expect(await alertText()).toContain(
        "Your password must be at least 8 characters.",
      );
      expect(reset.submitPassword).not.toHaveBeenCalled();
    });

    it("signs the user in and runs the backend check", async () => {
      reset.submitPassword.mockImplementation(async () => {
        mocks.signIn.status = "complete";
        return ok;
      });
      render(<ResetPasswordPage />);
      change("New password", "a-brand-new-password");
      submitForm("Set new password");
      await waitFor(() => expect(mocks.push).toHaveBeenCalledWith("/research"));
      expect(reset.submitPassword).toHaveBeenCalledWith({
        password: "a-brand-new-password",
        signOutOfOtherSessions: true,
      });
      expect(mocks.signIn.finalize).toHaveBeenCalled();
      expectBackendCheck();
    });
  });
});
