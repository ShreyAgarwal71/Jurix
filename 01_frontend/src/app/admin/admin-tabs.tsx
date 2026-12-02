"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  {
    href: "/admin/feedback",
    label: "Feedback",
  },
  {
    href: "/admin/statute-status",
    label: "Statute status",
  },
  {
    href: "/admin/case-law-status",
    label: "Case-law status",
  },
  {
    href: "/admin/retrieval-benchmark",
    label: "Retrieval benchmark",
  },
  {
    href: "/admin/evaluation",
    label: "Evaluation",
  },
  {
    href: "/admin/problem-reports",
    label: "Problem reports",
  },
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
            aria-current={
              pathname === tab.href || pathname.startsWith(`${tab.href}/`)
                ? "page"
                : undefined
            }
          >
            {tab.label}
          </Link>
        ))}
      </nav>

      {children}
    </>
  );
}
