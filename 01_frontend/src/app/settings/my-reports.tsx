"use client";

import { useAuth } from "@clerk/nextjs";
import { ProblemReportsList } from "../components/problem-reports-list";

export function MyProblemReports() {
  const { isLoaded, isSignedIn, userId } = useAuth();

  if (!isLoaded || !isSignedIn) return null;

  return (
    <section aria-labelledby="my-reports-heading" className="jx-stack">
      <h2 id="my-reports-heading">My reports</h2>
      <ProblemReportsList key={userId} />
    </section>
  );
}
