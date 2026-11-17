// A link to a source page that says where it was opened from (US-07-D, T-135): the stored
// search or clause question whose passage the page shows, the page to go back to, and whether
// an answer cited the passage. The answer, the clause answer and the results page link with it;
// the source page asks the API with it too, since the API's address has the same shape.

export type SourceLinkContext = {
  retrievalId?: string | null; // the stored search that found the source
  queryId?: string | null; // the research request, when the link comes from the results page
  questionId?: string | null; // the stored clause question that cited the source
  documentId?: string | null; // the document of that clause question
  cited?: boolean; // true when the link is an answer's citation
};

// The query parameters in the order the page's address shows them.
export function sourceHref(sourceId: string | number, context: SourceLinkContext): string {
  const params = new URLSearchParams();
  if (context.retrievalId) params.set("retrieval_id", context.retrievalId);
  if (context.queryId) params.set("query_id", context.queryId);
  if (context.questionId) params.set("question_id", context.questionId);
  if (context.documentId) params.set("document_id", context.documentId);
  if (context.cited) params.set("cited", "1");

  const query = params.toString();
  const path = `/sources/${encodeURIComponent(String(sourceId))}`;
  return query ? `${path}?${query}` : path;
}
