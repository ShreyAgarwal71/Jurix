# 03 Design Document Group 8 • Jurix

# Team Members

Shrey Agarwal, Khue Pham, Noah Pien, Rachel Rafik

# Purpose

Jurix is a web app that helps people without legal training understand their rights in everyday situations: a housing dispute, a workplace issue, a contract or Terms of Service they've been asked to sign. Professional tools like Westlaw and LexisNexis are priced and built for attorneys, and the consumer Terms-of-Service summarizers that exist only look at the one document in front of them.

Jurix pulls three things into one citation-grounded tool: jurisdiction-scoped search of case law and statutes with plain-language explanations, clause-by-clause analysis of uploaded contracts that flags risky clauses and links them to the relevant law, and "matters" where users can save, organize, and export their research.

Every explanation ties back to a real source the user can open and check, and Jurix never recommends a legal course of action. It's a research and explanation tool, not a lawyer. The 50 user stories and 20 non-functional requirements (NFR-01 to NFR-20) live in the Product Backlog (Group 8), and this document cites them by ID.

# Design Outline

## Design Decisions

- **Client-server, three tiers.** Many browser clients talk to one stateless REST server, which is the only component that touches the data stores, the AI model, and the law data. Keeping all of that behind one server means access checks, citation validation, and the disclaimer happen in exactly one place.
- **Retrieval-augmented generation (RAG), not a bare AI model.** The server retrieves passages from the law database, hands only those to the model, requires a source ID on every sentence, and validates each citation before anything reaches the user (NFR-12).
- **Split storage.** PostgreSQL holds small, structured metadata and relationships. A NoSQL document store holds long text (responses, uploaded documents, notes) so it doesn't bloat PostgreSQL. Each PostgreSQL row points to its text by ID.
- **Separate, read-only law database.** The server ingests, embeds, and refreshes case law and statutes at least monthly (NFR-13), on a different lifecycle from user data.
- **Background jobs for slow work.** Contract analysis, exports, the corpus refresh, and account deletion run in Celery workers backed by Redis, with up to 3 attempts before an error is shown (NFR-16).
- **AI model behind an interface.** The server talks to Purdue GenAI through a single client class, so the provider can change without touching other code.
- **Delegated authentication.** An auth provider handles sign-up, sessions, and OAuth. The server only verifies tokens.
- **Compliance built into the server.** The server injects the disclaimer into every API response and runs an advice-language check on every generated answer (NFR-14).

## Components

| Component | Purpose |
| --- | --- |
| Client | The web interface: shows the UI and dashboard, collects intake and uploads, and sends requests to the server over HTTPS. It holds the login session but never talks to the databases, the model, or law data directly. |
| Server | The single entry point. It verifies the login token on every request, enforces per-user access, builds prompts and validates citations, adds the disclaimer, reads and writes both stores, and runs slow work as background jobs. |
| Auth provider | External service (Auth.js or Clerk) for email and Google sign-in, verification, password reset, and sessions. It is not drawn in Figure 1 to keep the overview high level. |
| PostgreSQL | Metadata and relationships: users, matters, queries, clause tags. For each response, document, or note it stores an ID that points to the NoSQL store. Row-level access rules keep users to their own data (NFR-06). |
| NoSQL store | Long text: generated responses, uploaded contract text, and notes. Encrypted at rest (NFR-07) and reachable only through the server. |
| Law database | Read-only, searchable copy of case law and statutes from CourtListener, CAP, the U.S. Code, and govinfo, stored as PostgreSQL with pgvector, separate from user data. |
| Purdue GenAI | The AI model service: extracts facts from a description, writes plain-language explanations from supplied passages, and classifies text (risk categories, urgency). It never looks up law itself. |

## Interactions between components

The `client` and `server` talk over HTTPS using JSON, and the client attaches its login token to every call. The `server` checks that token with the auth provider, then reads or writes `PostgreSQL` for metadata and the `NoSQL` store for long text. For a research question the `server` searches the law database, sends the question and retrieved passages to `Purdue GenAI`, checks every citation in the reply against its source, and returns the answer with the disclaimer. 

