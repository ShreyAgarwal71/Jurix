# 05 API Contract v0.4 • Jurix

Version: 0.4 — November 10, 2026. Draft for team review (T-162); supersedes v0.3 (October 24). Earlier version notes remain below for context.
Owner: Shrey Agarwal (T-162; original contract T-41). Changes are welcome; update this document and its examples together before changing a shared response shape.

Changed in 0.4: sections 20–30 define Sprint 3 document classification and law lookup, stages and document management, clause questions, corpus currency, citation passages, glossary, answer style, deletion and history controls, feedback, reports, and export. Those sections override conflicting Sprint 1/2 wording below. Existing fields and routes otherwise retain their meanings. All additions are specifications to implement, not claims that this checkout supports them. Examples labelled “extension” show added fields only.

Changed in 0.3: adds matters and five saved-item types (including clauses), notes, uploads and clause explanations, settings and onboarding, Google/LinkedIn identity behavior, urgency and legal aid, explicit cannot-answer outcomes, independent citation checks and reports, shared model-job progress, and stored evaluation results. Existing retrieval benchmark routes remain available. Sections 7–19 define the additions; sections 1–6 remain the research baseline with the explicit changes below. Their original compact JSON examples illustrate baseline fields; complete v0.3 responses also include the additional fields required by sections 13, 15, and 16.

Status: implementation contract, not a claim of shipped functionality. The October 24 checkout contains the original research routes, Clerk authentication/terms, Google UI, and retrieval benchmark. New routes and response fields specified here require implementation and coordinated client/schema updates. Detailed limits, defaults, and route choices not specified by the Sprint 2 plan are concrete v0.3 design decisions for team review.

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

Sprint 2 extends this flow with contract uploads and explanations, matters and notes, settings, onboarding, LinkedIn sign-in alongside existing Google sign-in, urgency notices, and quality reports. Sprint 3 adds scheduled corpus refresh, document rename/delete and matter exports in sections 20–30. Research follow-up conversations and expiring share links remain outside v0.4.

## Shared conventions

- Paths are relative to the FastAPI server origin. JSON names use `snake_case`.
- Unless explicitly marked public, all endpoints below require a Clerk-issued bearer token: `Authorization: Bearer <token>`. The backend validates it and determines the user; requests never choose a `user_id`.
- The backend must enforce ownership of queries, retrievals, and answers. A missing resource or one owned by another user returns the same 404 response. Source endpoints require authentication but expose only public corpus text.
- Resource IDs are opaque strings. Prefixes in examples are illustrative; clients must not parse them.
- A `source_id` names one stored passage: a chunk row of `law.statute_chunks` or `law.case_law_chunks`. Chunk ids are unique across both tables, so one id is enough and there is no separate passage id.
- Dates use `YYYY-MM-DD`; timestamps use RFC 3339 UTC, such as `2026-10-03T18:00:00Z`. Unknown dates are `null`.
- Successful JSON envelopes for research and all new v0.3 routes include `disclaimer`: `Research, not legal advice.` Responses that display cases also include `case_treatment_notice`: `Jurix does not verify whether a cited case has been overruled or superseded.`
- Unknown request fields are rejected. Missing required fields and invalid values return 422. Clients should handle errors by `code`, not by parsing message text.
- Auth integration must enforce acceptance of the current terms before research access; outdated or missing acceptance returns 403 `terms_acceptance_required`. Identity and terms route exceptions and account linking are specified in section 14.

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

`status` is `answered` or `insufficient_support`. For `answered`, return at least one sentence, each with at least one validated citation; all cited IDs must match a hit in this retrieval. Evaluate every citation independently; remove any nonexistent or unsupported citation and retain the sentence only if at least one supporting citation remains. Then apply the independent unsupported-claim check to the complete sentence. If either sentence-level check fails, remove the sentence and record why. See section 16 for the complete report and counting rules. Apply the advice-language guard before returning the answer. If no acceptable sentences remain, return 200 `insufficient_support`, `sentences: []`, `word_count: 0`, and `message: "The retrieved sources did not support an answer that could be validated."`

`validated` means the cited passage exists in the retrieval snapshot, its individual support check passed, and the sentence passed both sentence-level checks; it is not a guarantee of legal accuracy. Validator failure returns 503 `validation_unavailable`, never an apparently validated answer. Malformed generation output gets one retry, then 502 `generation_invalid_output`; exhausted generation timeouts return 504 `generation_timeout`. Use 10 seconds per model attempt initially. Advice-guard failure returns 503 `answer_check_unavailable`.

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
- All: preserve Indiana/federal scope, the implemented Clerk identity integration, and retrieval snapshot storage; agree on v0.3 examples before changing shared shapes. The contract is independent of whether snapshots live in PostgreSQL or the planned content store.
- T-53: demonstrate user fact edits reaching retrieval, jurisdiction filtering, a cited answer, exact excerpt display, no relevant results, unsupported generation, stale retrieval rejection, and another user's query returning 404.

Breaking field/endpoint changes require coordinated edits to the document, fixtures, and affected clients. Optional fields may be added without changing existing meanings. A contract agreement does not mean the endpoints have passed their implementation acceptance tests.


## 7. v0.3 shared rules and endpoint inventory

These rules apply to every addition below. Existing successful synchronous research responses remain HTTP 200; a model operation waiting or running asynchronously may instead return HTTP 202 with the job envelope in section 17. Update affected clients together. A client must not assume every 2xx body is a finished answer.

- Every private resource is checked against the authenticated local account, including nested resources and every referenced query, answer, document, clause, retrieval, and matter. Never accept a caller-supplied owner. Foreign and missing resources have identical 404 bodies. A child ID must belong to the parent in the URL.
- Public legal sources are shareable by ID, but a saved retrieval snapshot remains private. A client cannot attach another account's snapshot to a public source.
- Request objects reject unknown fields; PATCH requires at least one editable field. Omitted PATCH fields stay unchanged. Only fields explicitly marked nullable accept null. Responses may gain optional fields; clients ignore fields they do not use.
- Strings are Unicode; character limits and offsets count Unicode code points, not UTF-8 bytes or JavaScript UTF-16 units. Trim user titles/names before checking their limits. Document content is preserved under section 10 rules.
- IDs in the original API keep their meanings: `query_id` identifies the research request/intake. New matter references use `query_id`, not a second `research_request_id` name.
- New list routes use `limit` (default 50, range 1–100) and an opaque `cursor`. Envelopes contain the named array, `next_cursor` (null at the end), and `disclaimer`. A cursor is bound to its endpoint, owner, ordering and filters; malformed/mismatched cursors return 422 `invalid_cursor`. A cursor is not authorization. Lists are live, not historical snapshots; clients deduplicate IDs during refresh/pagination.
- Stable ordering uses the stated timestamp followed by ID as a tie-breaker. All new timestamps are UTC RFC 3339. Nullable values are returned explicitly as null in canonical resource objects.
- Deletions in this version return 200 JSON `{ "deleted": true, "disclaimer": "Research, not legal advice." }`, rather than an empty 204, keeping the disclaimer convention.
- Missing/foreign resources: `matter_not_found`, `matter_item_not_found`, `note_not_found`, `document_not_found`, `clause_not_found`, `answer_not_found`, `job_not_found`, `evaluation_not_found`, or existing research/source errors. Validation and business errors use the common envelope.
- POST creation is not implicitly retry-safe unless stated otherwise. The UI disables repeated submits; after an uncertain network failure it refreshes the relevant list before offering another creation. Repeated model starts and item additions have explicit deduplication below.

| Method and path | Purpose | Owner |
| --- | --- | --- |
| POST /matters; GET /matters | Create; list matters | Khue |
| GET /matters/{matter_id}; PATCH /matters/{matter_id} | Read; edit a matter | Khue |
| POST /matters/{matter_id}/items; GET /matters/{matter_id}/items | Attach; list saved items | Khue |
| DELETE /matters/{matter_id}/items/{item_id} | Detach a saved item | Khue |
| POST /matters/{matter_id}/notes; GET /matters/{matter_id}/notes | Create; list notes | Khue |
| PATCH /matters/{matter_id}/notes/{note_id}; DELETE same path | Edit; delete a note | Khue |
| POST /documents; GET /documents; GET /documents/{document_id} | Upload/paste; list; read a document | Shrey |
| POST /documents/{document_id}/explain | Start/resume explanations | Noah |
| GET /users/me; PATCH /users/me | Read/update settings | Rachel |
| GET /legal-aid | Read the jurisdiction-filtered directory | Shrey |
| PATCH /intake/{query_id}/urgency | Persist banner dismissal | Shrey |
| GET /intake/{query_id} | Reopen intake, facts and urgency | Shrey |
| POST /intake/{query_id}/broaden | Copy confirmed research into a wider scope | Khue, with intake/retrieval owners |
| GET /answers/{answer_id} | Reopen a stored answer | Noah |
| GET /operations/{job_id} | Poll shared model-operation progress | Noah |
| GET /admin/evaluation; GET /admin/evaluation/{run_id} | List/read stored evaluation runs | Noah |

Frontend browser routes such as `/settings`, `/documents`, and `/admin/evaluation` are separate from these backend routes even when their paths look the same. Rachel consumes the matters/items/notes APIs; the settings backend is included in Rachel's T-75.

## 8. Matters — T-54 to T-58

### Resource and validation

A matter has `matter_id`, `name`, `description`, `jurisdiction`, `status`, `tags`, `query_id`, `document_id`, `created_at`, `updated_at`, and `research_request`. The two origin IDs are nullable and mutually exclusive. `document_id` supports the story's “save document analysis as a matter”; saved items support adding further documents and research afterward.

- `name`: 1–120 trimmed characters. `description`: nullable, at most 2,000 characters; empty trimmed input becomes null.
- `jurisdiction`: `US-IN`, `US-FED`, or null for an unscoped matter. It does not alter the scope of saved research.
- `status`: `open` or `archived`; default `open`.
- `tags`: at most 10 distinct strings, each 1–30 trimmed characters. Duplicates are removed case-insensitively, preserving the first spelling and input order. Default empty array.
- `query_id` or `document_id` may be supplied at creation only and must identify an owned resource. They are immutable origins, not access grants. A research origin must have confirmed facts; otherwise 409 `facts_not_confirmed`.
- Updates to fields, items, notes, or urgency-independent matter contents advance the matter's `updated_at`; simply reading it does not. A no-op PATCH leaves the timestamp unchanged. Concurrent edits use last-write-wins in this version; clients refresh the server response after saving.

