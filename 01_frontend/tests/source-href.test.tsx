import { describe, expect, it } from "vitest";
import { sourceHref } from "@/lib/sources";

// T-135: every link to a source page carries where it was opened from.
describe("sourceHref", () => {
  it("links an answer's citation with its search and cited=1", () => {
    expect(sourceHref("1637", { retrievalId: "ret_1", cited: true })).toBe(
      "/sources/1637?retrieval_id=ret_1&cited=1",
    );
  });

  it("links a hit of the results page with its search and its request, not as cited", () => {
    expect(sourceHref("1637", { retrievalId: "ret_1", queryId: "qry_1" })).toBe(
      "/sources/1637?retrieval_id=ret_1&query_id=qry_1",
    );
  });

  it("links a clause answer's citation with its question, its document and cited=1", () => {
    expect(
      sourceHref(1637, { questionId: "cq_1", documentId: "doc_1", cited: true }),
    ).toBe("/sources/1637?question_id=cq_1&document_id=doc_1&cited=1");
  });

  it("leaves out missing values, and has no query string without any", () => {
    expect(sourceHref("1637", { retrievalId: null, queryId: undefined })).toBe("/sources/1637");
  });

  it("encodes the values", () => {
    expect(sourceHref("16 37", { retrievalId: "a&b=c" })).toBe(
      "/sources/16%2037?retrieval_id=a%26b%3Dc",
    );
  });
});
