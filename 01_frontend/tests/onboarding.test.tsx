import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ResearchPage from "../src/app/research/page";
import TermsPage from "../src/app/terms/page";
import SignUpPage from "../src/app/authentication/sign-up/page";
import { DisclaimerBanner } from "../src/app/components/disclaimer-banner";
import { ApiError } from "../src/lib/api";

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  apiRequest: vi.fn(),
  push: vi.fn(),
  replace: vi.fn(),
  password: vi.fn(async () => ({ error: null })),
  sendEmailCode: vi.fn(async () => ({ error: null })),
  signedIn: true,
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    isLoaded: true,
    isSignedIn: mocks.signedIn,
    getToken: mocks.getToken,
  }),
  useSignUp: () => ({
    signUp: {
      status: null,
      password: mocks.password,
      verifications: { sendEmailCode: mocks.sendEmailCode },
    },
    errors: { fields: {} },
    fetchStatus: "idle",
  }),
}));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mocks.push, replace: mocks.replace }),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));
// Only the network call is faked; ApiError stays the real class, so the page's instanceof holds
vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
}));

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mocks.signedIn = true;
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path === "/terms/current")
      return { version: "2026-10-04", content: "Research terms example." };
    if (path === "/terms/status")
      return { accepted: true, version: "2026-10-04" };
    if (path === "/intake")
      return {
        query_id: "query-test",
        jurisdiction: "US-IN",
        issue_category: "housing",
        description: "My landlord kept my deposit after I moved out.",
      };
    if (path === "/intake/query-test/extract")
      return { query_id: "query-test", status: "ready_for_review", clarifying_questions: [], facts: [
        { fact_id: "deposit", text: "The landlord kept a $900 deposit." },
        { fact_id: "move-out", text: "The user moved out on September 30." },
      ], disclaimer: "Research, not legal advice." };
    if (path === "/intake/query-test/facts")
      return { query_id: "query-test", facts_status: "confirmed", facts_revision: 1, facts: [{ fact_id: "move-out", text: "Moved out on October 1." }], disclaimer: "Research, not legal advice." };
    return { accepted: true };
  });
});

async function openResearch() {
  render(<ResearchPage />);
  await screen.findByLabelText("Jurisdiction");
  return screen.getByRole("button", {
    name: "Save research request",
  }) as HTMLButtonElement;
}
function fillScope() {
  fireEvent.change(screen.getByLabelText("Jurisdiction"), {
    target: { value: "US-IN" },
  });
  fireEvent.change(screen.getByLabelText("Issue category"), {
    target: { value: "housing" },
  });
}
// Makes the extract call fail with this error; every other path answers as beforeEach set up.
function failExtraction(error: Error) {
  const usual = mocks.apiRequest.getMockImplementation()!;
  mocks.apiRequest.mockImplementation(async (path: string) => {
    if (path === "/intake/query-test/extract") throw error;
    return usual(path);
  });
}