Contract analysis works the same way except that the `server` hands the job to a background worker, which does the `model` and `law-database` calls and writes results back while the `client` polls for progress. Scheduled workers also refresh the `law database` from the government sources each month. 

Section 4.3 walks through each of these flows step by step.

![UML Interactions between components (high level)](03%20Design%20Document%20Group%208%20%E2%80%A2%20Jurix/interactions_between_components_(high_level).png)

UML Interactions between components (high level)

---

# Design Issues

## Functional

1. **How should users sign in?**
- Option 1: Email and password only
- Option 2: Google sign-in only
- Option 3: Both, linking the accounts when the Google email matches an existing one

*Choice:* Option 3

*Justification:* Some users have no Google account and others do not want another password. Linking stops one person from ending up with two accounts that hold different matters (US-01-A, US-02-A).

1. **How should a search be scoped to a jurisdiction?**
- Option 1: Let the model infer it from the description
- Option 2: Detect it from the user's location
- Option 3: The user picks a jurisdiction and issue category, with a profile default that can be overridden per search

*Choice:* Option 3

*Justification:* Law differs by state, and results from the wrong place are the most damaging kind of error. A model can guess wrong without saying so, and location is wrong for anyone who moved or whose dispute is elsewhere. An explicit choice also becomes a filter on retrieval (US-01-C).

1. **How do we keep explanations from stating things the law does not say?**
- Option 1: Let the model answer from its own knowledge and add a warning
- Option 2: Answer first, then list related links
- Option 3: Answer only from retrieved passages, put a source ID on every sentence, and validate each citation before showing it

*Choice:* Option 3

*Justification:* An unsupported legal claim is the central risk in this domain. Validating between generation and response lets us reject a claim its source does not support instead of hoping it never happens (US-05-D, US-06-D, NFR-12).

1. **What should Jurix do when it cannot find supporting law?**
- Option 1: Answer anyway from the model's general knowledge
- Option 2: Show best-effort results with a warning label
- Option 3: Say it cannot answer, explain why, and offer to broaden the search to federal law when that applies

*Choice:* Option 3, plus a High, Moderate, or Low support label on answers that pass validation

*Justification:* Silence or speculation can be mistaken for established law, so a clear "cannot answer" is safer than a weak answer (US-06-H, US-03-H).

1. **How do we keep Jurix on the research side of the "legal advice" line?**
- Option 1: A disclaimer in the UI only
- Option 2: A disclaimer injected into every server response
- Option 3: Option 2, plus terms acceptance before signup and an advice-language check on generated text

*Choice:* Option 3

*Justification:* A UI-only disclaimer vanishes when the API is called directly or a page is exported. Server-side injection, and a check that output is never phrased as a recommended legal action, protect both users and the team (US-01-B, US-01-H, NFR-14).

1. **How should a contract be analyzed?**
- Option 1: One summary of the whole document
- Option 2: Clause by clause, with a plain-language explanation and a risk category on each
- Option 3: The user picks which sections to analyze

*Choice:* Option 2, with each flagged clause linked to up to 3 relevant statutes or cases

*Justification:* Users need to know what each term means and which ones to worry about, and a single summary hides that. Linking flagged clauses to law is what separates Jurix from tools that only summarize a Terms of Service (US-02-E to US-04-E, US-08-E).

1. **What can go into a matter, and what happens when something is removed?**
- Option 1: Research answers only
- Option 2: Copies of research, documents, and notes
- Option 3: Links to answers, cases, statutes, clauses, and documents, plus notes, where removing an item deletes only the link

*Choice:* Option 3

*Justification:* Links avoid duplicated text and keep one source of truth. A user can file the same case in several matters without worrying that removing it from one deletes it everywhere (US-04-F).

1. **How should users share a matter?**
- Option 1: PDF export only
- Option 2: A permanent public link
- Option 3: A PDF, or a read-only link that expires and can be revoked

*Choice:* Option 3

*Justification:* Matters can hold sensitive personal information, so links must be time-limited and revocable. The PDF covers the case of bringing research to an attorney (US-07-F).

1. **What should happen when an intake mentions a deadline, court date, or eviction notice?**
- Option 1: Nothing special
- Option 2: The generic disclaimer only
- Option 3: A banner recommending licensed counsel, with legal-aid contacts for the user's jurisdiction

