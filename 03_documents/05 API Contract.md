# 05 Sprint 1 API Contract • Jurix

Version: 0.2 — October 4, 2026. Version 0.1 was the proposed baseline of October 3.
Owner: Shrey Agarwal (T-41). Changes are welcome; update this document and its examples together before changing a shared response shape.

Changed in 0.2 (team decision, October 4): `passage_id` is removed, and `source_id` alone names the passage a hit or a citation points at. The integration checklist now names who builds the model client.

## Purpose and scope

This contract lets Shrey build intake and extraction, Rachel build retrieval, Noah build generation and validation, and Khue build authentication and evidence views independently. It specifies externally visible behavior; it does not prescribe database tables or model prompts. These endpoints are planned, not implemented by this document.

Sprint 1 flow:

1. Create an intake.
2. Extract candidate facts.
3. Let the user edit and confirm facts.
4. Retrieve passages using the saved scope and confirmed facts.
5. Generate and validate an answer using that retrieval result.
6. Open a citation's exact passage.

Contract uploads, matter management, follow-ups, and scheduled refresh are outside this version.

## Shared conventions

- Paths are relative to the FastAPI server origin. JSON names use `snake_case`.
- All endpoints below require a provider-issued bearer token: `Authorization: Bearer <token>`. The backend validates it and determines the user; requests never choose a `user_id`.
- The backend must enforce ownership of queries, retrievals, and answers. A missing resource or one owned by another user returns the same 404 response. Source endpoints require authentication but expose only public corpus text.
- Resource IDs are opaque strings. Prefixes in examples are illustrative; clients must not parse them.
- A `source_id` names one stored passage: a chunk row of `law.statute_chunks` or `law.case_law_chunks`. Chunk ids are unique across both tables, so one id is enough and there is no separate passage id.
- Dates use `YYYY-MM-DD`; timestamps use RFC 3339 UTC, such as `2026-10-03T18:00:00Z`. Unknown dates are `null`.
- Successful responses include `disclaimer`: `Research, not legal advice.` Responses that display cases also include `case_treatment_notice`: `Jurix does not verify whether a cited case has been overruled or superseded.`
- Unknown request fields are rejected. Missing required fields and invalid values return 422. Clients should handle errors by `code`, not by parsing message text.
- Auth integration must enforce acceptance of the current terms before research access; outdated or missing acceptance returns 403 `terms_acceptance_required`. The signup contract belongs to the accounts/terms work.

### Supported scope

Initial proposed state: Indiana. This is a project scope decision, not inferred from a user's location. Both ingestion owners must use the same state; if changed, update this contract and configuration together before ingesting.

`jurisdiction` is `US-IN` (Indiana) or `US-FED` (federal only). A `US-IN` query searches Indiana **and federal** sources. A `US-FED` query searches only federal sources. Unsupported values are rejected; they never silently broaden the search.

`issue_category` is `housing`, `employment`, `contracts`, or `other`. The UI displays friendly labels. Retrieval receives the category as well as jurisdiction. Sources must have compatible category tags; `other` disables category filtering while preserving jurisdiction filtering. Corpus owners and Rachel must agree on tagging before retrieval integration.

## 1. Create intake — Shrey

`POST /intake` → 201

Request:

```json
{
  "jurisdiction": "US-IN",
  "issue_category": "housing",
  "description": "My landlord kept my security deposit after I moved out. I received no explanation."
}
```

Response:

```json
{
  "query_id": "qry_demo_01",
  "jurisdiction": "US-IN",
  "issue_category": "housing",
  "description": "My landlord kept my security deposit after I moved out. I received no explanation.",
  "facts_status": "not_extracted",
  "created_at": "2026-10-03T18:00:00Z",
  "disclaimer": "Research, not legal advice."
}
```

All request fields are required. Trim surrounding whitespace from the description, then enforce 20–2,000 Unicode code points, inclusive. No AI call or retrieval occurs here. The query belongs to the authenticated user. Refreshing the UI must not implicitly submit a second intake.

