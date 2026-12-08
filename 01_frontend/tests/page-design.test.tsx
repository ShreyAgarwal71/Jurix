import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../src/lib/api";
import { SiteShell } from "../src/app/components/site-shell";
import Home from "../src/app/page";
import ResearchPage from "../src/app/research/page";
import ResultsPage from "../src/app/research/results/page";
import AnswerPage from "../src/app/research/answer/page";
import HistoryPage from "../src/app/research/history/page";
import MattersPage from "../src/app/matters/page";
import DocumentsPage from "../src/app/documents/page";
import SettingsPage from "../src/app/settings/page";
import TermsPage from "../src/app/terms/page";
import StatuteStatusPage from "../src/app/admin/statute-status/page";

// Tests that every page is in the shared design (US-03-B-02, T-108): each page renders inside
// the shell with one h1, its controls come from the shared component set, no page source keeps
// the Sprint 2 button and input styles, and each empty, loading and error state renders with
// the shared states. The research flow shares one layout, and a search, an upload and the matter
// board each start from one link on the home page or the header (NFR-09).

const mocks = vi.hoisted(() => ({
  pathname: "/",
  apiRequest: vi.fn(),
  routes: {} as Record<string, unknown>,
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: true, userId: "user-1", getToken: async () => "token" }),
  useClerk: () => ({ signOut: vi.fn() }),
}));
vi.mock("next/navigation", () => ({
  usePathname: () => mocks.pathname,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  useParams: () => ({}),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));
vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
}));

const ROUTES = {
  "/terms/status": { accepted: true, version: "1" },
  "/terms/current": { version: "1", content: "These are the research terms." },
  "/users/me": {
    email: "user@example.test",
    display_name: "Rachel",
    default_jurisdiction: null,
    theme: "system",
    walkthrough_seen: true,
  },
  "/auth/me": { role: "user" },
  "/research/queries": { queries: [], next_cursor: null },
  "/matters": [],
  "/documents?limit=20": { documents: [], next_cursor: null, disclaimer: "Research, not legal advice." },
};

const PAGES: [string, string, () => React.ReactElement][] = [
  ["/", "Welcome back, Rachel.", () => <Home />],
  ["/research", "Start your research", () => <ResearchPage />],
  ["/research/results", "Research results", () => <ResultsPage />],
  ["/research/answer", "What the law says", () => <AnswerPage />],
  ["/research/history", "Past searches", () => <HistoryPage />],
  ["/matters", "Matters", () => <MattersPage />],
  ["/documents", "Documents", () => <DocumentsPage />],
  ["/settings", "Settings", () => <SettingsPage />],
  ["/terms", "Research terms", () => <TermsPage />],
];

function renderPage(pathname: string, page: () => React.ReactElement) {
  mocks.pathname = pathname;
  return render(<SiteShell>{page()}</SiteShell>);
}

const content = () => document.getElementById("content")!;

afterEach(cleanup);
beforeEach(() => {
  mocks.routes = { ...ROUTES };
  mocks.apiRequest.mockReset();
  mocks.apiRequest.mockImplementation(async (path: string) => {
    const value = mocks.routes[path];
    if (value === undefined) throw new ApiError("Not found", 404);
    return value;
  });
});

describe("every page in the shared design", () => {
  it.each(PAGES)("%s renders inside the shell with one h1", async (pathname, title, page) => {
    renderPage(pathname, page);
    const heading = await screen.findByRole("heading", { level: 1, name: title });
    expect(heading.closest("#content .jx-container")).toBeTruthy();
    expect(content().querySelectorAll("h1")).toHaveLength(1);
  });

  it.each(PAGES)("%s uses only the shared controls", async (pathname, title, page) => {
    renderPage(pathname, page);
    await screen.findByRole("heading", { level: 1, name: title });
    await waitFor(() => expect(content().querySelector(".jx-loading")).toBeNull());
    const controls = content().querySelectorAll("button, input, select, textarea");
    for (const control of controls) {
      const shared =
        [...control.classList].some((name) => name.startsWith("jx-")) ||
        control.closest(".jx-check, .jx-radio-card") !== null;
      expect(shared, control.outerHTML).toBe(true);
    }
  });
});

describe("no page keeps its own control styles", () => {
  const SPRINT_2_STYLES = [
    "bg-blue-700",
    "rounded-lg border px-",
    "rounded border px-",
    "rounded-lg border p-3",
    "text-red-700",
    "bg-amber-50",
  ];

  function files(dir: string): string[] {
    return readdirSync(dir).flatMap((name) => {
      const path = join(dir, name);
      if (statSync(path).isDirectory()) {
        return ["drafts", "landing", "ui"].includes(name) ? [] : files(path);
      }
      return path.endsWith(".tsx") ? [path] : [];
    });
  }

  it.each(SPRINT_2_STYLES)("no page or component uses %s", (style) => {
    const using = files("src/app").filter((path) => readFileSync(path, "utf8").includes(style));
    expect(using).toEqual([]);
  });
});

