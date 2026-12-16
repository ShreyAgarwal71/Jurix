import { apiRequest } from "./api";

export type HistoryEntry = {
  query_id: string;
  jurisdiction: string;
  issue_category: string;
  description: string;
  description_first_line: string;
  created_at: string | null;
  facts_status: string;
  outcome: "answered" | "no_answer" | "not_finished";
  latest_retrieval_id: string | null;
  latest_answer_id: string | null;
  saved_in_matters: { matter_id: string; name: string }[];
  open_target: {
    kind: "answer" | "results" | "intake";
    resource_id: string;
  };
};

export type HistoryPage = {
  queries: HistoryEntry[];
  next_cursor: string | null;
};

export type HistoryHit = {
  source_id: string;
  rank: number;
  title: string;
  citation: string;
  excerpt: string;
};

export type HistoryRetrieval = {
  query_id: string;
  retrieval_id: string;
  jurisdiction: string;
  issue_category: string;
  status: "results_found" | "no_relevant_results";
  hits: HistoryHit[];
  cannot_answer?: { message: string } | null;
  case_treatment_notice: string;
};

export type HistoryChange = {
  source_id: string;
  kind: "moved" | "appeared" | "disappeared" | "changed";
  old_rank: number | null;
  new_rank: number | null;
};

export type HistoryRerun = {
  original_retrieval: HistoryRetrieval | null;
  new_retrieval: HistoryRetrieval;
  comparison: {
    unchanged: boolean;
    changes: HistoryChange[];
  };
};

export const HISTORY_DELETED = "jurix:research-history-deleted";

export const OUTCOMES = {
  answered: "Answered",
  no_answer: "No answer",
  not_finished: "Not finished",
};

const SCOPES: Record<string, string> = {
  "US-IN": "Indiana + federal law",
  "US-FED": "Federal law only",
};

const CATEGORIES: Record<string, string> = {
  housing: "Housing",
  employment: "Employment",
  contracts: "Contracts",
  other: "Other",
};

export function scopeLabel(jurisdiction: string, category: string) {
  return `${SCOPES[jurisdiction] ?? jurisdiction} · ${
    CATEGORIES[category] ?? category
  }`;
}

export function historyTime(value: string | null) {
  if (!value || Number.isNaN(new Date(value).getTime())) {
    return "Date unavailable";
  }

  return new Date(value).toLocaleString(undefined, {
    timeZoneName: "short",
  });
}

export function resultsHref(queryId: string, retrievalId: string) {
  return `/research/results?query_id=${encodeURIComponent(
    queryId,
  )}&retrieval_id=${encodeURIComponent(retrievalId)}`;
}

export function historyHref(
  row: Pick<HistoryEntry, "query_id"> & Partial<HistoryEntry>,
) {
  const target = row.open_target;

  if (target?.kind === "answer") {
    return `/research/history/answer/${encodeURIComponent(target.resource_id)}`;
  }

  if (target?.kind === "results") {
    return resultsHref(row.query_id, target.resource_id);
  }

  if (
    target?.kind === "intake" ||
    (row.facts_status && row.facts_status !== "confirmed")
  ) {
    return `/research/review/${encodeURIComponent(
      target?.resource_id ?? row.query_id,
    )}`;
  }

  if (row.latest_retrieval_id) {
    return resultsHref(row.query_id, row.latest_retrieval_id);
  }

  // Compatibility with the older confirmed-query picker response.
  return `/research/results?query_id=${encodeURIComponent(row.query_id)}`;
}

export async function loadHistory(
  token: string | null,
  cursor: string | null = null,
): Promise<HistoryPage> {
  const suffix =
    cursor === null ? "" : `?cursor=${encodeURIComponent(cursor)}`;

  const body = await apiRequest(`/research/queries${suffix}`, token, {
    cache: "no-store",
  });

  if (
    !Array.isArray(body?.queries) ||
    !(body.next_cursor === null || typeof body.next_cursor === "string")
  ) {
    throw new Error("Unable to read your past searches. Try again.");
  }

  return body;
}

export async function rerunHistory(
  queryId: string,
  token: string | null,
): Promise<HistoryRerun> {
  const body = await apiRequest(
    `/research/queries/${encodeURIComponent(queryId)}/rerun`,
    token,
    { method: "POST" },
  );

  if (
    body?.new_retrieval?.query_id !== queryId ||
    (body.original_retrieval !== null &&
      body.original_retrieval?.query_id !== queryId) ||
    !Array.isArray(body?.comparison?.changes)
  ) {
    throw new Error("Unable to read the rerun results. Try again.");
  }

  return body;
}