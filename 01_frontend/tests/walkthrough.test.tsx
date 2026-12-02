import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Home from "../src/app/page";
import SettingsPage from "../src/app/settings/page";
import { SiteHeader } from "../src/app/components/site-header";
import { placement } from "../src/app/components/walkthrough";

// Tests for the first-login walkthrough (US-02-B, T-79 and T-81). Clerk, next/link,
// next/navigation and the API are mocked, and each highlighted button is given a position on the
// screen, so no server, account or browser is needed.

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  apiRequest: vi.fn(),
  push: vi.fn(),
  seen: false,
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    isLoaded: true,
    isSignedIn: true,
    getToken: mocks.getToken,
  }),
  useClerk: () => ({ signOut: vi.fn() }),
}));
vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ push: mocks.push }),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));
vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
}));
vi.mock("../src/app/settings/my-reports", () => ({
  MyProblemReports: () => null,
}));

const RECTS: Record<
  string,
  { top: number; left: number; width: number; height: number }
> = {
  "start-research": { top: 300, left: 24, width: 140, height: 48 },
  "research-results": { top: 300, left: 180, width: 200, height: 48 },
  "nav-matters": { top: 16, left: 200, width: 70, height: 32 },
  "nav-documents": { top: 16, left: 290, width: 90, height: 32 },
  "nav-settings": { top: 16, left: 400, width: 80, height: 32 },
};

function settings() {
  return {
    email: "rachel@example.com",
    display_name: "Rachel",
    default_jurisdiction: null,
    theme: "system",
    walkthrough_seen: mocks.seen,
  };
}

function saves() {
  return mocks.apiRequest.mock.calls
    .filter(
      ([path, , options]) =>
        path === "/users/me" && options?.method === "PATCH",
    )
    .map(([, , options]) => JSON.parse(String(options.body)));
}

function click(name: string) {
  fireEvent.click(screen.getByRole("button", { name }));
}

function spotlight() {
  return document.querySelector("[data-spotlight]") as HTMLElement | null;
}