## 2. Extract candidate facts — Shrey

`POST /intake/{query_id}/extract` with no request body → 200

```json
{
  "query_id": "qry_demo_01",
  "status": "ready_for_review",
  "facts": [
    {"fact_id": "fact_01", "text": "The landlord kept the security deposit after the user moved out."},
    {"fact_id": "fact_02", "text": "The user received no explanation for the retained deposit."}
  ],
  "clarifying_questions": [],
  "disclaimer": "Research, not legal advice."
}
```

`status` is `ready_for_review` or `needs_detail`. Facts are observations from the description, not legal conclusions. Do not infer dates, amounts, notices, or events that were not supplied. Return 1–20 facts for `ready_for_review`; each fact has a unique ID and 1–500 characters of trimmed text.

For valid-length but vague input, return 200 with `needs_detail`, an empty `facts` array, and 1–3 plain-language `clarifying_questions`. This is an expected outcome, not a server error. The user can create a new intake with an expanded description. Retrieval stays blocked until facts are confirmed.

Validate model output against the schema. Allow at most two model attempts total, with a 10-second timeout per attempt. Invalid output after retry returns 502 `extraction_invalid_output`; exhausted timeouts return 504 `extraction_timeout`; provider unavailability returns 503 `model_unavailable`. The UI shows processing and retry actions. Extraction may run again before confirmation; after confirmation return 409 `facts_already_confirmed` to avoid overwriting user edits.

## 3. Confirm corrected facts — Shrey

`PUT /intake/{query_id}/facts` → 200

Request:

```json
{
  "facts": [
    {"fact_id": "fact_01", "text": "The landlord kept my $900 security deposit after I moved out."},
    {"fact_id": "fact_02", "text": "I received no written explanation."}
  ]
}
```

Response:

```json
{
  "query_id": "qry_demo_01",
  "facts_status": "confirmed",
  "facts_revision": 1,
  "facts": [
    {"fact_id": "fact_01", "text": "The landlord kept my $900 security deposit after I moved out."},
    {"fact_id": "fact_02", "text": "I received no written explanation."}
  ],
  "disclaimer": "Research, not legal advice."
}
```

This replaces the complete fact list: an omitted fact is deleted. Sprint 1 supports editing/deleting extracted facts, not adding new fact IDs. Require 1–20 unique IDs from this query's current extracted list, each with 1–500 trimmed characters. Confirmation requires extraction status `ready_for_review`; otherwise return 409 `facts_not_ready`.

The server stores exactly these user-confirmed facts and increments `facts_revision` on changes. An identical repeat is idempotent and keeps the revision. Changing confirmed facts invalidates earlier retrievals for new generation, while historical results remain associated with their original revision.

## 4. Retrieve law — Rachel

`POST /research/retrieve` → 200

Request:

```json
{"query_id": "qry_demo_01"}
```

Response (synthetic fixture, not a real statute or legal claim):

```json
{
  "retrieval_id": "ret_demo_01",
  "query_id": "qry_demo_01",
  "facts_revision": 1,
  "status": "results_found",
  "jurisdiction": "US-IN",
  "issue_category": "housing",
  "hits": [
    {
      "rank": 1,
      "source_id": "src_demo_01",
      "source_type": "statute",
      "title": "Synthetic deposit provision — fixture only",
      "citation": "DEMO SECTION 1",
      "jurisdiction": "US-IN",
      "source_name": "Synthetic test corpus",
      "source_url": "https://example.com/jurix-fixture",
      "excerpt": "This synthetic provision describes security deposits and written explanations.",
      "court": null,
      "decision_date": null,
      "code_title": "Synthetic Code",
      "section": "1",
      "effective_date": null,
      "corpus_refreshed_at": null,
      "score": 0.0325
    }
  ],
  "disclaimer": "Research, not legal advice.",
  "case_treatment_notice": "Jurix does not verify whether a cited case has been overruled or superseded."
}
```

