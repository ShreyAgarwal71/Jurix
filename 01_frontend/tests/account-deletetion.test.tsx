import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DeleteAccount } from "../src/app/settings/delete-account";
import SettingsPage from "../src/app/settings/page";
import { AccountDeletedNotice } from "../src/app/components/account-deleted-notice";
import {
  DELETED_MESSAGE,
  DELETION_FAILED,
  DELETION_PENDING,
  DELETION_UNCONFIRMED,
  DELETION_NOTICE,
} from "../src/lib/account-deletion";
import { ApiError } from "../src/lib/api";
import {
  clearLastFailure,
  getLastFailure,
  recordFailure,
} from "../src/lib/failure-context";

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  signOut: vi.fn(),
  apiRequest: vi.fn(),
  getSettings: vi.fn(),
  updateSettings: vi.fn(),
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    isLoaded: true,
    isSignedIn: true,
    getToken: mocks.getToken,
    signOut: mocks.signOut,
  }),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));

vi.mock("../src/lib/settings", () => ({
  getSettings: mocks.getSettings,
  updateSettings: mocks.updateSettings,
}));

vi.mock("../src/lib/api", async (original) => ({
  ...(await original<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
}));

// Report-list behavior is covered in problem-reports.test.tsx.
vi.mock("../src/app/settings/my-reports", () => ({
  MyProblemReports: () => null,
}));

beforeEach(() => {
  vi.clearAllMocks();
  clearLastFailure();
  localStorage.clear();
  sessionStorage.clear();

  mocks.signOut.mockResolvedValue(undefined);
  mocks.getSettings.mockResolvedValue({
    email: "a@example.test",
    display_name: null,
    default_jurisdiction: null,
    theme: "system",
    walkthrough_seen: false,
  });

  mocks.apiRequest.mockImplementation(
    async (_path: string, _token: string, options: RequestInit) =>
      options?.method === "DELETE"
        ? { deleted: true }
        : {
            account: true,
            counts: {
              matters: 2,
              notes: 3,
              documents: 4,
              research_requests: 5,
              answers: 6,
            },
          },
  );

  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };

  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute("open");
  };
});

afterEach(() => {
  cleanup();
  clearLastFailure();
});

async function open() {
  fireEvent.click(screen.getByRole("button", { name: "Delete my account" }));

  const dialog = await screen.findByRole("dialog");
  await within(dialog).findByText("Matters");
  return dialog;
}

function type(value = "DELETE") {
  fireEvent.change(screen.getByLabelText("Type DELETE to confirm"), {
    target: { value },
  });
}

function confirm(dialog: HTMLElement) {
  fireEvent.click(
    within(dialog).getByRole("button", { name: "Delete my account" }),
  );
}