### POST /matters → 201

Manual creation requires `name`. With a query origin, omitted `name` is generated deterministically from jurisdiction label, issue category and first confirmed fact, truncated to 120 code points; supplied names override it. With a document origin, omitted `name` uses the document title. Missing jurisdiction defaults to the origin's jurisdiction for research, or null otherwise. Missing description is null; missing tags are empty.

```json
{
  "query_id": "qry_demo_01",
  "description": "Deposit research and correspondence",
  "tags": ["housing"]
}
```

Canonical response (also GET detail and PATCH response):

```json
{
  "matter_id": "mat_demo_01",
  "name": "Indiana + federal law · housing · The landlord kept my $900 security deposit.",
  "description": "Deposit research and correspondence",
  "jurisdiction": "US-IN",
  "status": "open",
  "tags": ["housing"],
  "query_id": "qry_demo_01",
  "document_id": null,
  "research_request": {
    "query_id": "qry_demo_01",
    "jurisdiction": "US-IN",
    "issue_category": "housing",
    "description": "My landlord kept my security deposit after I moved out. I received no explanation.",
    "answer_id": "ans_demo_01"
  },
  "created_at": "2026-10-24T14:00:00Z",
  "updated_at": "2026-10-24T14:00:00Z",
  "disclaimer": "Research, not legal advice."
}
```

`research_request` is null without a research origin; its `answer_id` is null until a stored answer exists. When several answers exist, it points to the newest answer for that query, with status available through GET answer. This origin preview and link are distinct from saved items: creating a research-origin matter does not silently duplicate an answer in its items. Creating a document-origin matter also attaches that document as its first item atomically.

### GET /matters → 200

Returns `{ "matters": [<matter objects>], "next_cursor": null, "disclaimer": "Research, not legal advice." }`. Return all owned matters, open before archived, each group by `updated_at` descending then `matter_id` ascending. Pagination follows that complete ordering. No keyword/tag/status filtering is promised in Sprint 2. Empty array is the normal empty board.

### GET /matters/{matter_id} → 200; PATCH same path → 200

PATCH accepts only `name`, `description`, `jurisdiction`, `status`, `tags`. Example: `{ "status": "archived", "tags": ["housing", "follow-up"] }`. Return the saved canonical resource, not just a success message. Archiving preserves all contents and permits later edits/reopening. Matter deletion is outside this version.

## 9. Saved matter items and notes — T-59 to T-64

### Saved-item reference

Exactly five item types are supported: `answer`, `case`, `statute`, `document`, `clause`. This explicitly includes clauses. `item_id` identifies the saved association; `resource_id` identifies the original. They are never interchangeable.

POST /matters/{matter_id}/items request:

```json
{
  "item_type": "statute",
  "resource_id": "src_demo_01",
  "retrieval_id": "ret_demo_01"
}
```

- For case/statute, `resource_id` is the existing passage `source_id`; the corpus type must match. Optional `retrieval_id` preserves the exact research evidence and must be owned and contain that source. Without it, the item opens the current public source. This does not introduce whole-case IDs or change the existing passage-ID convention.
- For answer, resource ID is `answer_id`; for document, `document_id`; for clause, `clause_id`. These must be owned. The server derives their parent/query/document/retrieval references; reject a supplied `retrieval_id` for these three types with 422.
- A mismatch between a known resource and `item_type` is 422 `item_type_mismatch`; inaccessible/missing resources are 404 without exposing their existence.
- Uniqueness is `(matter_id, item_type, resource_id)`. First add returns 201; a repeat returns 200 and the original saved association unchanged, including its original snapshot choice and `added_at`. A repeated add does not advance matter timestamps. To change a source's snapshot context, remove and re-add it.

Response and entries in GET list:

```json
{
  "item_id": "mit_demo_01",
  "matter_id": "mat_demo_01",
  "item_type": "statute",
  "resource_id": "src_demo_01",
  "title": "Synthetic deposit provision — fixture only",
  "citation": "DEMO SECTION 1",
  "retrieval_id": "ret_demo_01",
  "document_id": null,
  "clause_position": null,
  "available": true,
  "open_target": {
    "kind": "source",
    "resource_id": "src_demo_01",
    "retrieval_id": "ret_demo_01",
    "document_id": null,
    "clause_id": null
  },
  "added_at": "2026-10-24T14:05:00Z",
  "disclaimer": "Research, not legal advice."
}
```

For clauses, `document_id` and `clause_position` are set, title is the heading or `Clause <position>`, and `open_target` has kind `clause`, the document and clause IDs, and resource ID equal to clause ID. For documents/answers use kind `document`/`answer`; unrelated nullable fields are null. The UI maps this typed target to its own routes; the API does not return arbitrary executable frontend URLs. Citation is null when inapplicable. Answer title is derived from its request scope/category, document title from its document.

GET /matters/{matter_id}/items returns `{ "items": [...], "next_cursor": null, "disclaimer": "Research, not legal advice." }`, newest `added_at` first, ID ascending on ties. The UI groups by type. If an original later becomes unavailable, keep a tombstone entry with `available: false`, `open_target: null`, and a safe title `Unavailable item`; never leak another owner's metadata. DELETE association returns the deletion envelope; a repeated delete is 404. Neither delete nor archiving deletes originals.

The “New matter” picker uses POST /matters then POST items. If attachment fails after matter creation, keep the matter, show the attachment error, and retry the attachment using its ID; do not create a second matter.

### Notes

POST /matters/{matter_id}/notes → 201; PATCH /matters/{matter_id}/notes/{note_id} → 200. Both accept `{ "body": "**Called landlord**\n\n- Requested an explanation" }`. Body must contain 1–20,000 code points after checking it is not whitespace-only; preserve the original formatting and line breaks. PATCH replaces the whole body. No owner, timestamps or rendered HTML may be submitted.

```json
{
  "note_id": "note_demo_01",
  "matter_id": "mat_demo_01",
  "body": "**Called landlord**\n\n- Requested an explanation",
  "title": "**Called landlord**",
  "created_at": "2026-10-24T14:10:00Z",
  "updated_at": "2026-10-24T14:10:00Z",
  "disclaimer": "Research, not legal advice."
}
```

`title` is the first nonblank body line, trimmed and capped at 120 code points; it is plain display text, never HTML. Created/updated timestamps are equal initially; a changed body advances updated time, identical content does not. GET /matters/{matter_id}/notes returns `notes`, `next_cursor`, `disclaimer`, ordered by `created_at` descending then ID ascending (editing does not move a note). DELETE uses the standard deletion envelope. Confirmation is a UI action before DELETE, not a second API endpoint.

Store raw Markdown. Preview and display must escape raw HTML and disable unsafe link schemes such as `javascript:` and `data:`; only http/https/mailto links are clickable. Never execute embedded tags, scripts, images, or raw HTML. User-authored private notes may be returned to their owner but must not enter logs/errors.

## 10. Uploads, pasted documents and clauses — T-65 to T-70

### POST /documents → 201

Two content types share this route; each request contains exactly one content input:

1. `multipart/form-data`: required `file` part containing PDF, DOCX or TXT; optional text field `title`.
2. `application/json`: `{ "title": "Apartment lease", "text": "1. Rent\nRent is due monthly.\n\n2. Term\nThe lease lasts one year." }`.

Other content types return 415 `unsupported_media_type`. File titles default to the basename without extension (capped at 120 code points), paste titles to `Pasted document`; supplied titles must be 1–120 trimmed characters. Strip path components from file names and never use a submitted name as a storage path.

- Maximum file size: **20,000,000 bytes** (20 decimal MB), inclusive, measured from the actual file stream, not trusted headers. The UI uses the same number. Oversize: 413 `file_too_large`, details naming `max_bytes: 20000000` in the detail message. Enforce before retaining the entire upload.
- Pasted text: 1–100,000 Unicode code points inclusive and not whitespace-only, measured before line-ending normalization. Over-limit: 422 `paste_too_long`; UI message names the 100,000-character limit. Blank: 422 `empty_document`.
- Accepted file extensions are case-insensitive `.pdf`, `.docx`, `.txt`; check content as well as extension. Mismatched or unsupported content: 415 `unsupported_file_type`, naming all three formats. Browser MIME labels alone are not proof of format.
- TXT uses UTF-8, optionally a UTF-8 BOM. Invalid UTF-8, corrupt/encrypted/unreadable PDF or DOCX: 422 `document_unreadable`. Do not promise OCR. No extracted non-whitespace text: 422 `no_readable_text`, message `No readable text was found in this file`.
- Preserve content and whitespace except removing a leading BOM and converting CRLF/CR to LF. Do not silently truncate extracted text. The 100,000 limit applies to paste, not extracted file text; file extraction must enforce operational time/memory bounds and return `document_unreadable` on failure rather than a partial success. Cap expanded DOCX content at 100 MB to prevent archive expansion; exceeding it returns 422 `document_unreadable` with a safe explanation.
- Extraction and splitting are atomic: on refusal/failure, do not publish a document, retain a partial clause list, or create a matter. Uploaded file bytes are transient and discarded after extraction; original-file download is not promised by this version.

Response (and GET detail shape):

```json
{
  "document_id": "doc_demo_01",
  "title": "Apartment lease",
  "kind": "paste",
  "format": "text",
  "file_name": null,
  "size_bytes": null,
  "character_count": 63,
  "text": "1. Rent\nRent is due monthly.\n\n2. Term\nThe lease lasts one year.",
  "status": "ready",
  "clause_count": 2,
  "clauses": [
    {
      "clause_id": "cl_demo_01",
      "position": 1,
      "heading": "1. Rent",
      "text": "1. Rent\nRent is due monthly.\n\n",
      "start_char": 0,
      "end_char": 30,
      "explanation": null
    },
    {
      "clause_id": "cl_demo_02",
      "position": 2,
      "heading": "2. Term",
      "text": "2. Term\nThe lease lasts one year.",
      "start_char": 30,
      "end_char": 63,
      "explanation": null
    }
  ],
  "explanation_progress": {
    "status": "not_started",
    "explained": 0,
    "total": 2,
    "job_id": null
  },
  "created_at": "2026-10-24T15:00:00Z",
  "updated_at": "2026-10-24T15:00:00Z",
  "disclaimer": "Research, not legal advice."
}
```