*Choice:* Option 3

*Justification:* Someone facing a deadline can lose their rights by relying on self-research, so this is where an urgency classifier earns its place (US-02-H).

1. **How should follow-up questions work?**
- Option 1: Open-ended chat with the model
- Option 2: Retrieval-grounded follow-ups on the same thread, limited to 10

*Choice:* Option 2

*Justification:* Free chat would bypass citations. Re-searching with the original facts plus the new question keeps every follow-up cited and saved under its parent (US-09-D).

1. **Should search history be kept?**
- Option 1: Never keep it
- Option 2: Always keep it
- Option 3: Keep it by default, with delete-one, clear-all, and pause

*Choice:* Option 3

*Justification:* History lets users retrace and re-run research, but legal questions are private, so users must control it (US-01-G, US-02-G).

## Non-Functional

1. **What overall architecture should we use?**
- Option 1: A single full-stack Next.js app
- Option 2: A separate web client and a Python API server
- Option 3: Serverless functions

*Choice:* Option 2

*Justification:* The retrieval, embedding, and validation code is Python, so it belongs in a Python server. Separating the client from the API also lets a four-person team work on both in parallel, and long jobs need workers regardless.

1. **Which frontend framework?**
- Option 1: Next.js with TypeScript, Tailwind, and shadcn/ui
- Option 2: A plain React single-page app
- Option 3: Angular

*Choice:* Option 1

*Justification:* Next.js gives file-based routing for the many pages in Jurix, TypeScript catches mismatches with API shapes, and shadcn/ui provides accessible components, which helps with WCAG 2.1 AA (NFR-10).

1. **Which backend framework?**
- Option 1: FastAPI (Python)
- Option 2: Django
- Option 3: Node with Express

*Choice:* Option 1

*Justification:* Python has the best support for LlamaIndex and model clients. FastAPI is asynchronous, validates request shapes with types, and generates API documentation the team can share.

1. **Which database for structured data?**
- Option 1: PostgreSQL
- Option 2: MySQL
- Option 3: A NoSQL database only

*Choice:* Option 1

*Justification:* The data is relational (users own matters, matters group items), and we need filtered, paginated, full-text queries and row-level access control (NFR-06). PostgreSQL also supports pgvector for the law database.

1. **Where should long text (responses, uploaded documents, notes) be stored?**
- Option 1: Everything in PostgreSQL
- Option 2: PostgreSQL for metadata, and a NoSQL document store for long text
- Option 3: PostgreSQL for metadata, and file or object storage for long text

*Choice:* Option 2

*Justification:* Long text bloats PostgreSQL and slows its queries, while a document store handles variable-length text naturally. PostgreSQL keeps an ID for each item so relationships and ownership stay relational. The cost is that the server must check ownership in PostgreSQL before reading the NoSQL store, and account deletion must clear both stores within 24 hours (NFR-17).

1. **How should the server get law data?**
- Option 1: Call government APIs live on every query
- Option 2: Ingest, chunk, and embed the data into our own law database, then search that
- Option 3: Rely on the model's built-in knowledge

*Choice:* Option 2

*Justification:* Live calls to several outside APIs on every query would threaten the 5 to 8 second target (NFR-01) and the sources' rate limits. Stored excerpts give stable citations for the evidence viewer, and ingestion lets us show when the data was last refreshed (NFR-13).

1. **Where should the law corpus live?**
- Option 1: The same PostgreSQL database as user data
- Option 2: A separate PostgreSQL database with pgvector
- Option 3: A dedicated vector database service

*Choice:* Option 2

*Justification:* It stays inside the chartered stack with nothing new to learn, and it keeps monthly bulk loads and read-only access away from user data and user traffic.

1. **Which AI model service?**
- Option 1: Purdue GenAI
- Option 2: A commercial hosted model API
- Option 3: A self-hosted open model

*Choice:* Option 1

*Justification:* It is available to the team through the university, and all calls go through one client class, so we can switch providers if quality or usage limits become a problem. Self-hosting would add operations work a four-person course team does not need.

1. **How should slow work be run?**
- Option 1: Inside the web request
- Option 2: FastAPI background tasks
- Option 3: Celery workers with a Redis queue

