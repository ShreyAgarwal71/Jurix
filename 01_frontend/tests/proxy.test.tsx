import { beforeEach, describe, expect, it, vi } from "vitest";
import proxy from "../src/proxy";

// Tests for the signed-in pages in src/proxy.ts (US-04-A, T-78, acceptance criterion 7). Clerk's
// middleware is mocked to hand back the function proxy.ts gives it, so each test calls that
// function with a page address and checks whether it asks Clerk to send the visitor to sign in.

const mocks = vi.hoisted(() => ({ protect: vi.fn() }));

vi.mock("@clerk/nextjs/server", () => ({
  clerkMiddleware: (handler: unknown) => handler,
}));

type Handler = (
  auth: { protect: typeof mocks.protect },
  request: { nextUrl: { pathname: string }; url: string },
) => Promise<void>;

async function visit(pathname: string) {
  await (proxy as unknown as Handler)(
    { protect: mocks.protect },
    { nextUrl: { pathname }, url: `http://localhost:3000${pathname}` },
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("signed-in pages", () => {
  it("sends a signed-out visitor from /settings to the sign-in page", async () => {
    await visit("/settings");

    expect(mocks.protect).toHaveBeenCalledWith({
      unauthenticatedUrl: "http://localhost:3000/authentication/sign-in",
    });
  });

  it("protects pages under /settings too", async () => {
    await visit("/settings/anything");

    expect(mocks.protect).toHaveBeenCalledTimes(1);
  });

  it.each(["/", "/terms", "/authentication/sign-in", "/settingsx", "/documentsx", "/mattersx"])(
    "leaves %s open",
    async (pathname) => {
      await visit(pathname);

      expect(mocks.protect).not.toHaveBeenCalled();
    },
  );

  it.each([
    "/research",
    "/sources/1",
    "/admin/statute-status",
    "/documents",
    "/documents/doc-1",
    "/matters",
    "/matters/matter-1",
  ])("still protects %s", async (pathname) => {
    await visit(pathname);

    expect(mocks.protect).toHaveBeenCalledTimes(1);
  });
});