For upload: `kind: "upload"`, format `pdf`/`docx`/`txt`, sanitized file name, actual integer `size_bytes`; paste has `format: "text"` and null file metadata. Character count is the normalized stored text's code-point length. Document `status` is `ready` after extraction/splitting and is independent of explanation status.

### GET /documents and GET /documents/{document_id}

List returns `documents`, `next_cursor`, `disclaimer`, newest `created_at` first then ID ascending. List objects contain all document fields except `text` and `clauses`; do not send all private contract text merely to render a list. Detail returns the canonical object above including the full stored text and all clauses. No rename/delete endpoint is added in this sprint.

### Clause invariants

- Detect numbering/heading patterns such as `1.`, `1.1`, `(a)`, `ARTICLE`, and `Section`; fall back to nonblank paragraphs when no reliable headings exist. A single nonblank paragraph is clause 1. The parser may evolve for newly uploaded documents, but reopening an existing document never reparses or renumbers it.
- Clauses form a nonoverlapping partition of the entire normalized text. `start_char` is inclusive, `end_char` exclusive; first starts at zero, adjacent ranges touch, final end equals character count. `clause.text` equals that exact slice. Attach preamble to the first clause and separators/trailing whitespace to the preceding clause so no content disappears.
- Positions are consecutive integers starting at 1; headings are nullable and part of the clause text. IDs and offsets remain stable. JavaScript clients must convert code-point offsets before applying UTF-16 selection APIs.
- Long clauses remain complete in the API. The frontend collapses those longer than 1,500 characters and implements Full text, scrolling/highlighting, and Show more. These presentation choices need no extra endpoint.

## 11. Clause explanations — T-71 to T-74

POST /documents/{document_id}/explain has no body. It returns 202 with the section 17 job envelope for a new or active operation. If every clause already has an accepted explanation, return 200 with the full document detail and make no model calls. Repeating while active returns the same job. After failure, repeating starts a new job for only missing explanations. The server rejects inaccessible documents before enqueueing.

- Batch at most 10 unexplained clauses per model request, keyed by stable clause position. Require exactly the requested clause keys and validate every result.
- Explanations use plain language, third person, no advice phrasing, and at most 60 whitespace-separated words. No silent truncation: reject/retry an invalid result once; after the second failed attempt mark that batch failed. Apply the advice guard to every explanation and publish only accepted results.
- Persist each valid completed batch atomically before advancing counts. A failing batch leaves all previously persisted explanations intact and stops the job; retry/continue skips them. A failed/flagged batch produces no apparently checked explanation. Model-output validation and guard failures use `explanation_invalid_output` and `explanation_check_failed`; transient guard unavailability uses `answer_check_unavailable`.
- Each clause's `explanation` is null or `{ "text": "Rent must be paid each month.", "word_count": 6, "advice_check": "not_flagged", "created_at": "2026-10-24T15:05:00Z" }`. No model-produced HTML is rendered. The UI supplies the label `Plain-language explanation (AI-written)` and word count.
- `explanation_progress.status` is `not_started`, `queued`, `running`, `completed`, or `failed`; `explained` always equals the number of stored accepted explanations, total equals clause count, and job ID identifies the most recent job or null before any start. Failure may coexist with some explained clauses.
- Poll GET operation for waiting/running/failure state, and refresh document detail for completed explanations. Reloading document detail shows saved explanations immediately. On failure, remaining clauses show `Not explained yet` and the action `Continue explaining`.
- Every document page displays the research disclaimer. Explanations do not claim legal correctness, source validation, risk-category tagging, or relevant-case retrieval; those are separate backlog work.

## 12. Settings and walkthrough — T-75 to T-81

GET /users/me → 200:

```json
{
  "email": "shrey@example.com",
  "display_name": "Shrey",
  "default_jurisdiction": "US-IN",
  "theme": "system",
  "walkthrough_seen": false,
  "disclaimer": "Research, not legal advice."
}
```

`email` is supplied by verified identity and is **read-only on this settings endpoint**, matching T-76. This contract adds no email-change flow. Existing `/auth/me` retains its existing `id`, `clerk_user_id`, `email`, `role` response for compatibility and is not renamed. Both routes require a signed-in user who accepted the current terms: 401 `authentication_required` without a valid sign-in, 403 `terms_acceptance_required` before acceptance.

PATCH /users/me accepts any subset of `display_name`, `default_jurisdiction`, `theme`, `walkthrough_seen` and returns the complete saved settings; fields left out keep their saved values. Unlike the section 7 PATCH rule, an empty body is accepted and changes nothing. Display name is 1–80 code points after trimming; default jurisdiction is `US-IN` or `US-FED`, and null clears it; theme is `light`, `dark` or `system`; walkthrough flag is a boolean. Null is rejected for display name, theme and walkthrough flag. Email, role, user ID, and provider IDs are rejected as unknown fields. Every refusal is 422 `validation_error` naming the field in `details`, and nothing is saved.

Defaults for new and migrated users: display name null (the home page shows no greeting until one is saved), default jurisdiction null (the research form preselects nothing, as in Sprint 1), theme `system`, walkthrough false. A display name that was saved can be changed but not cleared. Settings changes do not change prior research scope or matter metadata. Research UI preselects the default for new requests, but POST intake still requires an explicit jurisdiction. Theme persists per account and is loaded on a new browser/device; `system` follows the device's light or dark setting.

Skip or finishing the tour PATCHes `walkthrough_seen: true`. “Show the tour again” opens it locally even when true; closing it keeps true. First-login state is account-wide. Example queries and empty-state copy are frontend assets, with no model call or endpoint needed until the user submits.

## 13. Urgency detection, dismissal, and legal aid — T-92 to T-95

Add the following `urgency` object to extraction responses, stored intake reads (section 15), and generated/stored answer responses, including cannot-answer outcomes:

```json
{
  "flags": [
    {
      "kind": "deadline",
      "evidence": "I have until October 30 to respond",
      "detected_by": "model"
    }
  ],
  "dismissed": false
}
```

Kinds are `deadline`, `court_date`, `eviction_notice`; evidence must be an exact nonempty substring of the original description, never an inferred event/date. `detected_by` is `model` or `phrase_fallback`. Deduplicate equal kind/evidence pairs; sort by evidence position then kind. No urgency means `flags: []`. A phrase fallback runs even if the model fails to flag a matching phrase; it does not invent evidence. Detection does not determine legal deadlines or calculate time remaining. Vague extraction may still return flags.

PATCH /intake/{query_id}/urgency accepts exactly `{ "dismissed": true }` or false and returns `{ "query_id": "qry_demo_01", "urgency": <object>, "disclaimer": "Research, not legal advice." }`. Dismissal persists account-side for that request, so facts and answer views agree; it does not delete flags. A new request, including a broadened request, starts undismissed. Re-extraction preserves dismissal for the same request.

GET /legal-aid?jurisdiction=US-IN → 200:

```json
{
  "jurisdiction": "US-IN",
  "organizations": [
    {
      "organization_id": "aid_fixture_01",
      "name": "Synthetic legal-aid organization — fixture only",
      "jurisdiction": "US-IN",
      "phone": "FIXTURE — not a real phone number",
      "website": "https://example.com/legal-aid-fixture",
      "notes": "Fixture only; replace with publicly verified directory data."
    }
  ],
  "disclaimer": "Research, not legal advice."
}
```

Jurisdiction is required and uses the two supported codes; unsupported values return 422. US-IN returns Indiana entries, US-FED national entries. Return the full small directory ordered by name then ID, not paginated. Phone and notes may be null; website must be http/https. Seed real names/contact details only after checking their public sites; the fixture above is deliberately non-contactable. Empty directory is a valid array; still show the urgency recommendation without fabricating contacts.

The frontend shows the banner when flags are nonempty and dismissal false, naming the applicable reasons, recommending licensed counsel, and loading the matching legal-aid directory. Nonurgent deposit-demo text produces no banner. Directory failure must not hide the urgency reason; show a retry for contacts.

## 14. Accounts, Google and LinkedIn — T-82 to T-84

Google sign-in already exists. Preserve Google and add LinkedIn alongside email/password using the existing Clerk integration. There is no new Jurix password store, OAuth token endpoint, or backend endpoint accepting an email as proof of identity.

- Clerk owns the provider redirect/callback, token issuance and provider-verified email. Both sign-in and sign-up pages offer Google and LinkedIn. Callback success establishes the Clerk session, then uses the existing terms/account synchronization flow.
- A matching verified email must resolve to the existing local Jurix account, preserving its ID, terms acceptance, queries, answers, documents, matters and settings. Prefer provider-managed linking to the existing Clerk identity. If linking produces a different provider subject, the backend must explicitly reconcile it through a verified linking flow; the current duplicate-email rejection is not sufficient to meet this requirement.
- Never link using a client-submitted email, an unverified provider email, or an unverified token claim. Where the provider requires existing-account authentication to link, complete that challenge; do not bypass it with a database email-only reassignment. If identity cannot be verified/linked safely, leave data unchanged and return 409 `account_link_required`, with the UI prompting sign-in to the existing account to finish linking.
- A new identity goes to terms before research. Linked accounts with current acceptance go home; stale acceptance returns to terms. Cancellation/failure leaves the attempted session signed out and displays a provider-specific retry message. Do not log OAuth codes/tokens or provider debug payloads. Signing out clears the session; protected routes then return 401.

Existing route semantics to preserve:

| Route | Access | Behavior |
| --- | --- | --- |
| GET /terms/current | Public | Current `version`, `content`, `disclaimer` |
| GET /terms/status | Verified Clerk identity; no prior acceptance required | `version`, `accepted`, `disclaimer` |
| POST /terms/accept | Verified Clerk identity; no prior acceptance required | Body `{ "version": "<current>" }`; returns version, accepted true, accepted_at, disclaimer; stale version is 409 `terms_version_changed` |
| GET /auth/me | Signed in and current terms accepted | Existing local identity response, unchanged |
| GET /auth/admin/users | Current terms and admin | Existing admin-only user listing, unchanged; not a source of user IDs for client mutations |

