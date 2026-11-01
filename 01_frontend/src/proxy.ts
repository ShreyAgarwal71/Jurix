import { clerkMiddleware } from "@clerk/nextjs/server";

// Pages a visitor must be signed in to open. The landing page, the terms page (the sign-up form
// links to it) and the authentication pages stay public. A plain path check rather than Clerk's
// createRouteMatcher, which Clerk 7 logs as deprecated.
const PROTECTED_PREFIXES = [
  "/research",
  "/sources",
  "/admin",
  "/settings",
  "/documents",
  "/matters",
];

function isProtected(pathname: string): boolean {
  return PROTECTED_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`),
  );
}

export default clerkMiddleware(async (auth, request) => {
  if (isProtected(request.nextUrl.pathname)) {
    // A signed-out visitor is sent to the sign-in page (US-01-A, acceptance criterion 6).
    // protect() needs a full URL; Clerk turns it into a redirect response.
    await auth.protect({
      unauthenticatedUrl: new URL("/authentication/sign-in", request.url).toString(),
    });
  }
});

export const config = {
  matcher: [
    // Skip Next.js internals and all static files, unless found in search params
    "/((?!_next|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|csv|docx?|xlsx?|zip|webmanifest)).*)",
    // Always run for Clerk's auto-proxy path
    "/__clerk/:path*",
    // Always run for API routes
    "/(api|trpc)(.*)",
  ],
};