describe("intake form", () => {
  it("recovers from an extraction timeout without creating another intake", async () => {
    const usual = mocks.apiRequest.getMockImplementation()!;
    let attempts = 0;
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === "/intake/query-test/extract" && attempts++ === 0)
        throw new ApiError("Fact extraction timed out. Try again.", 504);
      return usual(path);
    });
    const button = await openResearch();
    fillScope();
    const description = "My landlord kept my deposit after I moved out.";
    fireEvent.change(screen.getByLabelText("Describe your situation"), { target: { value: description } });
    fireEvent.click(button);
    expect((await screen.findByRole("alert")).textContent).toContain("timed out");
    expect(screen.getByText(description)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Retry extraction" }));
    await screen.findByLabelText("Fact 1");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(attempts).toBe(2);
    expect(mocks.apiRequest.mock.calls.filter(([path]) => path === "/intake")).toHaveLength(1);
  });

  it("preserves edits and deletions when confirmation fails and retries the same facts", async () => {
    const usual = mocks.apiRequest.getMockImplementation()!;
    let attempts = 0;
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === "/intake/query-test/facts" && attempts++ === 0)
        throw new ApiError("Unable to save reviewed facts. Try again.", 503);
      return usual(path);
    });
    const button = await openResearch();
    fillScope();
    fireEvent.change(screen.getByLabelText("Describe your situation"), { target: { value: "My landlord kept my deposit after I moved out." } });
    fireEvent.click(button);
    await screen.findByLabelText("Fact 1");
    fireEvent.click(screen.getByRole("button", { name: "Delete fact 1" }));
    fireEvent.change(screen.getByLabelText("Fact 1"), { target: { value: "Moved out on October 1." } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm reviewed facts" }));
    await screen.findByRole("alert");
    const edited = screen.getByLabelText("Fact 1") as HTMLTextAreaElement;
    expect(edited.value).toBe("Moved out on October 1.");
    expect(edited.disabled).toBe(false);
    expect(screen.queryByLabelText("Fact 2")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Confirm reviewed facts" }));
    await screen.findByText("Reviewed facts saved.");
    expect(screen.queryByRole("alert")).toBeNull();
    const confirmations = mocks.apiRequest.mock.calls.filter(([path]) => path === "/intake/query-test/facts");
    expect(confirmations).toHaveLength(2);
    for (const call of confirmations) expect(call[2]).toEqual({
      method: "PUT", body: JSON.stringify({ facts: [{ fact_id: "move-out", text: "Moved out on October 1." }] }),
    });
    expect(mocks.apiRequest.mock.calls.filter(([path]) => path === "/intake")).toHaveLength(1);
  });
  it("shows clarification questions and preserves the description for a new request", async () => {
    const usual = mocks.apiRequest.getMockImplementation()!;
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === "/intake/query-test/extract") return {
        query_id: "query-test", status: "needs_detail", facts: [],
        clarifying_questions: ["What happened with your landlord?"],
      };
      return usual(path);
    });
    const button = await openResearch();
    fillScope();
    const description = "Please help with my landlord situation.";
    fireEvent.change(screen.getByLabelText("Describe your situation"), { target: { value: description } });
    fireEvent.click(button);
    await screen.findByText("What happened with your landlord?");
    expect(screen.queryByRole("button", { name: "Confirm reviewed facts" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Retry extraction" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Start another request" }));
    expect((screen.getByLabelText("Describe your situation") as HTMLTextAreaElement).value).toBe(description);
  });
  it("loads mock facts from the saved intake and allows edits and deletion", async () => {
    const button = await openResearch();
    // The layout's site header has the Jurix link, so the page must not add its own.
    expect(screen.queryByRole("link", { name: "Jurix" })).toBeNull();
    fillScope();
    fireEvent.change(screen.getByLabelText("Describe your situation"), {
      target: { value: "My landlord kept my deposit after I moved out." },
    });
    fireEvent.click(button);
    const first = await screen.findByLabelText("Fact 1") as HTMLTextAreaElement;
    expect(mocks.apiRequest).toHaveBeenCalledWith("/intake/query-test/extract", "test-token", { method: "POST" });
    fireEvent.change(first, { target: { value: "The landlord kept $800." } });
    expect(first.value).toBe("The landlord kept $800.");
    fireEvent.click(screen.getByRole("button", { name: "Delete fact 1" }));
    expect((screen.getByLabelText("Fact 1") as HTMLTextAreaElement).value).toBe("The user moved out on September 30.");
    expect(screen.queryByLabelText("Fact 2")).toBeNull();
    fireEvent.change(screen.getByLabelText("Fact 1"), { target: { value: "Moved out on October 1." } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm reviewed facts" }));
    await screen.findByText("Reviewed facts saved.");
    expect(screen.getByRole("button", { name: "Get cited answer" }).hasAttribute("disabled")).toBe(true);
    screen.getByText("Cited answers come once search is connected.");
    expect(mocks.apiRequest).toHaveBeenCalledWith("/intake/query-test/facts", "test-token", {
      method: "PUT", body: JSON.stringify({ facts: [{ fact_id: "move-out", text: "Moved out on October 1." }] }),
    });
  });
  it("requires both scope fields even with a valid description", async () => {
    const button = await openResearch();
    fireEvent.change(screen.getByLabelText("Describe your situation"), {
      target: { value: "My landlord kept my deposit after I moved out." },
    });
    expect(button.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Jurisdiction"), {
      target: { value: "US-IN" },
    });
    expect(button.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Issue category"), {
      target: { value: "housing" },
    });
    expect(button.disabled).toBe(false);
  });

  it("enforces trimmed description boundaries", async () => {
    const button = await openResearch();
    fillScope();
    const input = screen.getByLabelText("Describe your situation");
    for (const [value, disabled] of [
      ["a".repeat(19), true],
      ["  " + "a".repeat(20) + "  ", false],
      ["a".repeat(2000), false],
      ["a".repeat(2001), true],
      [" ".repeat(20), true],
    ] as const) {
      fireEvent.change(input, { target: { value } });
      expect(button.disabled).toBe(disabled);
    }
  });

  it("counts Unicode characters consistently with the backend", async () => {
    const button = await openResearch();
    fillScope();
    fireEvent.change(screen.getByLabelText("Describe your situation"), {
      target: { value: "🙂".repeat(19) },
    });
    expect(button.disabled).toBe(true);
  });

  it("submits selected scope with the authenticated token", async () => {
    const button = await openResearch();
    fillScope();
    const description = "My landlord kept my deposit after I moved out.";
    fireEvent.change(screen.getByLabelText("Describe your situation"), {
      target: { value: description },
    });
    fireEvent.click(button);
    await screen.findByText("Research request saved");
    expect(mocks.apiRequest).toHaveBeenCalledWith("/intake", "test-token", {
      method: "POST",
      body: JSON.stringify({
        jurisdiction: "US-IN",
        issue_category: "housing",
        description,
      }),
    });
  });

  it("redirects users who need current terms", async () => {
    mocks.apiRequest.mockResolvedValue({ accepted: false });
    render(<ResearchPage />);
    await waitFor(() => expect(mocks.replace).toHaveBeenCalledWith("/terms"));
    expect(screen.queryByLabelText("Jurisdiction")).toBeNull();
  });

  it("asks for more detail instead of a retry when extraction answers 422", async () => {
    // The backend's description_needs_detail message: only a new request can fix it.
    const message = "Add concrete details about what happened, then submit a new request.";
    failExtraction(new ApiError(message, 422));
    const button = await openResearch();
    fillScope();
    fireEvent.change(screen.getByLabelText("Describe your situation"), {
      target: { value: "My landlord kept my deposit after I moved out." },
    });
    fireEvent.click(button);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(message);
    expect(screen.queryByRole("button", { name: "Retry extraction" })).toBeNull();
    expect(screen.queryByText(/These statements were extracted/)).toBeNull();
    screen.getByRole("button", { name: "Start another request" });
  });

  it("offers Retry extraction when extraction fails for another reason", async () => {
    // The backend's model_unavailable message: the same request can succeed on a retry.
    const message = "The model is temporarily unavailable. Try again later.";
    failExtraction(new ApiError(message, 503));
    const button = await openResearch();
    fillScope();
    fireEvent.change(screen.getByLabelText("Describe your situation"), {
      target: { value: "My landlord kept my deposit after I moved out." },
    });
    fireEvent.click(button);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(message);
    screen.getByRole("button", { name: "Retry extraction" });
  });
});