*Choice:* Option 3

*Justification:* Contract analysis can take up to 60 seconds (NFR-02), which is too long to hold a request open. We also need automatic retries up to 3 attempts (NFR-16), progress polling (US-05-E), a monthly scheduled refresh, and cascading account deletion.

1. **Who handles authentication?**
- Option 1: Build our own
- Option 2: Auth.js
- Option 3: Clerk

*Choice:* Option 2 or 3, as named in the project charter

*Justification:* We should never store passwords ourselves (NFR-05), and both providers include OAuth, email verification, password reset, and session handling. The server only depends on verified tokens, so the final pick can be made at setup.

1. **How do we make sure users only see their own data?**
- Option 1: Hide other users' data in the UI only
- Option 2: Ownership checks in the API only
- Option 3: API ownership checks plus row-level security in PostgreSQL, with the NoSQL store reachable only through the server

*Choice:* Option 3

*Justification:* UI hiding is not security, and two enforcement layers mean a bug in one does not expose data (NFR-06). Logs also record errors without document contents or query text (NFR-18).

1. **How will we measure answer quality?**
- Option 1: Manual spot checks
- Option 2: User feedback only
- Option 3: An automated evaluation of benchmark questions and sample contracts on every change, plus thumbs-up and thumbs-down feedback

*Choice:* Option 3

*Justification:* Retrieval, citation, and readability quality can regress silently when a prompt or model changes. Running the benchmark in CI (GitHub Actions) catches that, and it supports the 60% test-coverage target and the reading-level goal (US-07-H, NFR-08, NFR-19).

---

# Design Details

## Class diagrams

### Accounts, Matters, and Saved Work

![image.png](03%20Design%20Document%20Group%208%20%E2%80%A2%20Jurix/image.png)

| Class | Description |
| --- | --- |
| **User** | The registered account: email, display name, default jurisdiction, theme, onboarding flag, and `historyPaused`. Identity/credentials live with the Auth provider; this row is the profile keyed to that provider's user ID. |
| **Session** | One signed-in device for a user, so they can see and revoke other sessions remotely. |
| **TermsAcceptance** | Records which version of the "research, not legal advice" terms a user accepted and when. A new terms version forces re-acceptance before continued use. |
| **ProblemReport** | A "report a problem" submission, capturing a description plus the page context at the time it was filed. |
| **Matter** | A named case folder: name, description, jurisdiction, status, tags, archived flag. Owns notes, item links, share links, and an activity log, and can compile its sources into a citation list. |
| **Note** | A free-text note on a matter. Its body is a `ContentRef`, not inline text, because notes are long-form content stored in the NoSQL store. |
| **MatterItem** | A polymorphic pointer (`itemType` + `itemId`) that files a query, document, source, or clause under a matter without copying it. |
| **ShareLink** | A revocable, time-limited token granting read-only access to a matter. |
| **ActivityEvent** | An append-only log entry (type + timestamp only, never content) that feeds a matter's activity timeline. |
| **SavedSource** | A bookmark on a law (case or statute), optionally pinned and optionally filed under a matter. |
| **ContentRef** | The pointer used everywhere long text is stored outside PostgreSQL: a `collection` + `documentId` into the NoSQL store. |
| **MatterStatus** *(enum)* | ACTIVE, ON_HOLD, RESOLVED. |
| **ItemType** *(enum)* | QUERY, DOCUMENT, SOURCE, CLAUSE: what kind of thing a `MatterItem` points to. |

**Interactions.** 

- User owns almost everything else on this diagram, except the enums. Sessions, terms acceptances, problem reports, matters, and saved sources are all one-to-many off User.
- Matter is where things aggregate. It contains Notes and ActivityEvents directly, as composition, so they disappear when the matter does. It also groups MatterItems, but those just reference content living elsewhere, so deleting a MatterItem never deletes the original.
- SavedSource is more independent: it can point at a LegalSource on its own, and optionally get filed under a Matter too.
- For citations, Matter.exportCitations() walks the matter's attached sources and calls LegalSource.toBluebook() on each one.

### Research, Law Sources, and Uploaded Documents

![2.png](03%20Design%20Document%20Group%208%20%E2%80%A2%20Jurix/2.png)