Retrieve from the saved scope and confirmed facts; return 409 `facts_not_confirmed` otherwise. Return up to 10 passages, merging vector and keyword ranks using reciprocal rank fusion (initial constant 60). `score` is the fused ranking score, not a probability or confidence percentage. Apply a separate relevance gate before ranking/display; Rachel owns its configuration and benchmark tuning. Break score ties by `source_id` for repeatable ordering on unchanged data.

`source_type` is `case` or `statute`. For cases, `court` and `decision_date` carry case metadata and statute fields are null; for statutes the reverse applies. Dates may be null if unavailable. `excerpt` is the exact retrieved chunk, not an AI summary. The UI can shorten it visually without altering the stored passage.

If no passage passes the relevance gate, return the same envelope with `status: "no_relevant_results"`, `hits: []`, and `message: "No relevant sources were found in the selected scope."` Generation must not proceed from this response. Missing refresh timestamps display as `Refresh date unavailable`. Refresh timestamps come from the latest successful run for the matching source/corpus, not the newest run of any type.

Save a retrieval snapshot, including passage text and scope, keyed by `retrieval_id`. It is the input to generation and preserves evidence even if ingestion later updates a passage.

## 5. Generate and validate an answer — Noah

`POST /research/generate` → 200

Request:

```json
{"retrieval_id": "ret_demo_01"}
```

Response (synthetic fixture):

```json
{
  "answer_id": "ans_demo_01",
  "query_id": "qry_demo_01",
  "retrieval_id": "ret_demo_01",
  "facts_revision": 1,
  "status": "answered",
  "sentences": [
    {
      "sentence_id": "sent_demo_01",
      "text": "The example provision describes security deposits and written explanations.",
      "citations": [
        {"citation_number": 1, "source_id": "src_demo_01", "validated": true}
      ]
    }
  ],
  "word_count": 9,
  "disclaimer": "Research, not legal advice.",
  "case_treatment_notice": "Jurix does not verify whether a cited case has been overruled or superseded."
}
```

Use only passages from this retrieval snapshot, plus the saved confirmed facts. Do not fetch arbitrary source IDs suggested by the model. A stale facts revision returns 409 `stale_retrieval`; the frontend must retrieve again. A retrieval without relevant results returns 409 `no_retrieval_results`.

`status` is `answered` or `insufficient_support`. For `answered`, return at least one sentence, each with at least one validated citation; all cited IDs must match a hit in this retrieval. Suppress a sentence if any attached citation fails existence or support checking. Apply the advice-language guard before returning the answer. If no acceptable sentences remain, return 200 `insufficient_support`, `sentences: []`, `word_count: 0`, and `message: "The retrieved sources did not support an answer that could be validated."`

`validated` means the Sprint 1 existence and lightweight support checks passed; it is not a guarantee of legal accuracy. Validator failure returns 503 `validation_unavailable`, never an apparently validated answer. Malformed generation output gets one retry, then 502 `generation_invalid_output`; exhausted generation timeouts return 504 `generation_timeout`. Use 10 seconds per model attempt initially. Advice-guard failure returns 503 `answer_check_unavailable`.

Enforce at most 200 words across sentence texts, counting whitespace-separated tokens, excluding citation markers/disclaimers. Remove whole sentences from the end if needed; never truncate inside a sentence. Target grade 8–10 readability. Number citations in order of first appearance, reusing numbers for repeated sources. The UI renders citations from structured objects, not model-written links. Support-level labels are deferred beyond Sprint 1.

## 6. Open evidence — Khue

`GET /sources/{source_id}?retrieval_id={retrieval_id}` → 200

Citation links must supply `retrieval_id` so the viewer receives the exact snapshot text used in validation. Check ownership of `retrieval_id` and that it contains this source; otherwise return 404 `source_not_found`.

