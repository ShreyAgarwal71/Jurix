import { apiRequest } from "./api";
import { getLastFailure, type FailureContext } from "./failure-context";

export const REPORTS_CHANGED = "jurix:problem-reports-changed";

export type ReportContext = {
  page_address: string;
  occurred_at: string;
  browser: string;
  last_failure: FailureContext | null;
};

export type CreatedReport = {
  report_id: string;
  reference: string;
  status: "open" | "resolved";
  received_at: string;
};

export type ProblemReport = CreatedReport &
  Partial<ReportContext> & {
    description: string;
    resolved_at: string | null;
  };

export type ReportPage = {
  reports: ProblemReport[];
  next_cursor: string | null;
};

export type ReportFilter = "open" | "resolved" | "all";

function clip(value: string, limit: number) {
  return Array.from(value).slice(0, limit).join("");
}

export function captureReportContext(): ReportContext {
  const last = getLastFailure();

  return {
    page_address: clip(window.location.pathname, 2048),
    occurred_at: new Date().toISOString(),
    browser: clip(navigator.userAgent, 500),
    last_failure: last
      ? {
          code: last.code === null ? null : clip(last.code, 128),
          request_id:
            last.request_id === null ? null : clip(last.request_id, 255),
          occurred_at: last.occurred_at,
        }
      : null,
  };
}

export function sendProblemReport(
  token: string | null,
  context: ReportContext,
  description: string,
): Promise<CreatedReport> {
  return apiRequest("/problem-reports", token, {
    method: "POST",
    body: JSON.stringify({
      ...context,
      description: description.trim(),
    }),
  });
}

export async function loadReports(
  token: string | null,
  admin: boolean,
  status: ReportFilter,
  cursor: string | null = null,
): Promise<ReportPage> {
  const query = new URLSearchParams({ limit: "20" });

  if (admin) query.set("status", status);
  if (cursor) query.set("cursor", cursor);

  const result = await apiRequest(
    `${admin ? "/admin/problem-reports" : "/problem-reports/mine"}?${query}`,
    token,
    { cache: "no-store" },
  );

  if (
    !Array.isArray(result?.reports) ||
    !(
      result.next_cursor === null ||
      typeof result.next_cursor === "string"
    )
  ) {
    throw new Error("Your problem reports could not be loaded. Try again.");
  }

  return result;
}

export function resolveReport(
  token: string | null,
  reportId: string,
): Promise<ProblemReport> {
  return apiRequest(
    `/admin/problem-reports/${encodeURIComponent(reportId)}`,
    token,
    {
      method: "PATCH",
      body: JSON.stringify({ status: "resolved" }),
    },
  );
}