function renderHome() {
  return render(
    <>
      <SiteHeader />
      <Home />
    </>,
  );
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
beforeEach(() => {
  vi.clearAllMocks();
  mocks.seen = false;
  Object.assign(window, { innerWidth: 1024, innerHeight: 768 });
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(
    function (this: HTMLElement) {
      const rect = RECTS[this.dataset.tour ?? ""] ?? {
        top: 0,
        left: 0,
        width: 0,
        height: 0,
      };
      return {
        ...rect,
        right: rect.left + rect.width,
        bottom: rect.top + rect.height,
      } as DOMRect;
    },
  );
  mocks.apiRequest.mockImplementation(
    async (path: string, _token: string, options?: RequestInit) => {
      if (path !== "/users/me") return { role: "user" };
      if (options?.method === "PATCH") {
        mocks.seen =
          JSON.parse(String(options.body)).walkthrough_seen ?? mocks.seen;
      }
      return settings();
    },
  );
});

describe("first-login walkthrough", () => {
  it("dims the page and highlights Start research first, for an account that hasn't seen it", async () => {
    renderHome();

    const dialog = await screen.findByRole("dialog", {
      name: "Describe your situation",
    });
    expect(dialog.getAttribute("aria-modal")).toBe("true");
    expect(dialog.textContent).toMatch(/Start research opens the form/);
    expect(screen.getByText("Step 1 of 5")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Next" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Skip" })).toBeTruthy();

    expect(spotlight()!.dataset.spotlight).toBe("start-research");
    const hole = document.querySelector("mask rect[fill='black']")!;
    expect(hole.getAttribute("x")).toBe("18");
    expect(hole.getAttribute("y")).toBe("294");
    expect(hole.getAttribute("width")).toBe("152");
    expect(hole.getAttribute("height")).toBe("60");
    expect(spotlight()!.style.top).toBe("294px");
    expect(spotlight()!.style.left).toBe("18px");
    expect(spotlight()!.style.width).toBe("152px");
    expect(spotlight()!.style.height).toBe("60px");
  });

  it("puts the explanation just below the highlighted button", async () => {
    renderHome();
    const dialog = await screen.findByRole("dialog");

    expect(dialog.dataset.side).toBe("below");
    expect(dialog.style.top).toBe("366px");
  });

  it("stays closed for an account that has seen it", async () => {
    mocks.seen = true;
    renderHome();

    await screen.findByText("Welcome back, Rachel.");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(spotlight()).toBeNull();
  });

  it("moves the highlight to each button in turn, and Try it closes it, saves that it was seen and opens the research form", async () => {
    renderHome();
    await screen.findByRole("dialog", { name: "Describe your situation" });

    click("Next");
    expect(
      await screen.findByRole("dialog", { name: "Review the law" }),
    ).toBeTruthy();
    await vi.waitFor(() =>
      expect(spotlight()!.dataset.spotlight).toBe("research-results"),
    );
    expect(spotlight()!.style.left).toBe("174px");
    expect(screen.getByText("Step 2 of 5")).toBeTruthy();

    click("Next");
    expect(
      await screen.findByRole("dialog", { name: "Save it in a matter" }),
    ).toBeTruthy();
    await vi.waitFor(() =>
      expect(spotlight()!.dataset.spotlight).toBe("nav-matters"),
    );
    expect(spotlight()!.style.top).toBe("10px");

    click("Next");
    expect(
      await screen.findByRole("dialog", { name: "Upload a document" }),
    ).toBeTruthy();
    await vi.waitFor(() =>
      expect(spotlight()!.dataset.spotlight).toBe("nav-documents"),
    );
    expect(spotlight()!.style.left).toBe("284px");
    expect(screen.getByRole("dialog").textContent).toMatch(
      /Documents is where you upload/,
    );

    click("Next");
    expect(
      await screen.findByRole("dialog", { name: "Make Jurix yours" }),
    ).toBeTruthy();
    await vi.waitFor(() =>
      expect(spotlight()!.dataset.spotlight).toBe("nav-settings"),
    );
    expect(spotlight()!.style.left).toBe("394px");
    expect(screen.getByRole("dialog").textContent).toMatch(
      /Settings holds your display name/,
    );
    expect(screen.getByText("Step 5 of 5")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Next" })).toBeNull();
    const tryIt = screen.getByRole("link", { name: "Try it" });
    expect(tryIt.getAttribute("href")).toBe("/research");
    fireEvent.click(tryIt);

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(spotlight()).toBeNull();
    await vi.waitFor(() =>
      expect(saves()).toEqual([{ walkthrough_seen: true }]),
    );
  });

  it("Skip closes it and saves that it was seen", async () => {
    renderHome();
    await screen.findByRole("dialog");

    click("Skip");

    expect(screen.queryByRole("dialog")).toBeNull();
    await vi.waitFor(() =>
      expect(saves()).toEqual([{ walkthrough_seen: true }]),
    );
  });

  it("does not open again after it was skipped", async () => {
    const first = renderHome();
    await screen.findByRole("dialog");
    click("Skip");
    await vi.waitFor(() => expect(saves()).toHaveLength(1));
    first.unmount();

    renderHome();

    await screen.findByText("Welcome back, Rachel.");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("Escape counts as Skip", async () => {
    renderHome();
    await screen.findByRole("dialog");

    fireEvent.keyDown(window, { key: "Escape" });

    expect(screen.queryByRole("dialog")).toBeNull();
    await vi.waitFor(() =>
      expect(saves()).toEqual([{ walkthrough_seen: true }]),
    );
  });

  it("stays closed for this visit when saving the flag fails", async () => {
    const usual = mocks.apiRequest.getMockImplementation()!;
    mocks.apiRequest.mockImplementation(
      async (path: string, token: string, options?: RequestInit) => {
        if (options?.method === "PATCH")
          throw new Error("Something went wrong on our side.");
        return usual(path, token, options);
      },
    );
    renderHome();
    await screen.findByRole("dialog");

    click("Skip");

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("dims the whole page and centres the explanation when a button is not on the page", async () => {
    render(<Home />);
    await screen.findByRole("dialog", { name: "Describe your situation" });
    click("Next");
    await screen.findByRole("dialog", { name: "Review the law" });
    click("Next");

    const dialog = await screen.findByRole("dialog", {
      name: "Save it in a matter",
    });
    await vi.waitFor(() => expect(dialog.dataset.side).toBe("center"));
    expect(spotlight()).toBeNull();
  });
});

describe("Show the tour again", () => {
  it("marks the tour as not seen and opens the home page, where it runs again", async () => {
    mocks.seen = true;
    render(<SettingsPage />);

    fireEvent.click(
      await screen.findByRole("button", { name: "Show the tour again" }),
    );

    await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledWith("/"));
    expect(saves()).toEqual([{ walkthrough_seen: false }]);
    cleanup();

    renderHome();
    expect(
      await screen.findByRole("dialog", { name: "Describe your situation" }),
    ).toBeTruthy();
  });

  it("stays on Settings and says why when the tour can't be restarted", async () => {
    const usual = mocks.apiRequest.getMockImplementation()!;
    mocks.apiRequest.mockImplementation(
      async (path: string, token: string, options?: RequestInit) => {
        if (options?.method === "PATCH")
          throw new Error("Something went wrong on our side.");
        return usual(path, token, options);
      },
    );
    render(<SettingsPage />);

    fireEvent.click(
      await screen.findByRole("button", { name: "Show the tour again" }),
    );

    expect((await screen.findByRole("alert")).textContent).toBe(
      "Something went wrong on our side.",
    );
    expect(mocks.push).not.toHaveBeenCalled();
  });
});

describe("walkthrough placement", () => {
  it("fits a phone-width screen without going past either edge", async () => {
    Object.assign(window, { innerWidth: 375, innerHeight: 812 });
    renderHome();
    const dialog = await screen.findByRole("dialog");

    const left = parseFloat(dialog.style.left);
    const width = parseFloat(dialog.style.width);
    expect(left).toBeGreaterThanOrEqual(16);
    expect(left + width).toBeLessThanOrEqual(375 - 16);
    expect(dialog.className).toContain("wrap-break-word");
    expect(
      screen.getByRole("button", { name: "Skip" }).parentElement!.className,
    ).toContain("flex-wrap");
  });

  it("narrows the explanation on a very small screen", () => {
    const spot = placement(
      { top: 100, left: 10, width: 100, height: 40 },
      { width: 300, height: 600 },
    );

    expect(spot.width).toBe(268);
    expect(spot.left).toBe(16);
  });

  it("goes above a button near the bottom of the screen", () => {
    const spot = placement(
      { top: 700, left: 100, width: 140, height: 50 },
      { width: 1024, height: 768 },
    );

    expect(spot.side).toBe("above");
    expect(spot.bottom).toBe(768 - 700 + 12);
    expect(spot.top).toBeUndefined();
  });
});