All other new user routes require current terms. Admin evaluation requires admin as well. Missing valid identity is 401; missing current acceptance is 403 `terms_acceptance_required`; insufficient role is 403 `admin_required`. Provider/configuration failure is 503 `authentication_unavailable`.

## 15. Research persistence, cannot-answer responses and broadening — T-96 to T-98

### Read-back endpoints

GET /intake/{query_id} → 200 is added so facts/research can reopen on another device. Return the original intake fields plus `facts_status` (`not_extracted`, `ready_for_review`, `needs_detail`, `confirmed`), `facts_revision` (0 before confirmation), `facts`, `clarifying_questions`, `urgency`, `created_at`, `updated_at`, and disclaimer. No current extraction means empty arrays and empty urgency flags. This is an owned-resource route.

GET /answers/{answer_id} → 200 returns the saved final generation response including `cannot_answer`, `validation_report`, `urgency`, and notices. It never regenerates, reruns checks, or silently substitutes a newer answer. Urgency dismissal reflects current request state; the saved answer content/report remain immutable.

GET /research/queries already exists. Preserve `queries` and the existing per-query fields (`query_id`, jurisdiction, issue_category, description, created_at); add `latest_retrieval_id`, `latest_answer_id` (nullable), `answer_status` (`not_requested`, `pending`, `answered`, `no_answer`, `failed`), and nullable `cannot_answer`. Keep confirmed queries only, newest first. Preserve the existing unpaginated envelope on this legacy route in v0.3. `no_answer` is reserved for the expected outcomes below; technical failures are `failed`, not legal insufficiency. Latest means newest operation/retrieval by created time then ID. An old answer remains accessible by ID even when a later attempt has a different outcome.

### Expected empty outcomes remain HTTP 200

Keep retrieval `status: "no_relevant_results"` and generation `status: "insufficient_support"` for compatibility. Add `cannot_answer: null` on successful results/answers, or the object below on an expected refusal. Keep legacy `message` fields too. Do not represent insufficient evidence as a provider error or show an unvalidated partial answer.

```json
{
  "code": "no_relevant_sources",
  "reason": "No source in the selected scope passed the relevance gate.",
  "message": "Jurix cannot answer this from federal law alone",
  "actions": ["broaden_scope", "edit_details"],
  "suggested_jurisdiction": "US-IN"
}
```

| Condition | Code | Message | Actions / suggested jurisdiction |
| --- | --- | --- | --- |
| Federal-only retrieval has no relevant source | `no_relevant_sources` | `Jurix cannot answer this from federal law alone` | broaden_scope, edit_details / US-IN |
| Indiana + federal retrieval has no relevant source | `no_relevant_sources` | `Jurix found no relevant law for this description` | edit_details / null |
| Sources exist but no validated sentence remains | `no_supported_answer` | `The retrieved sources did not support an answer that could be validated.` | edit_details / null |

For insufficient support, `sentences` is empty, word count zero; include `available_sources` as the retrieval hit array so sources remain viewable, and include the validation report. On answered responses `available_sources` may be empty because citations and stored retrieval already supply evidence. Do not display removed sentences as an answer; the expandable check report may show them clearly labeled rejected.

### POST /intake/{query_id}/broaden → 201

No body. Allowed only for an owned, confirmed US-FED query whose most recent retrieval has no relevant results; otherwise 409 `cannot_broaden_request`. Creates a new US-IN query with the same description, category and confirmed fact texts; assigns new fact IDs, revision 1, `facts_status: "confirmed"`, `broadened_from_query_id` set to the original. Copy urgency evidence, reset dismissal, and preserve the original untouched. Return the new intake read-back shape including `broadened_from_query_id` (null for ordinary intakes).

Broadening does not itself call retrieval/generation. The frontend immediately sends POST /research/retrieve with the returned query ID and opens its results; this explicitly implements “creates and searches” without hiding two operations in one ambiguous response. During that transition prevent duplicate clicks. Repeated deliberate broadening may create another request; it is not deduplicated across separate user actions.

## 16. Two-check citation validation and visible report — T-85 to T-88

Extend successful/insufficient-support generation and stored-answer envelopes with `validation_version: "two_check_v1"`, `validation_report`, `advice_check: "not_flagged"` for a published answer (null if none), and per-citation `support_check: "passed"`, `independent_check: "passed"`. Preserve `validated`, `citation`, and `title` already used by the implemented citation schema. Do not label historical one-check answers as having passed two checks: legacy responses return `validation_version: "legacy"`, null report, and null new check fields; existing validated flags retain their original meaning for those responses. Report counts and expanded UI are unavailable for legacy answers until an explicit new run; do not invent them.

Pipeline:

1. Resolve citations only against the owned retrieval snapshot. Independently check each candidate citation against its exact passage and sentence. Drop unknown or unsupported citations; report each removal. A supported citation cannot carry an unrelated padding citation.
2. If no supporting citation remains, reject the sentence. Otherwise apply the first sentence-level support judgment and a second independent unsupported-claim prompt that asks which parts are unstated by the surviving cited passages. Reject if either sentence check fails. “Independent” means a separate judgment/prompt, not a promise of a separate model vendor.
3. Apply the advice-language guard and whole-sentence 200-word cap. Every candidate sentence receives one final kept/removed disposition, including those removed by guard or cap. Do not expose chain-of-thought/provider diagnostics as reasons.
4. Assign stable answer-local sentence IDs and number surviving source citations in order of first appearance; renumber after removals. Counts describe the final visible answer, not intermediate checks.

```json
{
  "candidate_sentence_count": 3,
  "kept_sentence_count": 2,
  "removed_sentence_count": 1,
  "removed_citation_count": 1,
  "removed_sentences": [
    {
      "sentence_id": "sent_demo_03",
      "text": "Synthetic rejected claim — fixture only.",
      "reasons": [
        {
          "code": "independent_check_failed",
          "source_id": "src_demo_01",
          "message": "The cited passage does not state part of this claim."
        }
      ]
    }
  ],
  "removed_citations": [
    {
      "sentence_id": "sent_demo_02",
      "source_id": "src_demo_02",
      "original_citation_number": 2,
      "code": "citation_not_supported",
      "message": "This source does not support the cited sentence."
    }
  ]
}
```

Allowed sentence reason codes: `no_citation`, `source_not_in_results`, `no_supported_citation`, `support_check_failed`, `independent_check_failed`, `advice_check_flagged`, `word_limit_exceeded`. Reason entries have nullable source ID. Allowed removed-citation codes: `source_not_in_results`, `citation_not_supported`; original citation number is nullable if the draft supplied none. Deduplicate duplicate source references within a sentence before checking; count unique rejected `(sentence_id, source_id)` attachments. Count only failed citations, not valid citations that disappear because their whole sentence was removed.

Invariants: candidate = kept + removed; kept equals returned sentence array length; removed count equals removed-sentence entries; removed-citation count equals citation-removal entries. A sentence removed for several reasons still counts once. Missing report/check infrastructure returns `validation_unavailable`, never success with fake passes. Historical answer reports are immutable. User-visible report text is stored private research content, never error/log content.

A source cited by several sentences must pass for each retained attachment. The UI may label it `Checked by two independent checks: supports the cited sentence` only when those checks actually passed. `validated` remains a bounded support-check result, not legal certainty.

## 17. Shared model pacing and operation jobs — T-100

All application GenAI calls (extraction, generation, both citation checks, explanations, and model-based evaluations) share one scheduler per provider key across workers. Count retries and validation calls as actual calls. Do not implement independent per-route 20-call budgets. Start no more than 20 calls in any rolling 60-second interval; also honor provider retry delays. A shortage of available budget queues work rather than returning 503 solely for pacing.

POST extraction/generation may complete synchronously with their existing 200 shapes. If queued or not completed within 10 seconds, return 202 and the job envelope. Explanation starts use 202 as specified above. Include `Location: /operations/<job_id>` and `Retry-After: 2`. Model per-attempt timeouts remain 10 seconds where specified; queue wait is not counted as a model timeout.

```json
{
  "job_id": "job_demo_01",
  "operation": "explain_document",
  "resource_id": "doc_demo_01",
  "status": "queued",
  "wait_seconds": 12,
  "progress": { "completed": 0, "total": 2, "unit": "clauses" },
  "result": null,
  "error": null,
  "created_at": "2026-10-24T15:01:00Z",
  "updated_at": "2026-10-24T15:01:00Z",
  "disclaimer": "Research, not legal advice."
}
```

GET /operations/{job_id} → 200 returns this envelope. Status is `queued`, `running`, `completed`, `failed`. Operation is `extract_facts`, `generate_answer`, `explain_document`, or `evaluation`. Resource ID identifies query, retrieval, document, or run respectively. Evaluation jobs are admin-only as well as owner-checked; ordinary users cannot poll them.

- Wait is an estimated nonnegative integer of seconds until the next provider call, zero while actively executing or terminal. Recompute during polling; it is not a guarantee. UI says `Waiting for the shared AI service — about 12 seconds` and continues polling.
- Progress is null where there is no meaningful count, otherwise completed/total and unit (`clauses` or `cases`). Explanation completed counts already stored clauses, including those finished on earlier jobs.
- On completed extraction/generation, result is `{ "kind": "extraction", "data": <extraction response> }` or `{ "kind": "answer", "data": <generation response> }`. Explanation result is `{ "kind": "document", "document_id": "doc_demo_01" }`; evaluation result is `{ "kind": "evaluation", "run_id": "eval_demo_01" }`. Fetch referenced resources to display saved results. Active/failed result is null.
- Failed job `error` is the same safe `{code, message, retryable, details}` object used in the common error envelope; all nonfailed jobs have null error. Polling an owned failed job is still HTTP 200 because reading job state succeeded; creating/reading an invalid job uses ordinary HTTP errors.
- At most one active job per `(owner, operation, resource, facts_revision where applicable)`. Repeat starts return the same job. Completed generation for a retrieval returns its stored answer as the current implementation does. Re-extraction after confirmation remains 409. Changing facts while old work is active prevents a stale answer from being published; job fails with `stale_retrieval`.
- Jobs survive page navigation and process restarts through persisted queue/state. Worker interruption fails or resumes the job without silently marking incomplete work successful; explanation progress is recovered from persisted clauses. Queued work is not canceled merely by closing a tab. Cancellation is outside this sprint.
- Retain readable terminal job metadata for at least seven days; retained final answers/documents remain accessible independently afterward. A provider outage still returns/fails with `model_unavailable`; pacing is not an outage. Existing application-abuse rate limits may still use 429 with Retry-After.

