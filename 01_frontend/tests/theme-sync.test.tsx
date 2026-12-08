import { act, cleanup, render, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { THEME_CHANGED, ThemeSync } from "../src/app/components/theme-sync";
import { applyTheme, THEME_STORAGE_KEY } from "../src/lib/theme";

// Tests for the display theme (US-04-A, T-77 and T-78): applyTheme and the ThemeSync component
// in the layout. Clerk, the settings request and the device's light/dark setting are mocked.

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  getSettings: vi.fn(),
  signedIn: true,
  deviceDark: false,
  listeners: [] as (() => void)[],
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: mocks.signedIn, getToken: mocks.getToken }),
}));
vi.mock("../src/lib/settings", () => ({ getSettings: mocks.getSettings }));

function shown() {
  return document.documentElement.dataset.theme;
}

function switchDevice(dark: boolean) {
  mocks.deviceDark = dark;
  act(() => mocks.listeners.forEach((listener) => listener()));
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
beforeEach(() => {
  vi.clearAllMocks();
  mocks.signedIn = true;
  mocks.deviceDark = false;
  mocks.listeners = [];
  localStorage.clear();
  delete document.documentElement.dataset.theme;
  vi.stubGlobal("matchMedia", (query: string) => ({
    get matches() {
      return mocks.deviceDark && query === "(prefers-color-scheme: dark)";
    },
    addEventListener: (_type: string, listener: () => void) => mocks.listeners.push(listener),
    removeEventListener: (_type: string, listener: () => void) => {
      mocks.listeners = mocks.listeners.filter((other) => other !== listener);
    },
  }));
});

describe("applyTheme", () => {
  it.each([
    ["light", false, "light"],
    ["light", true, "light"],
    ["dark", false, "dark"],
    ["dark", true, "dark"],
    ["system", false, "light"],
    ["system", true, "dark"],
  ] as const)("shows %s on a device where dark is %s as %s", (theme, deviceDark, expected) => {
    mocks.deviceDark = deviceDark;

    applyTheme(theme);

    expect(shown()).toBe(expected);
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe(theme);
  });

  it("still sets the theme when the browser blocks storage", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("storage blocked");
    });

    applyTheme("dark");

    expect(shown()).toBe("dark");
  });
});

describe("ThemeSync", () => {
  it("applies the signed-in user's saved theme on every page", async () => {
    mocks.getSettings.mockResolvedValue({ theme: "dark" });

    render(<ThemeSync />);

    await waitFor(() => expect(shown()).toBe("dark"));
  });

  it("starts from the theme saved in the browser before the settings arrive", () => {
    localStorage.setItem(THEME_STORAGE_KEY, "dark");
    mocks.getSettings.mockReturnValue(new Promise(() => {}));

    render(<ThemeSync />);

    expect(shown()).toBe("dark");
  });

  it("follows the device while System is chosen", async () => {
    mocks.getSettings.mockResolvedValue({ theme: "system" });
    render(<ThemeSync />);
    await waitFor(() => expect(mocks.getSettings).toHaveBeenCalled());
    expect(shown()).toBe("light");

    switchDevice(true);

    expect(shown()).toBe("dark");
  });

  it("stops following the device once a fixed theme is chosen", async () => {
    mocks.getSettings.mockResolvedValue({ theme: "dark" });

    render(<ThemeSync />);
    await waitFor(() => expect(shown()).toBe("dark"));

    expect(mocks.listeners).toHaveLength(0);
    switchDevice(false);
    expect(shown()).toBe("dark");
  });

  it("switches at once when the settings page saves a new theme", async () => {
    mocks.getSettings.mockResolvedValue({ theme: "dark" });
    render(<ThemeSync />);
    await waitFor(() => expect(shown()).toBe("dark"));

    act(() => {
      window.dispatchEvent(new CustomEvent(THEME_CHANGED, { detail: "light" }));
    });

    expect(shown()).toBe("light");
  });

  it("shows light to a signed-out visitor with nothing saved, even on a dark device, without asking for settings", () => {
    mocks.signedIn = false;
    mocks.deviceDark = true;

    render(<ThemeSync />);

    expect(shown()).toBe("light");
    expect(mocks.getSettings).not.toHaveBeenCalled();
  });

  it("keeps the theme this browser saved last for a signed-out visitor, without asking for settings", () => {
    mocks.signedIn = false;
    mocks.deviceDark = false;
    localStorage.setItem(THEME_STORAGE_KEY, "dark");

    render(<ThemeSync />);

    expect(shown()).toBe("dark");
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
    expect(mocks.getSettings).not.toHaveBeenCalled();
  });

  it("switches to light when the user signs out", async () => {
    mocks.getSettings.mockResolvedValue({ theme: "dark" });
    const { rerender } = render(<ThemeSync />);
    await waitFor(() => expect(shown()).toBe("dark"));

    mocks.signedIn = false;
    rerender(<ThemeSync />);

    expect(shown()).toBe("light");
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("light");
  });

  it("keeps the current theme when the settings can't be loaded", async () => {
    localStorage.setItem(THEME_STORAGE_KEY, "dark");
    mocks.getSettings.mockRejectedValue(new Error("Something went wrong on our side."));

    render(<ThemeSync />);
    await waitFor(() => expect(mocks.getSettings).toHaveBeenCalled());

    expect(shown()).toBe("dark");
  });
});