```json
{
  "source_id": "src_demo_01",
  "retrieval_id": "ret_demo_01",
  "source_type": "statute",
  "title": "Synthetic deposit provision — fixture only",
  "citation": "DEMO SECTION 1",
  "jurisdiction": "US-IN",
  "source_name": "Synthetic test corpus",
  "source_url": "https://example.com/jurix-fixture",
  "source_excerpt": "This synthetic provision describes security deposits and written explanations.",
  "full_text": "This synthetic provision describes security deposits and written explanations.",
  "court": null,
  "decision_date": null,
  "code_title": "Synthetic Code",
  "section": "1",
  "effective_date": null,
  "corpus_refreshed_at": null,
  "disclaimer": "Research, not legal advice.",
  "case_treatment_notice": "Jurix does not verify whether a cited case has been overruled or superseded."
}
```

Without `retrieval_id`, return the current source metadata and full text with `retrieval_id` and `source_excerpt` null. `full_text` is the current available source text and may be null if only chunks are stored; `source_excerpt` is always the snapshot text for citation requests. Label them separately if both are displayed. Unknown sources return 404. The UI displays excerpts as distinct quote blocks and links to `source_url` for the complete original source.

## Common errors

All failed responses, including framework validation errors, use this envelope:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Description must contain between 20 and 2,000 characters.",
    "retryable": false,
    "details": [{"field": "description", "message": "Description is too short."}]
  },
  "request_id": "req_demo_01",
  "disclaimer": "Research, not legal advice."
}
```

`details` is always an array, empty when not applicable. Never echo query text, document text, tokens, provider output, or stack traces into errors or logs. `request_id` correlates errors with safe server logs. `retryable` means the same unchanged request may succeed later, not that the client should retry indefinitely.

| HTTP | Code examples | Retryable |
| --- | --- | --- |
| 401 | `authentication_required` | false; sign in |
| 403 | `terms_acceptance_required` | false; accept current terms |
| 404 | `query_not_found`, `retrieval_not_found`, `source_not_found` | false |
| 409 | `facts_not_ready`, `facts_not_confirmed`, `facts_already_confirmed`, `stale_retrieval`, `no_retrieval_results` | false; change workflow state |
| 422 | `validation_error`, `unsupported_jurisdiction` | false; correct input |
| 429 | `rate_limited` | true; honor `Retry-After` header |
| 502 | `extraction_invalid_output`, `generation_invalid_output` | true |
| 503 | `model_unavailable`, `validation_unavailable`, `answer_check_unavailable` | true |
| 504 | `extraction_timeout`, `generation_timeout` | true |
| 500 | `internal_error` | false; show failure and request ID |

## Integration and review checklist

- Shrey: implement schemas and mocks from these examples; confirm facts before handing off to retrieval. Common error handling is shared backend work, not a feature-specific format.
- Rachel: implement `POST /research/retrieve`; coordinate category tags, embeddings, relevance gate, source IDs, and snapshot persistence with Noah and Khue.
- Noah: use the retrieval snapshot for generation; return only checked structured citations; store the answer against the snapshot revision. Also build the Purdue GenAI client behind `AiClient` (`generate`, `classify`), which fact extraction and generation both call; planned for the week of October 5.
- Khue: verify tokens on protected routes; resolve citation links to snapshot excerpts; display source metadata, notices, and refresh fallbacks.
- All: confirm Indiana as initial scope, choose Auth.js or Clerk, and agree on snapshot storage. The contract is independent of whether snapshots live in PostgreSQL or the planned content store.
- T-53: demonstrate user fact edits reaching retrieval, jurisdiction filtering, a cited answer, exact excerpt display, no relevant results, unsupported generation, stale retrieval rejection, and another user's query returning 404.

Breaking field/endpoint changes require coordinated edits to the document, fixtures, and affected clients. Optional fields may be added without changing existing meanings. A contract agreement does not mean the endpoints have passed their implementation acceptance tests.