| Class | Description |
| --- | --- |
| **ResearchQuery** | One research request: jurisdiction, issue category, the user's plain-language description, and the facts extracted from it. `parentQueryId` chains a follow-up to the query it continues. |
| **Answer** | The plain-language result (≤200 words). Body is a `ContentRef`; the row itself carries mode, support level, status, and the disclaimer text shown with it. |
| **Citation** | Links one sentence of an answer to one source, with a `validated` flag set only after the citation validator confirms the cited span actually supports that sentence. |
| **LegalSource** *(abstract)* | Shared fields for anything in the Law database: external ID, title, URL, jurisdiction, last-refresh date, plus methods to pull an excerpt or format a Bluebook citation. |
| **CaseOpinion** | A court opinion: court, decision date, ≤60-word summary. Concrete subtype of `LegalSource`. |
| **Statute** | A statute: code title, section, effective date. Concrete subtype of `LegalSource`. |
| **CorpusRun** | One ingest run for one upstream source, recording when it ran and how many records it added. This is the basis for the "last refreshed" date shown to users. |
| **Feedback** | A thumbs up/down plus reason on an answer (or, via `targetType`, a clause explanation). |
| **LegalAidOrg** | A legal-aid directory entry, shown when an intake is flagged urgent. |
| **UploadedDocument** | An uploaded contract or pasted text: original filename, editable `displayName`, format, size, status, clause count, and a `ContentRef` to the extracted text. |
| **Clause** | One segment of a document: offsets for highlighting, a ≤60-word explanation, an optional risk category with a one-line reason. |
| **GlossaryTerm** | A cached plain-language definition, keyed by term, so a repeated hover doesn't re-call the model. |
| **RiskCategory** *(enum)* | ARBITRATION, AUTO_RENEWAL, UNILATERAL_AMENDMENT, LIABILITY_WAIVER, NON_COMPETE. |
| **DocumentStatus** *(enum)* | UPLOADED, QUEUED, PROCESSING, RETRYING, COMPLETE, FAILED. |
| **SupportLevel** *(enum)* | HIGH, MODERATE, LOW. |
| **AnswerStatus** *(enum)* | ANSWERED, NO_LAW_FOUND, BELOW_CITATION_THRESHOLD. |
| **Comparison** | Holds two jurisdictions and the two `Answer`s generated for them side by side, with a method to lay them out as a table. |

**Interactions**

- `ResearchQuery` produces at most one `Answer`, and that `Answer` is made up of one or more `Citations`, each pointing at a `LegalSource`.
- `LegalSource` is the abstract parent of `CaseOpinion` and `Statute`, and every source traces back to the `CorpusRun` that loaded it.
- `Comparison` bundles exactly two `Answers` from two different jurisdictions, answering the same underlying question.
- On the document side, an `UploadedDocument` gets split into `Clauses`, and each `Clause` can point at up to three related `LegalSources`.
- `Feedback` rates an `Answer`. `GlossaryTerm` and `LegalAidOrg` are just standalone lookup tables that services use directly. They're on page 3/4, not linked by arrows here.

### Request Path → Core Research Pipeline

![image.png](03%20Design%20Document%20Group%208%20%E2%80%A2%20Jurix/image%201.png)

| Class | Description |
| --- | --- |
| **ApiRouter** | The FastAPI entry points for research: intake, query, source lookup, feedback. No business logic, validates input, calls one service, returns JSON. |
| **AuthMiddleware** | Verifies the provider-issued token on every request and resolves the current user before anything downstream runs. |
| **DisclaimerMiddleware** | Injects the "research, not legal advice" disclaimer into every response and rejects any draft phrased as directive advice, the code-level enforcement of the UPL guardrail. |
| **ResearchService** | Orchestrates one research request end to end: intake, fact extraction, retrieval, generation, validation, follow-ups, and jurisdiction comparison. |
| **RagEngine** | Hybrid retrieval (vector + keyword) over the Law database, then generation from only the retrieved chunks. |
| **CitationValidator** | Checks each sentence of a draft against its cited chunk, drops anything unsupported, and computes the answer's support level. |
| **UrgencyClassifier** | Flags urgent intake text (deadline, court date, eviction) and looks up legal aid organizations for the jurisdiction. |
| **Ai Client** *(interface)* | The single seam to the model provider: `embed`, `generate`, `classify`. Nothing else in the system knows which provider is behind it. |
| **PurdueGenAiClient** | The concrete implementation of `AiClient` that calls Purdue GenAI. |
| **LawRepository** | Read-only access to the Law database for the request path; the only thing allowed to write to it is the ingest job on page 5. |

