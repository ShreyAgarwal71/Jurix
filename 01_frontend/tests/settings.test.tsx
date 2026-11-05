import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import SettingsPage from "../src/app/settings/page";
import { THEME_CHANGED } from "../src/app/components/theme-sync";
import { ApiError } from "../src/lib/api";

// Tests for /settings (US-04-A, T-76 and T-78). Clerk, next/link and the settings requests are
// mocked, so no server or account is needed.

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  getSettings: vi.fn(),
  updateSettings: vi.fn(),
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: true, getToken: mocks.getToken }),
}));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));
vi.mock("../src/lib/settings", () => ({
  getSettings: mocks.getSettings,
  updateSettings: mocks.updateSettings,
}));

const STORED = {
  email: "rachel@example.com",
  display_name: "Rachel",
  default_jurisdiction: "US-IN",
  theme: "system",
  walkthrough_seen: false,
};

function field(label: string) {
  return screen.getByLabelText(label) as HTMLInputElement | HTMLSelectElement;
}

function change(label: string, value: string) {
  fireEvent.change(field(label), { target: { value } });
}

function save() {
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
}

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mocks.getSettings.mockResolvedValue(STORED);
  mocks.updateSettings.mockImplementation(async (_token: string, changes: object) => ({
    ...STORED,
    ...changes,
  }));
});

describe("settings page", () => {
  it("shows the display name, email, default jurisdiction and theme, each editable", async () => {
    render(<SettingsPage />);

    expect(((await screen.findByLabelText("Display name")) as HTMLInputElement).value).toBe(
      "Rachel",
    );
    expect(screen.getByText("rachel@example.com")).toBeTruthy();
    expect(field("Default jurisdiction").value).toBe("US-IN");
    expect(field("Display theme").value).toBe("system");
  });

  it("saves the changed settings and shows Saved", async () => {
    mocks.updateSettings.mockResolvedValue({
      ...STORED,
      display_name: "Ray",
      default_jurisdiction: "US-FED",
      theme: "dark",
    });
    render(<SettingsPage />);
    await screen.findByLabelText("Display name");

    change("Display name", "  Ray  ");
    change("Default jurisdiction", "US-FED");
    change("Display theme", "dark");
    save();

    expect((await screen.findByRole("status")).textContent).toBe("Saved");
    expect(mocks.updateSettings).toHaveBeenCalledWith("test-token", {
      display_name: "  Ray  ",
      default_jurisdiction: "US-FED",
      theme: "dark",
    });
    expect(field("Display name").value).toBe("Ray");
  });

  it("hides Saved again after any change", async () => {
    render(<SettingsPage />);
    await screen.findByLabelText("Display name");
    save();
    await screen.findByText("Saved");

    change("Display theme", "light");

    expect(screen.queryByText("Saved")).toBeNull();
  });

  it("refuses a cleared display name and sends nothing", async () => {
    render(<SettingsPage />);
    await screen.findByLabelText("Display name");

    change("Display name", "   ");
    save();

    expect(await screen.findByText("Display name is required")).toBeTruthy();
    expect(mocks.updateSettings).not.toHaveBeenCalled();
    expect(screen.queryByText("Saved")).toBeNull();
  });

  it("lets an account with no name save its theme", async () => {
    mocks.getSettings.mockResolvedValue({ ...STORED, display_name: null });
    render(<SettingsPage />);
    await screen.findByLabelText("Display name");

    change("Display theme", "dark");
    save();

    await screen.findByText("Saved");
    expect(mocks.updateSettings).toHaveBeenCalledWith("test-token", {
      default_jurisdiction: "US-IN",
      theme: "dark",
    });
  });

  it("sends null when No default is chosen", async () => {
    render(<SettingsPage />);
    await screen.findByLabelText("Display name");

    change("Default jurisdiction", "");
    save();

    await screen.findByText("Saved");
    expect(mocks.updateSettings.mock.calls[0][1].default_jurisdiction).toBeNull();
  });

  it("shows the server's message when saving fails", async () => {
    mocks.updateSettings.mockRejectedValue(
      new ApiError("Something went wrong on our side.", 500, "internal_error"),
    );
    render(<SettingsPage />);
    await screen.findByLabelText("Display name");

    save();

    expect((await screen.findByRole("alert")).textContent).toBe(
      "Something went wrong on our side.",
    );
    expect(screen.queryByText("Saved")).toBeNull();
  });

  it("links to the terms when they are not accepted", async () => {
    mocks.getSettings.mockRejectedValue(
      new ApiError("Accept the terms.", 403, "terms_acceptance_required"),
    );
    render(<SettingsPage />);

    const link = await screen.findByRole("link", { name: "current research terms" });
    expect(link.getAttribute("href")).toBe("/terms");
    expect(screen.queryByLabelText("Display name")).toBeNull();
  });

  it("sends the saved theme to the rest of the app", async () => {
    const changed = vi.fn();
    window.addEventListener(THEME_CHANGED, changed);
    mocks.updateSettings.mockResolvedValue({ ...STORED, theme: "dark" });
    render(<SettingsPage />);
    await screen.findByLabelText("Display name");

    change("Display theme", "dark");
    save();
    await screen.findByText("Saved");

    window.removeEventListener(THEME_CHANGED, changed);
    expect((changed.mock.calls[0][0] as CustomEvent).detail).toBe("dark");
  });
});