## 18. Existing retrieval benchmark and new stored evaluations — T-89 to T-91

### Preserve the existing benchmark

These admin-only routes already exist and remain unchanged:

- GET /admin/retrieval-benchmark returns `questions`, each with `id`, `question`, `jurisdiction`, `expected` (nonempty citation array), `related` (array), plus disclaimer.
- GET /admin/retrieval-benchmark/run performs the existing read-only retrieval benchmark and returns `results`, `passed_count`, `total`, `required`, `top_n`, `passed`, `ran_at`, `seconds`, disclaimer. Each result contains `id`, `question`, jurisdiction, expected, related, nullable `found_rank`, nullable `found_citation`, boolean `passed`, and `top_citations`.
- Existing scoring: top 5, ten questions, pass at 8/10. Accepted sources include expected and curated related citations, preserving current benchmark behavior. No matching source means rank/citation null; display “not found.”

This quick benchmark is distinct from stored full-pipeline evaluations. Its existing page may show a last-evaluation link, but is not renamed or replaced.

### Evaluation producer

`python -m app.eval` is the operator command, not a public API route. It runs the ten retrieval questions and eight answer cases through the shared pipeline, stores a private admin-readable run and a dated Markdown report containing the exact git commit, and exits nonzero for a failed run or quality-gate failure. Keep credentials, private production user content, and raw provider diagnostics out of the report; use curated evaluation fixtures. Reports contain the evaluated answer text and check decisions, not hidden model reasoning.

The plan requests sample-contract evaluation too. Include the lease and terms-of-service explanation fixtures as an additional `contract_cases` section: per-contract clause coverage, at-most-60-word counts, advice-check results, and errors. Retrieval/answer score denominators remain 10 and 8; contract outcomes are reported separately. The command uses the same scheduler and guards as user operations and must not bypass them.

Write a `running` run before work, and terminal `completed` or `failed` state on finish. No half-written run may appear complete. Missing/failed cases stay in the report with safe errors and count as failures in fixed-denominator aggregates; unknown numeric metrics remain null, not fabricated zeros.

### GET /admin/evaluation → 200

Returns `runs`, `next_cursor`, `current_commit` (full hash or null), disclaimer. Order by created time descending then run ID. Each summary includes:

```json
{
  "run_id": "eval_demo_01",
  "status": "completed",
  "created_at": "2026-10-24T17:00:00Z",
  "completed_at": "2026-10-24T17:03:00Z",
  "git_commit": "0123456789abcdef0123456789abcdef01234567",
  "working_tree_dirty": false,
  "suite_version": "sprint2_v1",
  "retrieval": { "passed": 8, "total": 10, "required": 8, "top_n": 5, "result": "pass" },
  "answers": {
    "total": 8,
    "all_sentences_cited": 8,
    "within_200_words": 8,
    "advice_not_flagged": 8,
    "readability_formula": "Flesch-Kincaid",
    "average_grade": 9.2,
    "readability_measured_cases": 8,
    "readability_target": { "min": 8, "max": 10 },
    "readability_status": "within_target"
  },
  "contracts": { "passed": 2, "total": 2 },
  "freshness": { "status": "up_to_date", "commits_behind": 0 }
}
```

Run status is `running`, `completed`, `failed`. Aggregates may be null before available. Failed run has a safe error object in detail; completed with low quality scores remains completed, with failing metric results. Empty/insufficient-support answer cases do not vacuously pass “every sentence cited,” readability, or advice checks; mark them failed. Readability is null for empty/unmeasurable text and excluded from the average with measured-case count shown.

Freshness statuses: `up_to_date`, `behind`, `different_history`, `dirty`, `unknown`. Only compute commits behind when the evaluated commit is a verified ancestor of the running commit and both are known; otherwise null. Dirty evaluated/running trees cannot claim an exact commit match. Show “Evaluated at <commit>; the app now runs <commit>, n commits later” only for a known ancestor; show an explicit unknown/different state otherwise. The backend derives git metadata; clients never supply it.

### GET /admin/evaluation/{run_id} → 200

Returns `run` (summary), `retrieval_cases`, `answer_cases`, `contract_cases`, `comparison`, nullable `error`, and disclaimer.

- Retrieval cases use the existing benchmark result shape, one entry per question, with expected sources, found rank/citation, top citations and pass/fail.
- Answer cases contain `case_id`, `label`, `status` (`passed`, `failed`), nullable `error`, nullable full `answer` (the stored generation response including sentence/citation data and validation report), `word_count`, `every_sentence_cited`, `within_200_words`, `advice_check` (`not_flagged`, `flagged`, `unavailable`), `readability` (`formula: "Flesch-Kincaid"`, nullable `grade`, `status`), and `answer_text`. Answer text is the exact evaluated retained sentence text joined with spaces; no later regeneration. Removed texts/reasons come from its validation report. An evaluated answer can be opened inline from this admin run without granting access to a fixture user's normal private answer endpoint.
- Contract cases contain `case_id`, `label`, `status`, nullable `error`, `total_clauses`, `explained_clauses`, `within_60_words`, `advice_not_flagged`, and `clauses` entries with position, text, nullable explanation text, nullable word count, and advice-check status. Overall contract pass requires full coverage, all explanations within cap, and every advice check unflagged.
- Case failures have null unavailable metrics and safe errors; booleans are false for unmet gates. Readability status is `within_target`, `above_target`, `below_target`, or `unavailable`; the formula and target are visible. Grades below 8 are reported honestly as below target, not mislabeled above target.
- `comparison` is null if no comparable previous completed run exists. Otherwise it contains `previous_run_id` and `metrics`: each `{ "name": "retrieval_passed", "previous": 9, "current": 8, "direction": "dropped", "regression": true }`. Compare retrieval passed, all-sentences-cited count, within-word-limit count, advice-not-flagged count, contract pass count, and average readability. Count metrics improve when larger; readability improves when its distance to the target interval [8,10] decreases (two grades within target are unchanged). Unavailable metrics use direction `unavailable`, regression false. Never compare incompatible suite versions as equivalent; expose no comparison and `comparison_reason: "suite_changed"` instead.

Both new evaluation routes require current terms and admin. Never accept arbitrary file paths for report access or expose a local filesystem report path to the browser. The API supplies stored report content; Markdown files are operator artifacts, not public downloads.

CI is repository configuration, not a new HTTP endpoint: run ruff check, ruff format check, pytest excluding database-marked tests, vitest, TypeScript checking, and ESLint as separate steps on pull requests and main. Require the agreed check before merging. Live paid/provider evaluations run by the explicit command rather than being silently triggered on every page load or ordinary pull request; fixture-based evaluation tests run in CI.

## 19. Expanded error catalogue, examples and integration acceptance

The original common envelope remains mandatory, including framework, upload-limit, authentication, and job-start errors. `details` always contains `{field, message}` objects; use messages for numeric limits rather than silently introducing a different details schema. `request_id` is included on failed HTTP responses. A failed job embeds only the safe error object; the polling request itself succeeded.

| HTTP | Additional codes | Retryability / action |
| --- | --- | --- |
| 400 | `email_claim_required` | false; complete verified provider identity |
| 403 | `admin_required` | false; admin access required |
| 404 | New owned-resource not-found codes in section 7 | false; no existence/owner disclosure |
| 409 | `terms_version_changed`, `account_link_required`, `cannot_broaden_request`, existing `email_already_registered` during migration | false; refresh terms/link account/change workflow; successful linking must supersede duplicate-account rejection |
| 413 | `file_too_large` | false; choose a file no larger than 20 MB |
| 415 | `unsupported_media_type`, `unsupported_file_type` | false; use accepted request/file format |
| 422 | `empty_document`, `paste_too_long`, `document_unreadable`, `no_readable_text`, `item_type_mismatch`, `invalid_cursor`, existing validation codes | false; correct input |
| 502 | `explanation_invalid_output` | true; continue/retry after failure |
| 503 | `authentication_unavailable`, `answer_check_unavailable`, `model_unavailable`, `validation_unavailable` | true; preserve finished clauses and retry later |
| 504 | `explanation_timeout`, existing model timeouts | true; continue/retry |

`explanation_check_failed` is a terminal job error with retryable false for the same rejected output; a deliberate new explanation attempt can generate different text. No citation/answer check failure may be represented as a pass. Expected no-relevant/no-supported outcomes are 200 and do not use this table.

Example oversized upload:

```json
{
  "error": {
    "code": "file_too_large",
    "message": "Upload failed: file over 20 MB. Try a smaller file.",
    "retryable": false,
    "details": [{ "field": "file", "message": "Maximum file size is 20000000 bytes (20 MB)." }]
  },
  "request_id": "req_demo_02",
  "disclaimer": "Research, not legal advice."
}
```

### Cross-team completion checklist

1. Khue/Rachel: create manual and research-origin matters, archive/reopen, preserve original request links, attach all five item types, repeat an add without duplicates, remove without deleting originals, and reject every cross-owner/nested-ID access.
2. Khue/Rachel: create/edit/delete multiple Markdown notes, preserve creation ordering, show confirmations in the UI, and demonstrate escaped HTML/unsafe-link handling in preview and saved display.
3. Shrey: verify all three file formats and paste, exact byte/code-point limits, unreadable/scanned inputs, normalized offsets through Unicode text, full clause coverage, stable reopen, and private document lists.
4. Noah/Shrey: prove explanations on the lease and terms-of-service fixtures, batch at most 10, enforce 60 words and advice checks, preserve completed batches on failure, resume without duplicate calls, and show shared-queue seconds/progress after navigation.
5. Rachel: persist settings across sign-ins, preserve read-only verified email, apply defaults only to new requests, save skip/finish once per account, and replay the walkthrough from Settings.
6. Khue: preserve Google, complete LinkedIn and verified existing-account linking, retain the same local account/data/terms, test cancellation and sign-out, and remove provider debug logging.
7. Shrey/Khue/Noah: show urgency on facts and answers, synchronize per-request dismissal, return jurisdiction-correct legal-aid entries, demonstrate both no-answer branches, and broaden federal scope without changing the original request.
8. Noah: remove padding citations without losing a still-supported sentence, reject a sentence failing only the independent check, make report counts exactly match visible/rejected content, preserve honest legacy labels, and reopen immutable saved answers.
9. Noah: retain the existing quick retrieval benchmark; store full evaluation runs with fixed denominators, contract fixtures, exact commit/dirty metadata, case-level evidence and errors, honest readability/comparison/freshness, and admin-only access. Validate CI with fixtures.
10. All: update schemas, examples, mocks and affected clients together. Document-only agreement does not make these interfaces implemented. Shrey owns this contract; each service owner owns matching behavior and reports deviations before integration. Test the agreed paths and both 200/202 research outcomes before the November 5 rehearsal.


