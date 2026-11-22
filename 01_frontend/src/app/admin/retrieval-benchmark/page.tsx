"use client";

import { ErrorNotice } from "@/app/components/error-notice";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { RUN_STATUS, type RunList, type RunSummary } from "@/lib/evaluation";
import { DisclaimerBanner } from "../../components/disclaimer-banner";
import { Loading, PageHead } from "../../components/ui";

// The retrieval benchmark (US-04-D, T-27, acceptance criterion 5): the 10 questions and their
// expected sources, and a "Run benchmark" button that runs them through retrieval now and shows
// where each expected source ranked. It takes a couple of seconds: retrieval calls no LLM.
// Same admin check as admin/case-law-status/page.tsx. Above the button, the "Last evaluation"
// line names the newest stored evaluation run (US-07-H, T-90) and links to the runs.

// The types below mirror 02_backend/app/schemas/retrieval_benchmark.py.

type Question = {
  id: string;
  question: string;
  jurisdiction: string;
  expected: string[]; // the named sections
  related: string[]; // other sections of the same act on the same problem; they count too
};

type Result = Question & {
  found_rank: number | null; // best rank of a known relevant source among all hits
  found_citation: string | null; // the source found at that rank
  passed: boolean;
  top_citations: string[]; // what came up in the top 5
};

type Report = {
  results: Result[];
  passed_count: number;
  total: number;
  required: number; // 8
  top_n: number; // 5
  passed: boolean;
  ran_at: string | null;
  seconds: number;
};

type Account = { role: string };

export default function RetrievalBenchmarkPage() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [role, setRole] = useState<string | null>(null);
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [report, setReport] = useState<Report | null>(null);
  const [running, setRunning] = useState(false);
  // the "Last evaluation" line's text, or null until the admin's questions have loaded
  const [lastEvaluation, setLastEvaluation] = useState<string | null>(null);
  const [loadRetry, setLoadRetry] = useState(0);
  const [error, setError] = useState<Error | string | null>(null);

  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;
    let active = true;
    async function load() {
      try {
        const token = await getToken();
        if (!active) return;
        setRole(null);
        setQuestions(null);
        setReport(null);
        setLastEvaluation(null);
        setError("");
        const account: Account = await apiRequest("/auth/me", token);
        if (!active) return;
        setRole(account.role);
        if (account.role !== "admin") return;
        const loaded: { questions: Question[] } = await apiRequest(
          "/admin/retrieval-benchmark",
          token,
        );
        if (!active) return;
        setQuestions(loaded.questions);
        // The newest stored evaluation run, for the "Last evaluation" line. It has its own
        // catch: the benchmark works without it, so a failure only shows in the line.
        try {
          const evaluations: RunList = await apiRequest("/admin/evaluation?limit=1", token);
          if (active) setLastEvaluation(lastEvaluationText(evaluations.runs[0]));
        } catch {
          if (active) setLastEvaluation("unavailable");
        }
      } catch (e) {
        if (active) setError(e instanceof Error ? e : "Unable to load the benchmark. Reload the page or check your input.");
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken, isLoaded, isSignedIn, loadRetry]);

  async function run() {
    if (running) return;
    setRunning(true);
    setError("");
    try {
      setReport(await apiRequest("/admin/retrieval-benchmark/run", await getToken()));
    } catch (e) {
      setError(e instanceof Error ? e : "Unable to run the benchmark. Reload the page or check your input.");
    } finally {
      setRunning(false);
    }
  }

  return (
    <>
      <PageHead
        title="Retrieval benchmark"
        description="Run the benchmark questions against the search and see which ones find their expected sources."
      />
      <div className="jx-stack">
        <DisclaimerBanner />
        {!isLoaded && <Loading label="Loading…" />}
        {isLoaded && !isSignedIn && (
          <p>
            <Link className="jx-link" href="/authentication/sign-in">Sign in</Link> as an
            administrator to see this page.
          </p>
        )}
        {isSignedIn && (
          <>
            {error && <ErrorNotice error={error} onRetry={questions ? run : () => { setError(null); setLoadRetry(n => n + 1); }} retrying={running} />}
            {role === null && !error && <Loading label="Checking your account…" />}
            {role !== null && role !== "admin" && <p>This page is for Jurix administrators.</p>}
            {role === "admin" && !questions && !error && (
              <Loading label="Loading the benchmark questions…" />
            )}
            {role === "admin" && questions && (
              <>
                <p>
                  Each question is searched the way <code>POST /research/retrieve</code> searches a
                  request. It passes when a known relevant source is in the top 5: a named
                  section, or another section of the same act that deals with the same problem.
                  The benchmark passes when at least 8 of 10 do.
                </p>
                {lastEvaluation !== null && (
                  <p>
                    Last evaluation: {lastEvaluation} ·{" "}
                    <Link className="jx-link" href="/admin/evaluation">
                      Open the evaluation runs
                    </Link>
                  </p>
                )}
                <button
                  type="button"
                  className="jx-btn"
                  onClick={run}
                  disabled={running}
                >
                  {running ? "Running…" : "▶ Run benchmark"}
                </button>
                {report && <Summary report={report} />}
                <BenchmarkTable questions={questions} report={report} />
              </>
            )}
          </>
        )}
      </div>
    </>
  );
}