describe("terms and signup", () => {
  it("keeps signup disabled until consent and passes consent to Clerk", async () => {
    mocks.signedIn = false;
    render(<SignUpPage />);
    const button = screen.getByRole("button", {
      name: "Create account",
    }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Email address"), {
      target: { value: "test@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "some-password" },
    });
    fireEvent.click(screen.getByRole("checkbox"));
    expect(button.disabled).toBe(false);
    fireEvent.submit(button.closest("form")!);
    await waitFor(() =>
      expect(mocks.password).toHaveBeenCalledWith({
        emailAddress: "test@example.com",
        password: "some-password",
        legalAccepted: true,
      }),
    );
  });

  it("requires explicit acceptance and posts the displayed version", async () => {
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === "/terms/current")
        return { version: "next-version", content: "Updated research terms." };
      if (path === "/terms/status")
        return { accepted: false, version: "next-version" };
      return { accepted: true };
    });
    render(<TermsPage />);
    const button = (await screen.findByRole("button", {
      name: "Accept and continue",
    })) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(button);
    await waitFor(() =>
      expect(mocks.apiRequest).toHaveBeenCalledWith(
        "/terms/accept",
        "test-token",
        {
          method: "POST",
          body: JSON.stringify({ version: "next-version", accepted: true }),
        },
      ),
    );
    expect(mocks.push).toHaveBeenCalledWith("/research");
  });

  it("does not prompt again for already accepted current terms", async () => {
    render(<TermsPage />);
    await screen.findByText("Current terms accepted. Continue to research.");
    expect(screen.queryByRole("checkbox")).toBeNull();
  });

  it("renders the reusable disclaimer", () => {
    render(<DisclaimerBanner />);
    expect(screen.getByLabelText("Research disclaimer").textContent).toContain(
      "Research, not legal advice.",
    );
  });
});