### PDF layout and hierarchy extension — October 31, 2026

New PDF uploads construct canonical extracted text and per-line source geometry together. Text offsets remain Unicode code points; stored clause slices must cover that canonical string exactly. Geometry is internal extraction metadata and is not included in document summaries. Existing documents retain their original text, IDs, offsets and parsing results; no GET request reparses them. OCR remains unsupported.

Clause objects additionally expose `heading_path` (array of parent headings followed by the current heading), `section_position` (nullable one-based section identifier within this document), and `is_continuation` (boolean). A long section may produce multiple numbered reading blocks sharing the same section position and heading path; subsequent blocks have continuation true. This avoids presenting a size-based split as a new original legal clause. Legacy/unstructured results default to an empty heading path, null section position and continuation false. A parent heading with no separate body is included with its first child's text, while remaining in that child's heading path. These fields describe detected structure, not legal certainty.


## 20. v0.4 rules, ownership and endpoint inventory — T-162

Sections 20–30 are the Sprint 3 implementation agreement proposed for review. Route choices, field names, pagination limits, retry bookkeeping, scope-change behavior and failure recovery specified beyond the sprint plan are proposed design decisions. They require coordinated schemas, fixtures and client changes. The older dated implementation-status note describes v0.3, not current readiness.

Preserve authentication, current-terms checks, owner-only resource access (404 for missing or another user's resource), the common error envelope, UTC timestamps, Unicode code-point string limits, and shared model pacing. Admin routes additionally require admin; ordinary users get 403 `admin_required`. Successful JSON envelopes retain the disclaimer and applicable case-treatment notice. DELETE routes specified as 204 have no body. Frontend paths are not API routes.

| Owner | API additions or changes | Tasks |
| --- | --- | --- |
| Shrey | POST /documents/{id}/classify; document reads with progress and saved risks/law; PATCH and DELETE /documents/{id}; error catalogue | T-115–126, T-159–161 |
| Noah | POST and GET /documents/{id}/clauses/{clause_id}/questions; currency and passage fields; GET /glossary; answer style and evaluation extensions | T-127–142 |
| Khue | Settings, account deletion, research history, POST /feedback, problem reports and their admin routes | T-143–158 |
| Rachel | Shared shell and accessible controls; frontend /matters/{id}/export; citation copy | T-103–114 |

All model features use section 17's scheduler, including classification, clause answers, Simple generation and their checks. Retrieval alone makes no extra generation call. An accepted queued request returns 202 with the existing job envelope, Location and Retry-After headers. Extend operation names with `classify_document` and `answer_clause_question`; completed results are respectively `{ "kind": "document", "document_id": "doc_demo_01" }` and `{ "kind": "clause_question", "document_id": "doc_demo_01", "clause_id": "cl_demo_01", "question_id": "cq_demo_01" }`. Question jobs use question ID as resource ID; classification jobs use document ID.

New paginated lists use `limit` (default 20, range 1–100) and opaque `cursor`, returning their named array and `next_cursor` (null at end). Invalid/cross-owner cursors return 422 `invalid_cursor`. Sort newest timestamp first, then ID ascending unless explicitly stated otherwise; clients treat cursors as opaque. This changes the previously unpaginated /research/queries route and requires updating its picker and history clients together. Admin feedback is explicitly the latest 50 rather than this general pagination rule.

## 21. Risk classification and related law — T-115–121

### Start or resume classification

`POST /documents/{document_id}/classify` accepts exactly:

```json
{ "jurisdiction": "US-IN" }
```

Jurisdiction is required (`US-IN` includes Indiana and federal; `US-FED` includes federal only). The UI preselects the saved Settings default, if any. Classify at most ten clauses per call, keyed by stable clause position. Allowed categories are `mandatory_arbitration`, `auto_renewal`, `unilateral_amendment`, `liability_waiver`, `non_compete`; model output may also be `none`. Proposed single-category rule: choose the strongest matching category when several apply; this sprint does not return multiple risk rows for one clause. Prove this choice and prompt against hand-labelled lease and terms-of-service fixtures, reporting misses and false labels.

Each flagged result has a reason of 1–25 whitespace-separated words that contains an exact quoted substring from the clause. Validate clause keys, category, length and quote membership; permit one corrective retry, then fail the batch with `classification_invalid_output`. Never publish raw model HTML or treat a label as an enforceability judgment.

Return 202 for a new/active job; repeat starts in the same scope return that active job. At most one explanation or classification job may mutate a document at once: the other start returns 409 `document_busy`. An active classification with a different scope returns 409 `classification_scope_conflict`. When everything is complete in the requested scope, return 200 with document detail and no new calls.

Persist each valid batch atomically, including a completion marker for `none`. Store risk rows only for flagged clauses, but never use risk-row existence alone to determine completion. Finished work survives a later failure; retry resumes missing classifications and missing law lookups. Counts called `labelled` mean successfully classified, including `none`; `flagged` counts only stored risk rows. Restarting cannot turn an unprocessed clause into `none`.

For each flagged clause, retrieve in the selected scope using the category's curated search text plus the clause text. Use the existing relevance gate and deterministic ranking; keep at most three passing sources with ranks 1–3 and exact matched excerpts. A successful lookup with zero sources is `no_relevant_results`, not a failure. Unflagged clauses get no law lookup. A retrieval failure must remain retryable work rather than becoming a no-law result. Do not make an extra model call just to retrieve law.

Reopening uses stored labels and evidence. Changing jurisdiction after completion keeps scope-independent classifications, explicitly starts a new scope's law lookup, and never presents old-scope sources as new-scope results. Keep results keyed by scope and identify the selected scope in the response. If a lookup is unfinished in the selected scope, show its actual status.

### Document-detail extensions (synthetic fixture)

Each existing clause gains `risk` (null or object) and `law_lookup` (null for an unflagged or unclassified clause). Extend document detail with `classification_progress`:

```json
{
  "classification_progress": {
    "status": "completed",
    "job_id": "job_demo_02",
    "jurisdiction": "US-IN",
    "labelled": 2,
    "flagged": 1,
    "total": 2,
    "law_completed": 1,
    "law_total": 1
  },
  "risk": {
    "category": "auto_renewal",
    "reason": "The clause says \"renews automatically\" unless notice is given.",
    "created_at": "2026-11-10T18:00:00Z"
  },
  "law_lookup": {
    "jurisdiction": "US-IN",
    "status": "no_relevant_results",
    "retrieval_id": "ret_clause_demo_01",
    "sources": [],
    "error": null
  }
}
```

The example's `risk` and `law_lookup` belong to a clause, not to the document root. Progress status uses `not_started`, `queued`, `running`, `completed`, `failed`; initial job ID and jurisdiction are null, counts zero except total. Lookup status uses `pending`, `running`, `results_found`, `no_relevant_results`, `failed`; before retrieval its ID is null. Failed lookup `error` uses the safe common error object. A nonempty `sources` array contains section 4 hit objects plus section 24 currency/citation metadata and the lookup's retrieval ID for evidence links. Store snapshots even though these retrievals have no research query; ownership derives from the parent document.

Job progress counts classified clauses; `classification_progress.law_completed/law_total` separately exposes lookup completion. A job can have all clauses labelled while it is still running law lookups. Complete the job only when both phases succeed. UI: “Labelled n of N clauses,” “n of N clauses flagged,” category badges and “Risk label (AI-written),” five-category legend, local “Flagged clauses only” filter and “Label the rest” after failure.

## 22. Document stages, rename and deletion — T-122–126

Preserve synchronous extraction/splitting on upload and paste, their response codes and `status: "ready"`. Add a separate structured `stage` to document list entries and detail; do not overload the legacy status:

```json
{
  "stage": {
    "name": "labelling",
    "job_id": "job_demo_02",
    "completed": 3,
    "total": 8,
    "clause_count": 8,
    "explained_count": 2,
    "labelled_count": 3,
    "flagged_count": 1,
    "error": null,
    "retry_action": null
  }
}
```

`name` is `ready`, `explaining`, `labelling`, `failed`. Queued jobs use their operation's stage and expose waiting in the job response. Use the active document job, otherwise the latest explanation/classification job ordered by created_at descending then ID ascending. A latest failed job gives `failed`, its safe error, and retry_action `explain` or `classify`; other states have null error/retry_action. Counts always come from persisted accepted work. On ready, completed/total are null; job ID may be null for a new upload. During law lookup the stage remains labelling with classification counts, while detail exposes lookup progress. Poll every two seconds only while active. During upload the UI says “Extracting text…”; no fictitious persistent extraction stage is added.

`PATCH /documents/{id}` accepts only `{ "title": "Updated contract" }`; trim then require 1–120 code points. Return 200 complete document detail. Update list/detail and matter previews from the canonical document title; a no-op keeps updated_at unchanged. Empty/unknown fields return 422.

`DELETE /documents/{id}` returns 204 after removing the document, clauses, explanations, risk rows/completion markers, law snapshots, questions/answers, associated jobs, ratings for removed explanations/answers, stored file, and matter document/clause items. Clear any matter document-origin reference without deleting the matter. Subsequent reads return 404 `document_not_found`. Another owner's document returns the same 404. Reject a deletion during an active document explanation/classification/question job with 409 `document_busy`; never allow an orphan worker to recreate deleted data. Files require staged cleanup/recovery as described in section 27; never leave accessible file contents after successful deletion.

## 23. Questions about a clause — T-127–129

`POST /documents/{document_id}/clauses/{clause_id}/questions`:

```json
{ "question": "What does this renewal clause mean?", "jurisdiction": "US-IN" }
```

Trim question, require 5–500 code points. Check clause belongs to this owned document before enqueueing. Retrieve clause text plus question within the requested scope; no prerequisite risk label or research intake is required. Store an owned question resource before queueing. Return 202 job envelope when queued/running, or 201 with the completed question if synchronous. Each deliberate submission is a new question; disable duplicate clicks while submitting. GET the same questions collection returns paginated `questions` newest first; GET /documents/{id}/clauses/{clause_id}/questions/{question_id} returns one stored question.

Canonical question envelope has `question_id`, `document_id`, `clause_id`, `question`, `jurisdiction`, `clause_quote` (exact clause snapshot), `created_at`, `status` (`pending`, `answered`, `no_answer`, `failed`), `answer` (nullable), `cannot_answer` (nullable), `error` (nullable), `job_id`, and disclaimer. An answered record has a nonnull answer, null cannot_answer/error; a no_answer record has no partial answer, a section 15 cannot_answer object and null error. Technical failure has null answer/cannot_answer and a safe error. GET never reruns generation.

The answer contains a stable `answer_id`, `retrieval_id`, structured `sentences`, `available_sources`, `word_count`, `longest_sentence_words`, `answer_style`, `validation_version`, `validation_report`, `advice_check` and case notice. Reuse both citation checks, advice guard and numbering; quoted clause is context, never a law citation. Detailed clause answers cap at 150 words. Simple applies section 26's stricter 120-word/18-word limits. The UI quotes the clause separately above the answer, includes citation popovers and Checked/removed-sentence details, and lists questions newest first. Answer IDs may be feedback targets just like research answers, with ownership resolved through their parent document.

## 24. Source currency and exact evidence — T-130–136

### Refresh and status

`python -m app.ingestion.refresh` is an operator command, not a public mutation endpoint. Support the existing ingestion scope options, including --titles and --limit. Detect latest U.S. Code release, refresh Indiana Code, and ingest newer Indiana opinions within CourtListener limits. Retry each failing step at most three attempts total. Publish one corpus transaction/staged version only after successful validation; failed steps leave the previous searchable corpus intact. Remove obsolete chunks only within a successfully refreshed scope; a limited smoke run must never delete unrelated sections or claim full-corpus currency.

Extend corpus-run/status objects with `corpus`, `scope`, `status`, `started_at`, nullable `completed_at`, `sections_added`, `sections_removed`, `current_through`, safe nullable `error`, and `next_scheduled_at`. Counts for a failed unpublished transaction are zero committed changes. Existing admin statute/case-law status routes remain; do not add a separate public refresh trigger. Schedule the command on the API host on the first day of each month, keep logs and document manual execution. `next_scheduled_at` is the next actual configured first-of-month occurrence, considering the last success; a failed run does not count as success or move the schedule to “one month from failure.”

Add the following metadata to result hits, answer sources, law-lookup sources and source detail:

```json
{
  "corpus_refreshed_at": "2026-11-01T07:00:00Z",
  "current_through": {
    "label": "Synthetic release — fixture only",
    "date": "2026-10-31",
    "run_id": "run_demo_01"
  },
  "bluebook_citation": null
}
```

Current-through is null when unknown; show “Currency unavailable,” never infer it from refresh time. U.S. Code label identifies release point, Indiana label includes edition/download date, case-law label identifies newest successfully ingested opinion date. Limited scopes cannot advance global currency. Current source views use the matching corpus's latest successful applicable run. Historical snapshot sources preserve currency metadata from retrieval time, clearly distinguished from current metadata.

### Passage transport and source links

Keep existing `available_sources` and its exact `excerpt`; every cited source must occur there. Add `retrieval_id` to each source object so a citation popover needs no extra request. The source object carries full matched passage, title/citation, URL and section 4 metadata. Never replace a passage with an AI summary or shorten the stored string to its visual preview.

Continue `GET /sources/{source_id}?retrieval_id={id}` for research, results, law lookups and clause answers. Extend ownership resolution to document-based retrieval snapshots; it must not require an invented query ID. Missing/unowned snapshot or absent source returns 404 `source_not_found`, even if the current source exists. The snapshot still resolves when a later refresh removes the live chunk.

Source response retains `source_excerpt` and `full_text`; add `passage_location` null or `{ "start_char": 0, "end_char": 40 }`, code-point offsets into the returned full_text. Supply offsets only after verifying that exact slice equals source_excerpt. Prefer preserved full text corresponding to the snapshot; if only newer text is available and no exact match remains, return null location, keep the exact snapshot quote, label full text as current and explain that jumping is unavailable. Without retrieval context, source_excerpt/location are null and the normal current-source view remains supported. UI shows “Cited passage” first, separate full text, source URL and a jump/highlight only for a verified location. Render text safely; glossary matching skips all quotations.

## 25. Glossary — T-137–139

`GET /glossary` is public (proposed, so the signed-out footer link works). Return 200:

```json
{
  "terms": [
    { "term": "arbitration", "definition": "A process where a neutral person decides a dispute outside court.", "see_also": ["waiver"] }
  ],
  "disclaimer": "Research, not legal advice."
}
```

Seed about 40 team-written terms; each definition is 1–40 whitespace-separated words, term unique ignoring case; see_also is an array of existing term names, empty when absent. Sort alphabetically ignoring case. Frontend /glossary filters locally as typed. Match whole words, case-insensitively, longest term first; mark the first occurrence of each term per page in generated answer/explanation prose only. Never match quoted clauses, quoted statute/case passages, citation text or removed-sentence diagnostics. Show accessible hover/tap/focus tooltip labelled “Glossary”; preserve original text and citation structure.

## 26. Answer style and evaluations — T-140–142

Extend GET/PATCH /users/me with `answer_style` (`detailed` default, or `simple`) and `history_paused` (false default; section 28). Both are nonnull, strict fields; partial PATCH preserves unspecified settings. Unknown enum values/null are 422. Existing users get defaults. Example PATCH:

```json
{ "answer_style": "simple", "history_paused": true }
```

Read style at job creation and persist it with the answer; changing Settings never rewrites saved answers. Extend generated and stored research answers with `answer_style` and `longest_sentence_words`, preserving word_count. Detailed research keeps the 200-word cap; Detailed clause answers use 150. Simple uses at most 120 words total and at most 18 per sentence, everyday vocabulary and the same citation/advice checks. Count sentence words using whitespace tokens in structured sentence text; exclude markers, quoted clause, notices and glossary tooltip text. Longest count is zero for empty answers. Invalid Simple drafts get one corrective retry within the existing attempt budget, then remove invalid whole sentences and record `sentence_length_exceeded` or `word_limit_exceeded`; no partial sentence truncation. If none survives, return the existing insufficient-support outcome. Extend allowed report reasons accordingly. Historic answers missing measured style/counts return null for those fields rather than invented Simple compliance.

Evaluation runs all eight answer cases in both styles, keeping each style's answer/checks and Flesch-Kincaid grade, the two averages and comparable-case count. Failed/unscorable cases have null grade and remain visible, never treated as zero. Simple average must be lower on the paired successful cases; failures remain gate failures. Extend existing /admin/evaluation responses and reports, retaining old fields, commit identification, retrieval metrics and contract cases. Do not silently compare unmatched subsets.

## 27. Account deletion — T-143–145

`GET /users/me/deletion-preview` returns 200 with `counts` (matters, notes, documents, research_requests, answers), `account: true`, disclaimer. Counts reflect the authenticated user's current rows, including hidden paused history; answers includes research and clause answers. Preview is informative, not a lock; confirm uses current data.

`DELETE /users/me` requires `{ "confirmation": "DELETE" }`; anything else returns 422 `deletion_confirmation_required`. Success returns 200 `{ "deleted": true, "message": "Your account and its data were deleted", "disclaimer": "Research, not legal advice." }`. The UI then clears local private state, signs out and goes to landing. Missing terms acceptance must not prevent an already authenticated user from previewing/deleting their account (explicit exception to section 14).

Remove owned matters/items/notes, documents/clauses/explanations/labels/completion records/questions/law snapshots/files, queries/facts/retrievals/answers, jobs, ratings, reports, terms and local user, without affecting another user or public corpus. Stop/block new owned jobs before cleanup; workers cannot publish after deletion. A recreated provider identity starts with fresh local data and current terms required.

Cross-system failure rule (proposed engineering decision): PostgreSQL, files and Clerk do not share one transaction. Stage private files in recoverable nonpublic quarantine, perform local relational cleanup in a transaction, then delete the provider identity as the final external step before committing. Pre-provider failure rolls back rows/restores files and returns 503 `account_deletion_failed` with “Deletion did not complete, nothing was removed. Try again.” Retain durable recovery bookkeeping outside cascading user rows until cleanup finishes. If provider deletion succeeds but final commit fails, or provider outcome is unknown, keep deletion pending and reconcile; return 503 `account_deletion_pending` with “Account deletion is still being completed. Check again shortly.” Never claim nothing was removed in that case. An authenticated retry must resume reconciliation rather than recreate the local account; provide operator recovery for sessions already revoked. File destruction after commit must be retried durably; a successful deletion must leave no user-accessible private files. This recovery work is a dependency for claiming deletion is complete, not a promise of distributed atomicity.

## 28. Past searches and history controls — T-146–151

`GET /research/queries` gains pagination (section 20), includes all recorded requests, even unconfirmed, and excludes history_paused requests. Preserve legacy query fields and latest IDs/status; add `description_first_line`, `outcome` (`answered`, `no_answer`, `not_finished`), `saved_in_matters` (array of matter_id/name) and `open_target` (kind `answer` or `results` or `intake`, resource_id). A query without retrieval opens intake; otherwise answer if available, results if not. Display technical failures/pending work as Not finished, not No answer. Sort created_at descending then query_id ascending. Empty queries is normal.

Proposed explicit rerun route: `POST /research/queries/{id}/rerun` with no body creates a fresh retrieval from current confirmed facts and current corpus, preserving the original retrieval/answer. Return 200 with `original_retrieval`, `new_retrieval` (section 4 envelopes) and `comparison` containing `unchanged` and `changes`. Each change has source_id, kind (`moved`, `appeared`, `disappeared`), old_rank and new_rank (null where absent). Compare against the latest stored retrieval at rerun start; snapshot it before running. If no original exists, original_retrieval is null and all hits appeared. Requires confirmed facts (409 otherwise). No generation occurs automatically. This checkout has no explicit comparison route; this proposed route makes the plan's comparison behavior concrete. Two concurrent reruns use their own captured baselines. `unchanged` means equal ordered source IDs and exact passage text; same ID with revised passage is additionally reported with kind `changed`. UI marks changed text as well as rank movement.

`DELETE /research/queries/{id}` returns 204; delete the request, facts, retrievals, answers, jobs, associated feedback and matter answer items/origin references pointing to it, keeping matters themselves. Protect active jobs with 409 `research_query_busy`. Individual deletion is allowed for a saved query after explicit confirmation; bulk clear below preserves saved queries. Missing/unowned returns 404 `research_query_not_found`.

`DELETE /research/queries` returns 200 with `deleted_count`, `kept_saved_count`, disclaimer. Saved means a matter query origin or a saved answer item from the query. Preview the same count with `GET /research/queries/deletion-preview` returning those fields. Re-evaluate saving/ownership under transaction locks when clearing, so a newly saved query is not deleted. If any eligible query has active work, return 409 research_query_busy without partial deletion. Clearing ignores paging and covers all eligible history. Static deletion-preview path must be registered before /{id} routes.

While history_paused is true, new intakes/broadened requests are marked unrecorded but remain usable at their owned URLs. At the next new request start, delete prior unrecorded requests and dependencies atomically with creation. Do not perform cleanup on list reads, reloads, retries or reruns of the same request. Do not delete an unrecorded request saved in a matter: saving explicitly promotes it to recorded and adds it to history. If an unsaved unrecorded predecessor has active work, refuse new creation with 409 research_query_busy rather than racing its worker. Resuming recording affects future requests only; existing hidden temporary work remains until next-request cleanup unless saved. Settings and the research-form banner expose the saved pause state.

## 29. Ratings and technical problem reports — T-152–158

### Feedback

`POST /feedback` performs an upsert (200 for create or replacement):

```json
{
  "target_type": "answer",
  "target_id": "ans_demo_01",
  "rating": "down",
  "reason": "hard_to_understand",
  "comment": "Please explain the terminology."
}
```

Target type `answer` includes research/clause answers; `explanation` uses a stable explanation ID added to stored explanation objects (never clause position as ID). Verify ownership and an actual published target. Missing/unowned is 404 `feedback_target_not_found`. Rating is up/down. Down requires a reason: `wrong_or_outdated_law`, `hard_to_understand`, `missing_something_important`, `not_about_my_situation`, `other`, displayed as the plan's five labels. Up has null reason and comment. Optional down comment is trimmed, at most 500 code points, empty becomes null. One row per user/type/target; repeats replace, never add another vote. Return feedback_id, target fields, rating, reason, comment, created_at, updated_at, disclaimer. Add `my_feedback` (null or this user's rating object) to answer/explanation reads so reload highlights the choice. Never modify answer text, checks or citations when rating it.

