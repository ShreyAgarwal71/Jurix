import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ResearchPage from "../src/app/research/page";

// Tests for the default jurisdiction and the example situations on the research form (US-04-A,
// T-76 and T-78; US-02-B, T-80 and T-81). Clerk, next/navigation, next/link and the API are
// mocked, so no server or account is needed.

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  apiRequest: vi.fn(),
  router: { push: vi.fn(), replace: vi.fn() },
  accepted: true,
  defaultJurisdiction: null as string | null,
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: true, getToken: mocks.getToken }),
}));
vi.mock("next/navigation", () => ({
  useRouter: () => mocks.router,
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));
vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
}));

const DESCRIPTION = "My landlord kept my deposit after I moved out.";

function jurisdiction() {
  return screen.getByLabelText("Jurisdiction") as HTMLSelectElement;
}

function requested(path: string) {
  return mocks.apiRequest.mock.calls.filter(([called]) => called === path);
}

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mocks.accepted = true;
  mocks.defaultJurisdiction = null;
  mocks.apiRequest.mockImplementation(async (path: string, _token: string, options?: RequestInit) => {
    if (path === "/terms/status") return { accepted: mocks.accepted, version: "2026-10-04" };
    if (path === "/users/me") return { default_jurisdiction: mocks.defaultJurisdiction };
    if (path === "/intake")
      return {
        query_id: "query-test",
        ...JSON.parse(String(options?.body)),
      };
    if (path === "/intake/query-test/extract")
      return {
        query_id: "query-test",
        status: "ready_for_review",
        clarifying_questions: [],
        facts: [{ fact_id: "deposit", text: "The landlord kept a $900 deposit." }],
        disclaimer: "Research, not legal advice.",
      };
    return {};
  });
});

describe("research form default jurisdiction", () => {
  it("pre-selects the saved default jurisdiction", async () => {
    mocks.defaultJurisdiction = "US-FED";
    render(<ResearchPage />);

    await screen.findByLabelText("Jurisdiction");

    expect(jurisdiction().value).toBe("US-FED");
  });

  it("lets the pre-selected jurisdiction be changed for this request", async () => {
    mocks.defaultJurisdiction = "US-FED";
    render(<ResearchPage />);
    await screen.findByLabelText("Jurisdiction");

    fireEvent.change(jurisdiction(), { target: { value: "US-IN" } });
    fireEvent.change(screen.getByLabelText("Issue category"), { target: { value: "housing" } });
    fireEvent.change(screen.getByLabelText("Describe your situation"), {
      target: { value: DESCRIPTION },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save research request" }));

    await screen.findByText("Research request saved");
    const body = JSON.parse(String(requested("/intake")[0][2].body));
    expect(body.jurisdiction).toBe("US-IN");
  });

  it("pre-selects nothing when no default is set", async () => {
    render(<ResearchPage />);

    await screen.findByLabelText("Jurisdiction");

    expect(jurisdiction().value).toBe("");
  });

  it("still opens the form when the settings can't be loaded", async () => {
    const usual = mocks.apiRequest.getMockImplementation()!;
    mocks.apiRequest.mockImplementation(async (path: string, ...rest: unknown[]) => {
      if (path === "/users/me") throw new Error("Something went wrong on our side.");
      return usual(path, ...rest);
    });
    render(<ResearchPage />);

    await screen.findByLabelText("Jurisdiction");

    expect(jurisdiction().value).toBe("");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("asks for the settings only after the terms are accepted", async () => {
    mocks.accepted = false;
    render(<ResearchPage />);

    await vi.waitFor(() => expect(mocks.router.replace).toHaveBeenCalledWith("/terms"));

    expect(requested("/users/me")).toHaveLength(0);
  });

  it("an example situation fills the jurisdiction, category and description, all editable", async () => {
    mocks.defaultJurisdiction = "US-FED";
    render(<ResearchPage />);
    await screen.findByLabelText("Jurisdiction");

    expect(screen.getAllByRole("button", { name: /landlord|employer|gym/ })).toHaveLength(3);
    fireEvent.click(screen.getByRole("button", { name: "My landlord kept my security deposit" }));

    const description = screen.getByLabelText("Describe your situation") as HTMLTextAreaElement;
    expect(jurisdiction().value).toBe("US-IN");
    expect((screen.getByLabelText("Issue category") as HTMLSelectElement).value).toBe("housing");
    expect(description.value).toMatch(/security deposit/);
    expect(screen.queryByRole("heading", { name: /Try an example/ })).toBeNull();

    fireEvent.change(description, { target: { value: DESCRIPTION } });
    fireEvent.change(jurisdiction(), { target: { value: "US-FED" } });
    fireEvent.click(screen.getByRole("button", { name: "Save research request" }));

    await screen.findByText("Research request saved");
    const body = JSON.parse(String(requested("/intake")[0][2].body));
    expect(body).toMatchObject({
      jurisdiction: "US-FED",
      issue_category: "housing",
      description: DESCRIPTION,
    });
  });

  it("hides the examples once the form has a description", async () => {
    render(<ResearchPage />);
    await screen.findByLabelText("Jurisdiction");
    expect(screen.getByRole("heading", { name: /Try an example/ })).toBeTruthy();

    fireEvent.change(screen.getByLabelText("Describe your situation"), {
      target: { value: DESCRIPTION },
    });

    expect(screen.queryByRole("heading", { name: /Try an example/ })).toBeNull();
  });

  it("Restart goes back to the default", async () => {
    mocks.defaultJurisdiction = "US-FED";
    render(<ResearchPage />);
    await screen.findByLabelText("Jurisdiction");
    fireEvent.change(jurisdiction(), { target: { value: "US-IN" } });
    fireEvent.change(screen.getByLabelText("Issue category"), { target: { value: "housing" } });
    fireEvent.change(screen.getByLabelText("Describe your situation"), {
      target: { value: DESCRIPTION },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save research request" }));
    await screen.findByDisplayValue("The landlord kept a $900 deposit.");

    fireEvent.click(screen.getByRole("button", { name: "Restart" }));

    await screen.findByLabelText("Jurisdiction");
    expect(jurisdiction().value).toBe("US-FED");
    expect((screen.getByLabelText("Issue category") as HTMLSelectElement).value).toBe("");
    expect(
      (screen.getByLabelText("Describe your situation") as HTMLTextAreaElement).value,
    ).toBe("");
  });
});
