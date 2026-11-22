"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

// The tabs above every admin page (US-03-B-02, T-108). Each page still checks the role itself:
// the API answers 403 admin_required to anyone else.

const TABS = [
  { href: "/admin/statute-status", label: "Statute status" },
  { href: "/admin/case-law-status", label: "Case-law status" },
  { href: "/admin/retrieval-benchmark", label: "Retrieval benchmark" },
  { href: "/admin/evaluation", label: "Evaluation" },
];

export function AdminTabs({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  return (
    <>
      <span className="jx-eyebrow">Administration</span>
      <nav aria-label="Admin pages" className="jx-tabs">
        {TABS.map((tab) => (
          <Link
            key={tab.href}
            href={tab.href}
            aria-current={pathname === tab.href || pathname.startsWith(`${tab.href}/`) ? "page" : undefined}
          >
            {tab.label}
          </Link>
        ))}
      </nav>
      {children}
    </>
  );
}
