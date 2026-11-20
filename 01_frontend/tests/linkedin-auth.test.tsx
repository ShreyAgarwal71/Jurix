import "@testing-library/jest-dom/vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import SignInPage from "../src/app/authentication/sign-in/page";

const mocks = vi.hoisted(() => ({
  push: vi.fn(),
  getToken: vi.fn(),
  fetch: vi.fn(),
  isLoaded: true,
  isSignedIn: false,
  signIn: {
    id: undefined as string | undefined,
    status: null as string | null,
    sso: vi.fn(),
    password: vi.fn(),
    finalize: vi.fn(),
    reset: vi.fn(),
  },
}));

vi.mock("@clerk/nextjs", () => ({
  useSignIn: () => ({
    signIn: mocks.signIn,
    errors: { fields: {} },
    fetchStatus: "idle",
  }),
  useAuth: () => ({
    isLoaded: mocks.isLoaded,
    isSignedIn: mocks.isSignedIn,
    getToken: mocks.getToken,
  }),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mocks.push,
  }),
}));

vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));

vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  API_URL: "http://api.test",
}));

beforeEach(() => {
  vi.resetAllMocks();

  mocks.isLoaded = true;
  mocks.isSignedIn = false;
  mocks.signIn.id = undefined;
  mocks.signIn.status = null;
  mocks.signIn.sso.mockResolvedValue({ error: null });

  vi.stubGlobal("fetch", mocks.fetch);

  // Suppress the debug output in the pasted implementation.
  vi.spyOn(console, "log").mockImplementation(() => {});
  vi.spyOn(console, "warn").mockImplementation(() => {});
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const linkedInButton = () =>
  screen.getByRole("button", {
    name: "Continue with LinkedIn",
  });

describe("LinkedIn sign-in", () => {
  it("renders a non-submit LinkedIn button", () => {
    render(<SignInPage />);

    expect(linkedInButton()).toBeEnabled();
    expect(linkedInButton()).toHaveAttribute("type", "button");
  });

  it("starts OIDC with the correct callback and success URLs", async () => {
    render(<SignInPage />);
    fireEvent.click(linkedInButton());

    await waitFor(() => {
      expect(mocks.signIn.sso).toHaveBeenCalledExactlyOnceWith({
        strategy: "oauth_linkedin_oidc",
        redirectCallbackUrl: "/authentication/sso-callback",
        redirectUrl: "/",
      });
    });

    // Starting OAuth should not submit the password form or
    // perform the callback's work.
    expect(mocks.signIn.password).not.toHaveBeenCalled();
    expect(mocks.signIn.finalize).not.toHaveBeenCalled();
    expect(mocks.getToken).not.toHaveBeenCalled();
    expect(mocks.fetch).not.toHaveBeenCalled();
    expect(mocks.push).not.toHaveBeenCalled();
  });

  it("shows no error when Clerk accepts the OAuth request", async () => {
    render(<SignInPage />);
    fireEvent.click(linkedInButton());

    await waitFor(() => {
      expect(mocks.signIn.sso).toHaveBeenCalledTimes(1);
    });

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    // Clerk owns navigation at this stage.
    expect(mocks.push).not.toHaveBeenCalled();
  });

  it("shows the LinkedIn retry message when Clerk returns an error", async () => {
    mocks.signIn.sso.mockResolvedValueOnce({
      error: {
        code: "oauth_access_denied",
        message: "Private provider detail",
      },
    });

    render(<SignInPage />);
    fireEvent.click(linkedInButton());

    const alert = await screen.findByRole("alert");

    expect(alert).toHaveTextContent(
      "Something went wrong while signing in with LinkedIn authentication. Please try again.",
    );
    expect(alert).not.toHaveTextContent("Private provider detail");

    expect(mocks.signIn.finalize).not.toHaveBeenCalled();
    expect(mocks.getToken).not.toHaveBeenCalled();
    expect(mocks.fetch).not.toHaveBeenCalled();
    expect(mocks.push).not.toHaveBeenCalled();
  });

  it("allows another OAuth attempt after an error", async () => {
    mocks.signIn.sso
      .mockResolvedValueOnce({
        error: {
          code: "oauth_access_denied",
          message: "Cancelled",
        },
      })
      .mockResolvedValueOnce({ error: null });

    render(<SignInPage />);
    fireEvent.click(linkedInButton());

    await screen.findByRole("alert");

    fireEvent.click(linkedInButton());

    await waitFor(() => {
      expect(mocks.signIn.sso).toHaveBeenCalledTimes(2);
    });
  });

  it("resets an unfinished Clerk attempt when the page opens", () => {
    mocks.signIn.id = "unfinished-attempt";
    mocks.signIn.status = "needs_first_factor";

    render(<SignInPage />);

    expect(mocks.signIn.reset).toHaveBeenCalledTimes(1);
  });

  it("shows loading before Clerk is ready", () => {
    mocks.isLoaded = false;

    render(<SignInPage />);

    expect(screen.getByText("Loading...")).toBeInTheDocument();

    expect(
      screen.queryByRole("button", {
        name: "Continue with LinkedIn",
      }),
    ).not.toBeInTheDocument();

    expect(mocks.signIn.sso).not.toHaveBeenCalled();
  });

  it.each(["active-session", "completed-attempt"])(
    "offers the homepage instead of OAuth for %s",
    (state) => {
      if (state === "active-session") {
        mocks.isSignedIn = true;
      } else {
        mocks.signIn.id = "finished-attempt";
        mocks.signIn.status = "complete";
      }

      render(<SignInPage />);

      expect(
        screen.getByRole("link", {
          name: "Go to homepage",
        }),
      ).toHaveAttribute("href", "/");

      expect(
        screen.queryByRole("button", {
          name: "Continue with LinkedIn",
        }),
      ).not.toBeInTheDocument();

      expect(mocks.signIn.reset).not.toHaveBeenCalled();
      expect(mocks.signIn.sso).not.toHaveBeenCalled();
    },
  );

  it("keeps Google sign-in on its own provider strategy", async () => {
    render(<SignInPage />);

    fireEvent.click(
      screen.getByRole("button", {
        name: "Continue with Google",
      }),
    );

    await waitFor(() => {
      expect(mocks.signIn.sso).toHaveBeenCalledExactlyOnceWith({
        strategy: "oauth_google",
        redirectCallbackUrl: "/authentication/sso-callback",
        redirectUrl: "/",
      });
    });
  });
});