`GET /admin/feedback` returns `totals` grouped by target_type with up/down counts, `reason_counts` including zero counts, and `latest` (50 newest by updated_at then ID). Entries include date, rating/reason/comment and a structured target/open_target; explanations include live document title, ID, clause ID and position. Return no user email, tokens or provider identity. Only admins can read others' comments.

### Problem reports

`POST /problem-reports` returns 201. Request:

```json
{
  "page_address": "/documents/doc_demo_01",
  "occurred_at": "2026-11-10T18:00:00Z",
  "browser": "Example browser",
  "last_failure": {
    "code": "classification_timeout",
    "request_id": "req_demo_01",
    "occurred_at": "2026-11-10T17:59:00Z"
  },
  "description": "Risk labels did not finish loading."
}
```

Require trimmed description 10–2,000 code points; page_address is the visible app path with no origin credentials, fragment or sensitive query values (max 2,048); browser max 500; timestamps timezone-aware; last_failure null when none, otherwise code/request_id nullable and time required. Treat all captured client fields as untrusted diagnostic context, not authorization. Server stores its own received_at and immutable reporter ownership. Return `report_id`, `reference` (e.g. R-123), `status: "open"`, received_at, disclaimer. The reference is display text, not an access token; authorization uses report ID.

`GET /problem-reports/mine` returns paginated `reports` with ID, reference, description, received_at, status and resolved_at (nullable). `GET /admin/problem-reports?status=open` returns paginated reports including captured context and description; status accepts open/resolved/all, default open. `PATCH /admin/problem-reports/{id}` accepts exactly `{ "status": "resolved" }`; returns saved report, repeat is idempotent and preserves resolved_at. Unknown report is 404 `problem_report_not_found`; no public/reporter resolve route. Context is visible for review before sending; validation failure preserves the typed description. The helper captures failed request code/ID/time without bodies, auth headers or model output, and clears its private diagnostic state on sign-out/deletion.