describe("account deletion", () => {
  it("shows counts for every owned category and the account", async () => {
    render(<DeleteAccount />);
    const dialog = await open();

    for (const [label, count] of [
      ["Matters", "2"],
      ["Notes", "3"],
      ["Documents", "4"],
      ["Research requests", "5"],
      ["Answers", "6"],
      ["Account", "1"],
    ]) {
      expect(
        within(dialog).getByText(label).nextElementSibling?.textContent,
      ).toBe(count);
    }

    expect(mocks.apiRequest).toHaveBeenCalledWith(
      "/users/me/deletion-preview",
      "test-token",
      { cache: "no-store" },
    );
  });

  it.each(["", "delete", "DELETE ", " DELETE", "Delete"])(
    "refuses confirmation %j",
    async (value) => {
      render(<DeleteAccount />);
      const dialog = await open();
      type(value);

      expect(
        (
          within(dialog).getByRole("button", {
            name: "Delete my account",
          }) as HTMLButtonElement
        ).disabled,
      ).toBe(true);

      fireEvent.submit(dialog.querySelector("form")!);

      expect(
        mocks.apiRequest.mock.calls.some(
          (call) => call[2]?.method === "DELETE",
        ),
      ).toBe(false);
    },
  );

  it("cancels without deleting or signing out and restores focus", async () => {
    render(<DeleteAccount />);
    const dialog = await open();

    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(mocks.signOut).not.toHaveBeenCalled();

    expect(document.activeElement).toBe(
      screen.getByRole("button", { name: "Delete my account" }),
    );

    expect(
      mocks.apiRequest.mock.calls.some((call) => call[2]?.method === "DELETE"),
    ).toBe(false);
  });

  it("enables exact DELETE, sends it once, clears private state and signs out", async () => {
    recordFailure("classification_timeout", "private-reference");
    localStorage.setItem("jurix-private-draft", "private text");
    sessionStorage.setItem("jurix:last-failure", "private diagnostic");
    localStorage.setItem("unrelated", "preserve");

    render(<DeleteAccount />);
    const dialog = await open();
    type();

    expect(
      (
        within(dialog).getByRole("button", {
          name: "Delete my account",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(false);

    confirm(dialog);

    await waitFor(() =>
      expect(mocks.signOut).toHaveBeenCalledWith({
        redirectUrl: "/?account_deleted=1",
      }),
    );

    expect(mocks.apiRequest).toHaveBeenCalledWith("/users/me", "test-token", {
      method: "DELETE",
      body: JSON.stringify({ confirmation: "DELETE" }),
    });

    expect(
      mocks.apiRequest.mock.calls.filter(
        (call) => call[2]?.method === "DELETE",
      ),
    ).toHaveLength(1);

    expect(getLastFailure()).toBeNull();
    expect(localStorage.getItem("jurix-private-draft")).toBeNull();
    expect(sessionStorage.getItem("jurix:last-failure")).toBeNull();
    expect(localStorage.getItem("unrelated")).toBe("preserve");
    expect(sessionStorage.getItem(DELETION_NOTICE)).toBe("true");
  });

  it("shows the rollback message only for a confirmed rollback", async () => {
    render(<DeleteAccount />);
    const dialog = await open();

    mocks.apiRequest.mockRejectedValue(
      new ApiError(DELETION_FAILED, 503, "account_deletion_failed"),
    );

    type();
    confirm(dialog);

    expect((await screen.findByRole("alert")).textContent).toBe(
      DELETION_FAILED,
    );
    expect(mocks.signOut).not.toHaveBeenCalled();
  });

  it("preserves pending state and permits an authenticated reconciliation retry", async () => {
    render(<DeleteAccount />);
    const dialog = await open();

    mocks.apiRequest.mockRejectedValueOnce(
      new ApiError(DELETION_PENDING, 503, "account_deletion_pending"),
    );

    type();
    confirm(dialog);

    expect((await screen.findByRole("alert")).textContent).toBe(
      DELETION_PENDING,
    );

    expect(
      (
        within(dialog).getByRole("button", {
          name: "Close",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(false);

    fireEvent.click(
      within(dialog).getByRole("button", {
        name: "Check deletion again",
      }),
    );

    await waitFor(() => expect(mocks.signOut).toHaveBeenCalledOnce());
  });

  it("does not claim nothing was removed when the response was lost", async () => {
    render(<DeleteAccount />);
    const dialog = await open();

    mocks.apiRequest.mockRejectedValueOnce(
      new TypeError("Network disconnected"),
    );

    type();
    confirm(dialog);

    expect((await screen.findByRole("alert")).textContent).toBe(
      DELETION_UNCONFIRMED,
    );
    expect(mocks.signOut).not.toHaveBeenCalled();
  });

  it("lets the user close the dialog when the outcome is unknown", async () => {
    render(<DeleteAccount />);
    const dialog = await open();

    expect(
      (
        within(dialog).getByRole("button", {
          name: "Cancel",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(false);

    mocks.apiRequest.mockRejectedValueOnce(
      new TypeError("Network disconnected"),
    );

    type();
    confirm(dialog);

    expect((await screen.findByRole("alert")).textContent).toBe(
      DELETION_UNCONFIRMED,
    );

    expect(
      (
        within(dialog).getByRole("button", {
          name: "Close",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(false);
    expect(within(dialog).queryByRole("button", { name: "Cancel" })).toBeNull();

    fireEvent.click(within(dialog).getByRole("button", { name: "Close" }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(mocks.signOut).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(
      screen.getByRole("button", { name: "Delete my account" }),
    );
  });

  it("closes on Escape when the outcome is unknown", async () => {
    render(<DeleteAccount />);
    const dialog = await open();

    mocks.apiRequest.mockRejectedValueOnce(
      new TypeError("Network disconnected"),
    );

    type();
    confirm(dialog);

    await screen.findByRole("alert");

    fireEvent(dialog, new Event("cancel", { cancelable: true }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(mocks.signOut).not.toHaveBeenCalled();
  });

  it("disables the left button while the deletion request runs", async () => {
    render(<DeleteAccount />);
    const dialog = await open();

    mocks.apiRequest.mockImplementationOnce(() => new Promise(() => {}));

    type();
    confirm(dialog);

    await within(dialog).findByRole("button", { name: "Deleting…" });

    expect(
      (
        within(dialog).getByRole("button", {
          name: "Cancel",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(true);
  });

  it("does not send a second deletion when sign-out fails", async () => {
    mocks.signOut.mockRejectedValueOnce(new Error("Sign-out interrupted"));

    render(<DeleteAccount />);
    const dialog = await open();
    type();
    confirm(dialog);

    expect((await screen.findByRole("alert")).textContent).toContain(
      "Your account was deleted. Sign-out did not finish.",
    );

    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));

    await waitFor(() => expect(mocks.signOut).toHaveBeenCalledTimes(2));

    expect(
      mocks.apiRequest.mock.calls.filter(
        (call) => call[2]?.method === "DELETE",
      ),
    ).toHaveLength(1);
  });

  it("shows the success message on landing once", async () => {
    sessionStorage.setItem(DELETION_NOTICE, "true");

    const { unmount } = render(<AccountDeletedNotice />);

    expect(await screen.findByText(DELETED_MESSAGE)).toBeTruthy();
    expect(sessionStorage.getItem(DELETION_NOTICE)).toBeNull();

    unmount();
    render(<AccountDeletedNotice />);

    expect(screen.queryByText(DELETED_MESSAGE)).toBeNull();
  });

  it("keeps deletion accessible in Settings without current terms", async () => {
    mocks.getSettings.mockRejectedValueOnce(
      new ApiError("Accept terms", 403, "terms_acceptance_required"),
    );

    render(<SettingsPage />);

    await screen.findByRole("link", {
      name: "current research terms",
    });

    expect(await open()).toBeTruthy();
  });
});