function Summary({ report }: { report: Report }) {
  const ranAt = report.ran_at
    ? new Date(report.ran_at).toLocaleString(undefined, { timeZoneName: "short" })
    : "";
  return (
    <p role="status" className="jx-label">
      Result: {report.passed_count} / {report.total} in the top {report.top_n}{" "}
      {report.passed ? (
        <span>✓ PASS</span>
      ) : (
        <span className="jx-error-text">✗ FAIL</span>
      )}{" "}
      (needs {report.required}) · run at {ranAt} · {report.seconds.toFixed(2)} s
    </p>
  );
}

// The questions, with the run's outcome for each once there is a report.
function BenchmarkTable({ questions, report }: { questions: Question[]; report: Report | null }) {
  const results = new Map(report?.results.map((result) => [result.id, result]));
  return (
    <div className="overflow-x-auto">
      <div className="jx-table-wrap" role="region" tabIndex={0} aria-label="Benchmark questions">
        <table className="jx-table">
        <thead>
          <tr>
            <th>#</th>
            <th>Question</th>
            <th>Scope</th>
            <th>Expected source</th>
            <th>Rank</th>
            <th>Pass</th>
            <th>Top 5 found</th>
          </tr>
        </thead>
        <tbody>
          {questions.map((question, index) => {
            const result = results.get(question.id);
            return (
              <tr key={question.id} className="align-top">
                <td>{index + 1}</td>
                <td>{question.question}</td>
                <td>{question.jurisdiction}</td>
                <td>
                  {question.expected.join(" or ")}
                  {question.related.length > 0 && (
                    <span className="jx-xs block">also: {question.related.join(", ")}</span>
                  )}
                </td>
                <td>
                  {result ? (result.found_rank ?? "—") : ""}
                  {result?.found_citation && (
                    <span className="jx-xs block">{result.found_citation}</span>
                  )}
                </td>
                <td>
                  {result ? (result.passed ? "✓" : "✗") : ""}
                </td>
                <td className="jx-xs">{result?.top_citations.join("; ")}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
          </div>
    </div>
  );
}

// The "Last evaluation" line's words for the newest stored run: its date and retrieval score
// once it has completed, its status while it runs or after it failed.
function lastEvaluationText(run: RunSummary | undefined) {
  if (!run) return "No evaluation run stored yet";
  const date = new Date(run.created_at).toLocaleString(undefined, { timeZoneName: "short" });
  if (run.status === "completed" && run.retrieval) {
    return `${date} · retrieval ${run.retrieval.passed} of ${run.retrieval.total}`;
  }
  return `${date} · ${RUN_STATUS[run.status]}`;
}
