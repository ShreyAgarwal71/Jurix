"use client";

import { useAuth } from "@clerk/nextjs";
import { usePathname } from "next/navigation";
import { useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import { ButtonLink } from "./ui";
import { SiteFooter } from "./site-footer";
import { SiteHeader } from "./site-header";

// The frame around every page (US-03-B-01, T-104): the skip link, the header as the left sidebar,
// a top bar that pages fill through TopBarSlot, one page container with a single content width,
// and the footer. The authentication pages have their own full-screen design, and the /drafts and
// /landing pages carry their own header and footer, so they are shown without it.

const OWN_FRAME = ["/authentication", "/drafts", "/landing"];

const noChange = () => () => {};

export function TopBarSlot({ side, children }: { side: "left" | "right"; children: React.ReactNode }) {
  const target = useSyncExternalStore(noChange, () => document.getElementById(`jx-topbar-${side}`), () => null);
  return target ? createPortal(children, target) : <div className={`jx-topbar-${side}`}>{children}</div>;
}

function TopBar({ pathname }: { pathname: string }) {
  const { isLoaded, isSignedIn } = useAuth();

  return (
    <div className="jx-topbar jx-no-print">
      <div id="jx-topbar-left" className="jx-topbar-left" />
      <div id="jx-topbar-right" className="jx-topbar-right">
        {isLoaded && isSignedIn && pathname !== "/research" && (
          <ButtonLink href="/research">New search</ButtonLink>
        )}
      </div>
    </div>
  );
}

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
      <div className="jx-app">
        <SiteHeader />
        <div className="jx-workspace">
          <TopBar pathname={pathname} />
          <div id="content" tabIndex={-1} className="jx-main">
            <div className="jx-container">{children}</div>
          </div>
          <SiteFooter />
        </div>
      </div>
    </>
  );
}
