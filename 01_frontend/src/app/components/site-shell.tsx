"use client";

import { usePathname } from "next/navigation";
import { SiteFooter } from "./site-footer";
import { SiteHeader } from "./site-header";

// The frame around every page (US-03-B-01, T-104): the skip link, the header, one page container
// with a single content width, and the footer. The /drafts and /landing pages carry their own
// header and footer, so they are shown without it. The authentication pages have their own
// full-screen design but no footer of their own, so they get the footer only: its disclaimer and
// links belong on every page.

const OWN_FRAME = ["/drafts", "/landing"];

export function SiteShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  const under = (path: string) => pathname === path || pathname.startsWith(`${path}/`);

  if (under("/authentication")) {
    return (
      <>
        {children}
        <SiteFooter />
      </>
    );
  }
  if (OWN_FRAME.some(under)) {
    return <>{children}</>;
  }

  return (
    <>
      <a href="#content" className="jx-skip">
        Skip to content
      </a>
      <SiteHeader />
      <div id="content" tabIndex={-1} className="jx-main">
        <div className="jx-container">{children}</div>
      </div>
      <SiteFooter />
    </>
  );
}