describe("each state in the shared design", () => {
  it.each([
    ["/matters", () => <MattersPage />],
    ["/documents", () => <DocumentsPage />],
    ["/settings", () => <SettingsPage />],
    ["/research", () => <ResearchPage />],
    ["/research/results", () => <ResultsPage />],
    ["/research/history", () => <HistoryPage />],
    ["/admin/statute-status", () => <StatuteStatusPage />],
  ] as const)("%s shows the shared loading state", async (pathname, page) => {
    mocks.apiRequest.mockImplementation(() => new Promise(() => {}));
    renderPage(pathname, page);
    const status = await waitFor(() => {
      const loading = content().querySelector(".jx-loading");
      expect(loading).toBeTruthy();
      return loading!;
    });
    expect(status.getAttribute("role")).toBe("status");
    expect(status.querySelector(".jx-spinner")).toBeTruthy();
  });

  it.each([
    ["/matters", () => <MattersPage />],
    ["/documents", () => <DocumentsPage />],
    ["/research/results", () => <ResultsPage />],
    ["/research/history", () => <HistoryPage />],
  ] as const)("%s shows the shared error state with Try again", async (pathname, page) => {
    const unavailable = new ApiError("Jurix could not reach its database.", 503, "database_unavailable", [], {
      retryable: true,
      requestId: "req-1",
    });
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === "/terms/status" || path === "/users/me" || path === "/auth/me") return ROUTES[path];
      throw unavailable;
    });
    renderPage(pathname, page);
    const alert = await screen.findByText("Jurix could not reach its database.");
    expect(alert.getAttribute("role")).toBe("alert");
    expect(alert.closest(".jx-callout-danger")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Try again" }).classList.contains("jx-btn")).toBe(true);
  });

  it.each([
    ["/matters", () => <MattersPage />, "Start a new matter"],
    ["/documents", () => <DocumentsPage />, "Upload a document"],
    ["/research/results", () => <ResultsPage />, "Start your research"],
    ["/research/history", () => <HistoryPage />, "Start a new research request"],
  ] as const)("%s shows the shared empty state with its next step", async (pathname, page, next) => {
    renderPage(pathname, page);
    const action = await waitFor(() => {
      const found = [...content().querySelectorAll(".jx-empty a, .jx-empty button")].find(
        (element) => element.textContent === next,
      );
      expect(found).toBeTruthy();
      return found!;
    });
    expect(action.classList.contains("jx-btn-primary")).toBe(true);
  });
});

describe("the research flow in one layout", () => {
  it.each([
    ["/research", "Start your research", () => <ResearchPage />, "src/app/research/page.tsx", true, '<div className="jx-intake-tools">'],
    ["/research/results", "Research results", () => <ResultsPage />, "src/app/research/results/page.tsx", false, '<div className="jx-form-actions">'],
    ["/research/answer", "What the law says", () => <AnswerPage />, "src/app/research/answer/page.tsx", true, '<div className="jx-form-actions">'],
  ] as const)("%s has its width, the shared heading and the steps", async (pathname, title, page, file, reading, actions) => {
    renderPage(pathname, page);
    const heading = await screen.findByRole("heading", { level: 1, name: title });

    const column = heading.closest(".jx-page-head")!.parentElement!;
    expect(column.parentElement!.classList.contains("jx-container")).toBe(true);
    expect(column.classList.contains("jx-read")).toBe(reading);
    expect(column.classList.contains("mx-auto")).toBe(reading);
    const source = readFileSync(file, "utf8");
    expect(source).toContain("<ResearchSteps current=");
    expect(source).toContain(actions);
  });
});

describe("main tasks in at most three clicks (NFR-09)", () => {
  it("reaches research, upload and the matter board in one click from home", async () => {
    renderPage("/", () => <Home />);
    await screen.findByRole("heading", { level: 1, name: "Welcome back, Rachel." });
    const tiles = within(screen.getByRole("navigation", { name: "Get started" }));
    expect(tiles.getByRole("link", { name: "Start research" }).getAttribute("href")).toBe("/research");
    expect(tiles.getByRole("link", { name: "Upload a document" }).getAttribute("href")).toBe("/documents");
    const header = within(screen.getByRole("navigation", { name: "Primary" }));
    expect(header.getByRole("link", { name: "Matters" }).getAttribute("href")).toBe("/matters");
  });

  it("saves a search with the form's own button, the second click", async () => {
    renderPage("/research", () => <ResearchPage />);
    const form = (await screen.findByLabelText("Jurisdiction")).closest("form")!;
    expect(within(form).getByRole("button", { name: "Save research request" }).getAttribute("type")).toBe("submit");
  });

  it("uploads with the file field and Upload document on the page, the second and third clicks", async () => {
    renderPage("/documents", () => <DocumentsPage />);
    const file = await screen.findByLabelText("Contract file");
    expect(file.getAttribute("type")).toBe("file");
    const form = file.closest("form")!;
    expect(within(form).getByRole("button", { name: "Upload document" }).getAttribute("type")).toBe("submit");
  });

  it("shows the matter board on the Matters page itself", async () => {
    mocks.routes["/matters"] = [
      {
        id: "matter-1",
        name: "Deposit dispute",
        description: null,
        jurisdiction: null,
        status: "open",
        tags: [],
        research_query_id: null,
        created_at: "2026-10-24T14:00:00Z",
        updated_at: "2026-10-25T14:00:00Z",
      },
    ];
    renderPage("/matters", () => <MattersPage />);
    expect((await screen.findByRole("link", { name: /Deposit dispute/ })).getAttribute("href")).toBe("/matters/matter-1");
  });
});