**Interactions**

- Every request passes through `AuthMiddleware`, gets routed by `ApiRouter` to `ResearchService`, and picks up `DisclaimerMiddleware` on the response on the way back out.
- ResearchService is the hub. It calls `RagEngine` to retrieve and draft, `CitationValidator` to check the draft, and`UrgencyClassifier` to decide whether to show a legal-aid banner.
- `RagEngine` and `UrgencyClassifier` both depend on `AiClient`, not on `PurdueGenAiClient` directly, so swapping model providers just means writing one new class that implements `AiClient`.
- `RagEngine` also depends on `LawRepository` to fetch candidate
chunks.

### Request Path → Support Services

![Request Path — Support Services.png](03%20Design%20Document%20Group%208%20%E2%80%A2%20Jurix/Request_Path__Support_Services.png)

| Class | Description |
| --- | --- |
| **GlossaryService** | Looks up or generates a plain-language definition for a legal term, caching the result as a `GlossaryTerm`. |
| **HistoryService** | Lists a user's past queries, re-runs one through `ResearchService`, deletes a single history entry, or clears all history. |
| **SearchService** | The Ctrl/Cmd+K global search: takes a user and a query string, returns matches across matters, documents, notes, and saved sources. |
| **SearchResult** | One hit from a search: which kind of item it is, its ID, a title, and a snippet. |
| **SupportService** | Creates a `Feedback` row when a user rates an answer, and a `ProblemReport` row when they report an issue. |

**Interactions.**

- All four services hang off `ApiRouter` the same way `ResearchService` does. Each one is a separate, independently callable entry point rather than a step inside the research pipeline.
- `GlossaryService` calls `AiClient` for definitions it hasn't cached yet.
- `HistoryService` doesn't duplicate query logic. A re-run just goes back through `ResearchService` (defined in a different class diagram), so that class only appears here as a name-only stub.
- `SearchService` returns `SearchResult` rows rather than the underlying entities directly, so the search index doesn't need to know the internal shape of a matter, document, or note.
- `SupportService` is thin, deliberately dumb: it exists mainly to give `Feedback` and `ProblemReport` somewhere to be created.

### Documents, Matters, and Background Jobs

![image.png](03%20Design%20Document%20Group%208%20%E2%80%A2%20Jurix/image%202.png)

| Class | Description |
| --- | --- |
| **DocumentService** | Handles upload, status polling, per-clause Q&A, rename, and delete for uploaded documents. |
| **MatterService** | Creates matters, attaches items to them, searches/filters them, and kicks off exports. |
| **JobQueue** | Thin wrapper over Celery/Redis. `maxAttempts = 3` is set once here, so every job type inherits the same retry rule. |
| **DocumentAnalysisJob** | The background contract pipeline: segment into clauses, explain each, tag risk, attach related law. |
| **ExportJob** | Builds a matter's PDF or issues a share link. |
| **CorpusIngestJob** | The monthly job that fetches, chunks, embeds, and upserts new law into the Law database. |
| **AccountDeletionJob** | Deletes a user's rows and content, and their auth account, within 24 hours of a deletion request. |
| **MetadataRepository** | All PostgreSQL access for accounts, matters, jobs, and links. Every query is scoped by owner ID. |
| **ContentStore** *(interface)* | The seam for long-text storage: `put`, `get`, `delete` by `ContentRef`. |
| **NoSqlContentStore** | The concrete implementation of `ContentStore`.  |

**Interactions.** 

