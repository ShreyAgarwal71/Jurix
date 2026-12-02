"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useState } from "react";
import { ProblemReportsList } from "../../components/problem-reports-list";
import { Loading, PageHead } from "../../components/ui";
import type { ReportFilter } from "@/lib/problem-reports";

export default function ProblemReportsPage() {
  const { isLoaded, isSignedIn, userId } = useAuth();
  const [status, setStatus] = useState<ReportFilter>("open");

  return (
    <>
      <PageHead
        title="Problem reports"
        description="Review submitted technical problems and mark them resolved."
      />

      {!isLoaded ? (
        <Loading label="Loading…" />
      ) : !isSignedIn ? (
        <Link href="/authentication/sign-in" className="jx-btn">
          Sign in
        </Link>
      ) : (
        <div className="jx-stack">
          <label className="jx-field">
            <span className="jx-label">Report status</span>

            <select
              className="jx-select"
              value={status}
              onChange={(event) =>
                setStatus(event.target.value as ReportFilter)
              }
            >
              <option value="open">Open</option>
              <option value="resolved">Resolved</option>
              <option value="all">All</option>
            </select>
          </label>

          <ProblemReportsList
            key={`${userId}:${status}`}
            admin
            status={status}
          />
        </div>
      )}
    </>
  );
}