## 30. Matter export, citations, errors and handoff — T-112–114, T-159–164

### Export and citation copy

Frontend `/matters/{id}/export` loads owned matter detail, all pages of items and notes, saved answers with source snapshots, document metadata/content as appropriate, and displays name/description/jurisdiction/status/tags, answers, cases, statutes, documents and notes. This is an authenticated frontend view using existing APIs, not a new public share URL or backend PDF binary route. Missing/unowned matter follows existing 404. Browser print/Save as PDF hides navigation/buttons; disclaimer appears at top and bottom. Do not enable print until required sections finish loading; show failures and retry rather than export incomplete research silently. Avoid auto-triggering model work during export.

Expose `bluebook_citation` (string or null) on source and saved source previews, from one deterministic formatter using stored fields. Statute examples: “Ind. Code § 32-31-3-12” and “15 U.S.C. § 1681”. Opinions use stored case name, reporter citation, court and year. Never invent missing reporter/court/year; return null when required fields cannot produce a reliable citation, retain the ordinary display citation and show “Formatted citation unavailable.” Fixture citations are not real authority. A copy operation uses plain text; “Copy all sources” deduplicates exact formatted citation strings, statutes first then cases in first appearance order, collecting sources from saved answers and directly saved sources. No sources disables copy with “No sources to copy”; clipboard failure shows a manual-select fallback. Expiring sharing remains backlog.

### Error catalogue extensions

Preserve `{error: {code, message, retryable, details}, request_id, disclaimer}` on API failures. Failed job reads remain HTTP 200 with a nested error. Populate every emitted code in the shared catalogue; the table below lists v0.4 additions and important formerly unmapped codes, not an exemption for other existing errors. Validation details name fields and bounds, without submitted private values. Retriable user messages end “Try again.” and show a retry button; rate limits additionally honor Retry-After. Irrecoverable messages state the action to take. Codes/IDs appear only in a small reference line, not the main prose.

| HTTP | Code | Retryable | Message / next step |
| --- | --- | --- | --- |
| 404 | research_query_not_found (legacy query_not_found remains accepted) | false | Research request not found. Open Past searches or start a new request. |
| 404 | source_not_found | false | Source not found. Return to the results and choose another source. |
| 404 | document_not_found | false | Document not found. Open your documents list. |
| 404 | clause_not_found, clause_question_not_found | false | Clause or question not found. Reopen the document. |
| 404 | feedback_target_not_found | false | Feedback could not be saved because the answer or explanation is unavailable. Reopen the item. |
| 404 | problem_report_not_found | false | Problem report not found. Return to your reports. |
| 409 | document_busy, research_query_busy | false | This item is still processing. Wait for it to finish before making this change. |
| 409 | classification_scope_conflict | false | Labelling is already running in another jurisdiction. Wait for it to finish before changing jurisdiction. |
| 422 | invalid_cursor | false | This list position is invalid. Reload the list from the beginning. |
| 422 | deletion_confirmation_required | false | Account deletion requires confirmation. Type DELETE to continue. |
| 422 | validation_error | false | Name the invalid field and allowed limit; correct it before submitting. |
| 502 | classification_invalid_output | true | Clause labelling returned an invalid result. Try again. |
| 504 | classification_timeout | true | Clause labelling timed out. Try again. |
| 503 | clause_law_lookup_failed | true | The law lookup could not finish. Try again. |
| 503 | account_deletion_failed | true | Deletion did not complete, nothing was removed. Try again. |
| 503 | account_deletion_pending | false | Account deletion is still being completed. Check again shortly. |

Clause questions reuse generation/validation/provider errors; glossary, feedback, reports, export data reads and document management reuse validation, auth and internal-error handling. Transport/network failure has client-local code `network_error`, null request ID, retryable true and exact message “Jurix could not be reached. Check your connection and try again.” No fake server response or request ID is generated. Render missing reference values as unavailable. Shared form text uses “<Field> is required.” and “<Field> must be at most n characters.” For rename use the plan's explicit “Title must be 120 characters or fewer.” consistently in client and server.

### Implementation/review checklist

- Shrey: finalize the proposed decisions in sections 20–30 with the team; prove classification on both hand-labelled sample contracts before building service. Implement persisted `none` completion, resumption, scope isolation, law gate, stages/deletion and error mapping.
- Noah: share source snapshot/currency metadata and question-answer schema with Shrey/Khue; support document-based evidence ownership, both styles in evaluations and no extra request for citation popovers. Demonstrate scoped refresh failure preserves prior data.
- Khue: update all query-list consumers with pagination/all-history semantics; coordinate deletion cascades with every new table and workers; verify recovery around file/provider failures; wire stable feedback target IDs and report context.
- Rachel: use shared components for new controls, keyboard-operable dialogs/popovers/tooltips and phone layouts; implement owner-protected export and consistent citation copy. No new backend API is required just for the shared header/footer.
- T-163 (November 22) / T-164 (December 3): run existing gates and open every route with empty, queued, partial-failure, completed, signed-out and wrong-owner fixtures. Prepare demo data for acceptance criteria; record actual checks, not assumed success.
- Agreement on this document does not mean implementation is complete. This draft is not yet recorded as agreed by the other team members. No live API, database or provider changes are made by editing it.