- `DocumentService` and `MatterService` are the two entry points on this page (both are called from `ApiRouter`, which isn't redrawn here). Both enqueue work onto `JobQueue` instead of doing slow work inline, and both read and write through `MetadataRepository`.
- `JobQueue` runs four job types: `DocumentAnalysisJob`, `ExportJob`, `CorpusIngestJob`, and `AccountDeletionJob`. Each one talks to `ContentStore` for long text rather than to `NoSqlContentStore` directly, so the storage backend can change without touching job code.
- `DocumentAnalysisJob` also depends on `AiClient` and `LawRepository` (both defined elsewhere) to explain and tag clauses.
- `AccountDeletionJob` is the one job that touches both `ContentStore` and `MetadataRepository`, and it reads from `MetadataRepository` first: it needs the `ContentRef` pointers stored there before it can delete the matching NoSQL documents, so nothing gets orphaned.

## Sequence diagrams for different activities in system

### Sign-up, verification, and first sign-in

![Sign-up, verification, and first sign-in](03%20Design%20Document%20Group%208%20%E2%80%A2%20Jurix/image%203.png)

Sign-up, verification, and first sign-in

### Save to a matter, add notes, export or share

Covers US-01-F, US-03-F, US-04-F, US-06-F and US-07-F. Every matter read first checks the owner in PostgreSQL (NFR-06). Note bodies go to the NoSQL store. Export is a background job because a PDF can pull many answers and notes together. A visitor who opens the share link sees a read-only view until it expires or is revoked.

![Save to a matter, add notes, export or share](03%20Design%20Document%20Group%208%20%E2%80%A2%20Jurix/save_to_matter.png)

Save to a matter, add notes, export or share

### Research query, from intake to validated answer

This diagram covers US-01-C, US-02-C, US-04-D, US-05-D, US-06-D, US-03-H and US-06-H. The two "cannot answer" exits are the cases required by US-06-H.

![Research query, from intake to validated answer](03%20Design%20Document%20Group%208%20%E2%80%A2%20Jurix/Research_query_from_intake_to_validated_answer.png)

Research query, from intake to validated answer

### Monthly Corpus Refresh

Covers US-01-D, US-02-D, US-03-D and NFR-13. The scheduler triggers one job per month; the worker pulls each source, embeds the chunks through Purdue GenAI, and upserts them into the Law database. If a step fails after 3 attempts, the run is marked failed and the previous data stays in place, so users never lose searchable law.

![Monthly corpus refresh](03%20Design%20Document%20Group%208%20%E2%80%A2%20Jurix/image%204.png)

Monthly corpus refresh

## State Diagram

### Uploaded document

The states match the `DocumentStatus` enumeration in Figure 3, plus Deleted. Processing is a composite state because the worker moves through three internal stages, which is what the progress display in US-05-E shows. A failed attempt goes to Retrying and re-enters the queue until the third attempt is used (NFR-16). Only Complete and Failed documents can be deleted by the user (US-06-E).

![image.png](03%20Design%20Document%20Group%208%20%E2%80%A2%20Jurix/image%205.png)

## Navigation Flow + UI Mockup

### Page-to-page navigation

Every primary action (new search, upload, matter board) is one click from the main page, which satisfies NFR-09 (three clicks from anywhere).

![Navigation flow](03%20Design%20Document%20Group%208%20%E2%80%A2%20Jurix/image%206.png)

Navigation flow

### UI Mockups (AI prompted)

> “Using the context of Jurix, make a UI mockup of all the functionality and navigation that we described” 
***NOTE*: *This document and important deigns were provided as reference***
> 

#### Research Home

![image.png](03%20Design%20Document%20Group%208%20%E2%80%A2%20Jurix/image%207.png)

#### Matter Board Dashboard

![Screenshot 2026-09-24 at 5.24.21 PM.png](03%20Design%20Document%20Group%208%20%E2%80%A2%20Jurix/Screenshot_2026-09-24_at_5.24.21_PM.png)

### Individual Matter View

![Screenshot 2026-09-24 at 5.24.38 PM.png](03%20Design%20Document%20Group%208%20%E2%80%A2%20Jurix/Screenshot_2026-09-24_at_5.24.38_PM.png)

#### Upload Contracts

![Screenshot 2026-09-24 at 5.25.07 PM.png](03%20Design%20Document%20Group%208%20%E2%80%A2%20Jurix/Screenshot_2026-09-24_at_5.25.07_PM.png)
