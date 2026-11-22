import "@testing-library/jest-dom/vitest";
import { StrictMode } from "react";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import Callback from "../src/app/authentication/sso-callback/page";

const mocks = vi.hoisted(() => ({
  push: vi.fn(),
  getToken: vi.fn(),
  fetch: vi.fn(),

  // Model session activation and cleanup.
  session: null as string | null,
  activated: false,

  clerk: {
    loaded: true,
    signOut: vi.fn(),
    setActive: vi.fn(),
  },

  signIn: {
    status: "complete",
    isTransferable: false,
    existingSession: null as null | { sessionId: string },
    finalize: vi.fn(),
    create: vi.fn(),
  },

  signUp: {
    status: "",
    isTransferable: false,
    existingSession: null as null | { sessionId: string },
    finalize: vi.fn(),
    create: vi.fn(),
  },
}));

vi.mock("@clerk/nextjs", () => ({
  useClerk: () => mocks.clerk,
  useAuth: () => ({
    getToken: mocks.getToken,
  }),
  useSignIn: () => ({
    signIn: mocks.signIn,
  }),
  useSignUp: () => ({
    signUp: mocks.signUp,
  }),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mocks.push,
  }),
}));

vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  API_URL: "http://localhost:8000",
}));

beforeEach(() => {
  vi.resetAllMocks();
  vi.stubGlobal("fetch", mocks.fetch);

  mocks.session = null;
  mocks.activated = false;
  mocks.clerk.loaded = true;

  Object.assign(mocks.signIn, {
    status: "complete",
    isTransferable: false,
    existingSession: null,
  });

  Object.assign(mocks.signUp, {
    status: "",
    isTransferable: false,
    existingSession: null,
  });

  const activate = async () => {
    mocks.session = "linked-session";
    mocks.activated = true;
    return { error: null };
  };

  mocks.signIn.finalize.mockImplementation(activate);
  mocks.signUp.finalize.mockImplementation(activate);
  mocks.clerk.setActive.mockImplementation(activate);

  mocks.clerk.signOut.mockImplementation(async () => {
    mocks.session = null;
  });

  mocks.getToken.mockImplementation(async () =>
    mocks.session ? "session-token" : null,
  );

  mocks.fetch.mockResolvedValue({
    ok: true,
    json: async () => ({
      id: 7,
      terms_accepted: true,
    }),
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("completes the callback once, syncs the backend and opens home", async () => {
  mocks.fetch.mockImplementation(async () => {
    // Backend sync must happen after session activation.
    expect(mocks.session).toBe("linked-session");

    return {
      ok: true,
      json: async () => ({
        id: 7,
        terms_accepted: true,
      }),
    };
  });

  render(
    <StrictMode>
      <Callback />
    </StrictMode>,
  );

  await waitFor(() => {
    expect(mocks.push).toHaveBeenCalledWith("/");
  });

  expect(mocks.signIn.finalize).toHaveBeenCalledTimes(1);

  expect(mocks.fetch).toHaveBeenCalledExactlyOnceWith(
    "http://localhost:8000/auth/sync",
    {
      method: "POST",
      headers: expect.any(Headers),
    },
  );
  expect(mocks.fetch.mock.calls[0][1].headers.get("Authorization")).toBe("Bearer session-token");

  expect(mocks.clerk.signOut).not.toHaveBeenCalled();
  expect(mocks.session).toBe("linked-session");
});

it("sends a new account to terms after syncing its profile", async () => {
  mocks.signIn.status = "";
  mocks.signUp.status = "complete";

  mocks.fetch.mockResolvedValue({
    ok: true,
    json: async () => ({
      id: 8,
      terms_accepted: false,
    }),
  });

  render(<Callback />);

  await waitFor(() => {
    expect(mocks.push).toHaveBeenCalledWith("/terms");
  });

  expect(mocks.signUp.finalize).toHaveBeenCalledTimes(1);
  expect(mocks.fetch).toHaveBeenCalledTimes(1);
  expect(mocks.session).toBe("linked-session");
});

it("transfers an existing-account sign-up into sign-in", async () => {
  mocks.signIn.status = "";
  mocks.signUp.isTransferable = true;

  mocks.signIn.create.mockImplementation(async () => {
    mocks.signIn.status = "complete";
    return { error: null };
  });

  render(<Callback />);

  await waitFor(() => {
    expect(mocks.push).toHaveBeenCalledWith("/");
  });

  expect(mocks.signIn.create).toHaveBeenCalledWith({
    transfer: true,
  });
  expect(mocks.signUp.finalize).not.toHaveBeenCalled();
});

it("transfers an unregistered sign-in into sign-up", async () => {
  mocks.signIn.status = "";
  mocks.signIn.isTransferable = true;

  mocks.signUp.create.mockImplementation(async () => {
    mocks.signUp.status = "complete";
    return { error: null };
  });

  render(<Callback />);

  await waitFor(() => {
    expect(mocks.push).toHaveBeenCalledWith("/");
  });

  expect(mocks.signUp.create).toHaveBeenCalledWith({
    transfer: true,
  });
  expect(mocks.signIn.finalize).not.toHaveBeenCalled();
});

it("syncs an existing Clerk session", async () => {
  mocks.signIn.status = "";
  mocks.signIn.existingSession = {
    sessionId: "existing-session",
  };

  render(<Callback />);

  await waitFor(() => {
    expect(mocks.push).toHaveBeenCalledWith("/");
  });

  expect(mocks.clerk.setActive).toHaveBeenCalledWith(
    expect.objectContaining({
      session: "existing-session",
    }),
  );
  expect(mocks.fetch).toHaveBeenCalledTimes(1);
});

it.each(["cancelled", "returned-error", "rejected-finalize", "transfer-error"])(
  "shows retry and remains signed out after %s",
  async (failure) => {
    if (failure === "cancelled") {
      mocks.signIn.status = "needs_first_factor";
    }

    if (failure === "returned-error") {
      mocks.signIn.finalize.mockResolvedValue({
        error: { message: "Failed" },
      });
    }

    if (failure === "rejected-finalize") {
      mocks.signIn.finalize.mockRejectedValue(new Error("Failed"));
    }

    if (failure === "transfer-error") {
      mocks.signUp.isTransferable = true;
      mocks.signIn.create.mockResolvedValue({
        error: { message: "Failed" },
      });
    }

    render(<Callback />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Please try again",
    );

    expect(mocks.clerk.signOut).toHaveBeenCalledTimes(1);
    expect(mocks.session).toBeNull();
    expect(mocks.push).not.toHaveBeenCalled();
    expect(mocks.fetch).not.toHaveBeenCalled();

    expect(
      screen.getByRole("link", {
        name: "Try signing in again",
      }),
    ).toHaveAttribute("href", "/authentication/sign-in");
  },
);

it.each(["http-error", "network-error", "missing-token", "invalid-response"])(
  "revokes an activated session after %s",
  async (failure) => {
    if (failure === "http-error") {
      mocks.fetch.mockResolvedValue({
        ok: false,
        status: 500,
      });
    }

    if (failure === "network-error") {
      mocks.fetch.mockRejectedValue(new Error("Offline"));
    }

    if (failure === "missing-token") {
      mocks.getToken.mockResolvedValue(null);
    }

    if (failure === "invalid-response") {
      mocks.fetch.mockResolvedValue({
        ok: true,
        json: async () => ({}),
      });
    }

    render(<Callback />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Please try again",
    );

    // The session existed before the failure.
    expect(mocks.activated).toBe(true);

    // The failure path must revoke it.
    expect(mocks.clerk.signOut).toHaveBeenCalledTimes(1);
    expect(mocks.session).toBeNull();
    expect(mocks.push).not.toHaveBeenCalled();

    if (failure === "missing-token") {
      expect(mocks.fetch).not.toHaveBeenCalled();
    }
  },
);
