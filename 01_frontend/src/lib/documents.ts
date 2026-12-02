import { apiRequest } from "@/lib/api";
import type { Jurisdiction } from "@/lib/settings";
import type { Feedback } from "./feedback";

export type DocumentStage = {
  name: "ready" | "explaining" | "labelling" | "failed";
  job_id: string | null;
  completed: number | null;
  total: number | null;
  clause_count: number;
  explained_count: number;
  labelled_count: number;
  flagged_count: number;
  error: { code: string; message: string; retryable: boolean } | null;
  retry_action: "explain" | "classify" | null;
};

export type DocumentSummary = {
  document_id: string;
  title: string;
  kind: "upload" | "paste";
  format: "pdf" | "docx" | "txt" | "text";
  file_name: string | null;
  size_bytes: number | null;
  character_count: number;
  status: "ready";
  stage?: DocumentStage; // Older cached responses and test fixtures may omit this.
  created_at: string;
  updated_at: string;
  clause_count: number;
  disclaimer: string;
};

// A clause's accepted explanation. The server stores one only after its advice check passed,
// so advice_check is always "not_flagged".
export type Explanation = {
  explanation_id?: string | null;
  my_feedback?: Feedback | null;
  text: string;
  word_count: number;
  advice_check: "not_flagged";
  created_at: string;
};

export type RiskCategory =
  | "mandatory_arbitration"
  | "auto_renewal"
  | "unilateral_amendment"
  | "liability_waiver"
  | "non_compete";

export type ClauseRisk = {
  category: RiskCategory;
  reason: string;
  created_at: string;
};

export type ClassificationProgress = {
  status: "not_started" | "queued" | "running" | "completed" | "failed";
  job_id: string | null;
  jurisdiction: Jurisdiction | null;
  labelled: number;
  flagged: number;
  total: number;
  law_completed?: number;
  law_total?: number;
};

export type Clause = {
  clause_id: string;
  position: number;
  heading: string | null;
  text: string;
  start_char: number;
  end_char: number;
  heading_path: string[];
  section_position: number | null;
  is_continuation: boolean;
  // This field and DocumentDetail's explanation_progress are optional here although the API
  // always sends them since T-72: older test fixtures do not have them.
  explanation?: Explanation | null; // null until the clause is explained
  risk?: ClauseRisk | null;
  law_lookup?: ClauseLawLookup | null;
};

// How far a document's explanations are: `explained` of its `total` clauses have one.
// status and job_id are those of the newest explanation job, or not_started and null before
// any.
export type ExplanationProgress = {
  status: "not_started" | "queued" | "running" | "completed" | "failed";
  explained: number;
  total: number;
  job_id: string | null;
};

export type DocumentDetail = DocumentSummary & {
  text: string;
  clauses: Clause[];
  explanation_progress?: ExplanationProgress; // optional: see Clause.explanation
  classification_progress?: ClassificationProgress;
};

// The envelope of a model job (03_documents/05 API Contract.md, section 17): the answer to a
// started explanation and to GET /operations/{job_id}.
export type JobEnvelope = {
  job_id: string;
  operation: string;
  resource_id: string; // for an explanation job, the document's id
  status: "queued" | "running" | "completed" | "failed";
  wait_seconds: number; // the estimated wait for the shared AI service; 0 once the job ended
  progress: { completed: number; total: number; unit: string } | null;
  result: { kind: string; document_id?: string } | null; // set only on a completed job
  error: { code: string; message: string; retryable: boolean } | null; // only on a failed job
  created_at: string;
  updated_at: string;
  disclaimer: string;
};

export type DocumentList = {
  documents: DocumentSummary[];
  next_cursor: string | null;
  disclaimer: string;
};

export async function getDocuments(
  token: string | null,
  cursor?: string,
): Promise<DocumentList> {
  const query = new URLSearchParams({ limit: "20" });

  if (cursor !== undefined) {
    query.set("cursor", cursor);
  }

  return apiRequest(`/documents?${query.toString()}`, token);
}

export async function getDocument(
  token: string | null,
  documentId: string,
): Promise<DocumentDetail> {
  return apiRequest(
    `/documents/${encodeURIComponent(documentId)}`,
    token,
  );
}

export async function pasteDocument(
  token: string | null,
  text: string,
  title?: string,
): Promise<DocumentDetail> {
  return apiRequest("/documents", token, {
    method: "POST",
    body: JSON.stringify({
      text,
      ...(title !== undefined ? { title } : {}),
    }),
  });
}

export async function uploadDocument(
  token: string | null,
  file: File,
  title?: string,
): Promise<DocumentDetail> {
  const form = new FormData();
  form.append("file", file);

  if (title !== undefined) {
    form.append("title", title);
  }

  return apiRequest("/documents", token, {
    method: "POST",
    body: form,
  });
}

// Starts explaining the document's clauses, or continues after a failed job. The answer is
// a job envelope to poll (202), or the document itself when every clause already has an
// explanation (200).
export async function startExplanations(
  token: string | null,
  documentId: string,
): Promise<DocumentDetail | JobEnvelope> {
  return apiRequest(
    `/documents/${encodeURIComponent(documentId)}/explain`,
    token,
    { method: "POST" },
  );
}

// apiRequest returns the body without its status code, so the two answers of
// startExplanations are told apart by their fields: only the envelope has a job_id.
export function isJobEnvelope(
  body: DocumentDetail | JobEnvelope,
): body is JobEnvelope {
  return "job_id" in body;
}

export async function getJob(
  token: string | null,
  jobId: string,
): Promise<JobEnvelope> {
  return apiRequest(`/operations/${encodeURIComponent(jobId)}`, token);
}

export async function startClassification(
  token: string | null,
  documentId: string,
  jurisdiction: Jurisdiction,
): Promise<DocumentDetail | JobEnvelope> {
  return apiRequest(
    `/documents/${encodeURIComponent(documentId)}/classify`,
    token,
    {
      method: "POST",
      body: JSON.stringify({ jurisdiction }),
    },
  );
}

export type ClauseLawLookup = {
  retrieval_id: string | null;
  jurisdiction: Jurisdiction;
  status:
    | "pending"
    | "running"
    | "results_found"
    | "no_relevant_results"
    | "failed";
  sources: {
    source_id: string;
    title: string;
    citation: string;
    excerpt: string;
  }[];
};
export async function renameDocument(
  token: string | null,
  documentId: string,
  title: string,
): Promise<DocumentDetail> {
  return apiRequest(`/documents/${encodeURIComponent(documentId)}`, token, {
    method: "PATCH",
    body: JSON.stringify({ title }),
  });
}

export async function deleteDocument(
  token: string | null,
  documentId: string,
): Promise<void> {
  await apiRequest(`/documents/${encodeURIComponent(documentId)}`, token, {
    method: "DELETE",
  });
}
