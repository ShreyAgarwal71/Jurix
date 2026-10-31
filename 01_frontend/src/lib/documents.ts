import { apiRequest } from "@/lib/api";

export type DocumentSummary = {
  document_id: string;
  title: string;
  kind: "upload" | "paste";
  format: "pdf" | "docx" | "txt" | "text";
  file_name: string | null;
  size_bytes: number | null;
  character_count: number;
  status: "ready";
  created_at: string;
  updated_at: string;
  clause_count: number;
  disclaimer: string;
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
};

export type DocumentDetail = DocumentSummary & {
  text: string;
  clauses: Clause[];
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