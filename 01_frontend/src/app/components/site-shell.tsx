"use client";

import { usePathname } from "next/navigation";
import { SiteFooter } from "./site-footer";
import { SiteHeader } from "./site-header";

// The frame around every page (US-03-B-01, T-104): the skip link, the header, one page container
// with a single content width, and the footer. The authentication pages have their own
// full-screen design, and the /drafts and /landing pages carry their own header and footer, so
// they are shown without it.

const OWN_FRAME = ["/authentication", "/drafts", "/landing"];

export function SiteShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  if (OWN_FRAME.some((path) => pathname === path || pathname.startsWith(`${path}/`))) {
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
