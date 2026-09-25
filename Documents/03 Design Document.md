# 03 Design Document Group 8 • Jurix

# Team Members

Shrey Agarwal, Khue Pham, Noah Pien, Rachel Rafik

# Purpose

Jurix is a web app that helps people without legal training understand their rights in everyday situations: a housing dispute, a workplace issue, a contract or Terms of Service they've been asked to sign. Professional tools like Westlaw and LexisNexis are priced and built for attorneys, and the consumer Terms-of-Service summarizers that exist only look at the one document in front of them.

Jurix pulls three things into one citation-grounded tool: jurisdiction-scoped search of case law and statutes with plain-language explanations, clause-by-clause analysis of uploaded contracts that flags risky clauses and links them to the relevant law, and "matters" where users can save, organize, and export their research.

Every explanation ties back to a real source the user can open and check, and Jurix never recommends a legal course of action. It's a research and explanation tool, not a lawyer. The 50 user stories and 20 non-functional requirements (NFR-01 to NFR-20) live in the Product Backlog (Group 8), and this document cites them by ID.

## Functional Requirements (User Stories)

### A) User Accounts & User Profile & Settings

| ID | User Story | Priority | Backend | Notes |
| --- | --- | --- | --- | --- |
| US-01-A | As a new or returning user, I would like to create an account with my email and password, verify my email, log in, reset a forgotten password, and log out, so that my research and matters are saved under my own profile and cannot be opened by anyone else on a shared device. | High | Auth.js/Clerk signup, JWT session, verification + reset tokens, route-protection middleware | Merges former US-01-A, US-03-A, US-04-A, US-05-A, US-10-A |
| US-02-A | As a user, I would like to sign in with Google, and have Jurix link it to my existing account when the Google email matches an email/password account, so that I don't end up with two separate accounts holding different matters. | High | Auth.js/Clerk OAuth flow + account-linking table | Expanded with account linking |
| US-03-A | As a user, I would like to delete my account through a confirmation dialog that lists exactly what will be removed, so that I control my own legal information. | Medium | Celery cascading-delete job across user-owned tables + file storage | Former US-06-A; ties to NFR-17 |
| US-04-A | As a user, I would like to edit my name, email, default jurisdiction, and display theme (light/dark) on one settings page, so that my account and search defaults stay current. | Medium | `PATCH /users/me`; preferences stored on user record | Merges former US-07-A, US-08-A |
| US-05-A | As a user, I would like to see every device where I am logged in and sign out of any of them remotely, so that I can secure my legal research if I used a shared or lost device. | Medium | Session table / Clerk session API | New story |

### B) Onboarding & Scope-Setting

| ID | User Story | Priority | Backend | Notes |
| --- | --- | --- | --- | --- |
| US-01-B | As a new user, I would like the landing page to state what Jurix does and does not do, and to accept the "research, not legal advice" terms before my account is created, so that I know its limits before relying on it. | High | Static page + `terms_versions` table + acceptance record | Supports UPL boundary (NFR-14) |
| US-02-B | As a new user, I would like a skippable walkthrough on first login and clickable example queries on every empty screen, so that I know how to start a search and upload a contract. | Medium | Onboarding-complete flag on user record; frontend | Merges former US-02-B, US-03-B |

### C) Jurisdiction & Research Intake

| ID | User Story | Priority | Backend | Notes |
| --- | --- | --- | --- | --- |
| US-01-C | As a user, I would like every search to be scoped to a jurisdiction and an issue category, using my profile default unless I override it for a single search, so that results never come from the wrong place or area of law. | High | FastAPI `/intake` → PostgreSQL query record; jurisdiction + category applied as retrieval metadata filters | Merges former US-01a-C, US-02-C |
| US-02-C | As a user, I would like to describe my situation in 20–2,000 characters of plain language and see the key facts Jurix extracted before the search runs, so that I can start without legal terminology and correct anything it misread. | High | LLM structured extraction (JSON schema) → intake record | Former US-01b-C, rewritten with objective criteria |

### D) Legal Research & Case Law

| ID | User Story | Priority | Backend | Notes |
| --- | --- | --- | --- | --- |
| US-01-D | As a user, I would like court opinions from my jurisdiction to be searchable in Jurix, so that answers are grounded in real case law. | High | Ingestion scripts → PostgreSQL + pgvector | Part 1 of former US-04-D |
| US-02-D | As a user, I would like federal and state statutes to be searchable in Jurix, so that answers can cite the written law, not only court cases. | High | Ingestion scripts (govinfo / U.S. Code / state sources) → PostgreSQL + pgvector | Part 2 of former US-04-D |
| US-03-D | As a user, I would like each result to show its source name and the date the corpus was last refreshed, and the corpus to update at least monthly, so that I can judge whether the law I'm reading is current. | High | Celery beat scheduled job; `corpus_runs` table | Part 3 of former US-04-D; NFR-13 |
| US-04-D | As a user, I would like Jurix to retrieve the statutes and cases most relevant to my described situation, so that every explanation is based on the right law. | High | FastAPI + LlamaIndex hybrid retrieval (pgvector + keyword) | Former US-01-D (retrieval half) |
| US-05-D | As a user, I would like a plain-language answer of at most 200 words explaining what the retrieved law says about my situation, with a clickable citation on every sentence, so that I understand the law without legal training and can see where each statement came from. | High | Generator model required to attach source IDs per sentence | Merges former US-01-D (generation half), US-02-D |
| US-06-D | As a user, I would like every citation to be checked against the source it points to before I see it, so that I'm never shown a claim its cited source doesn't support. | High | Validation step between generator output and API response | New story split from former US-02-D; NFR-12 |
| US-07-D | As a user, I would like to click a citation and see the exact source excerpt in a visually separate quote block with a link to the full text, so that I can verify the explanation and tell source text apart from AI-written text. | High | FastAPI `/sources/{id}`; API returns structured `generated_explanation` and `source_excerpt` fields | Merges former US-03-D, US-06-H |
| US-08-D | As a user, I would like each case in my results to show a summary of at most 60 words with court, date, and jurisdiction, so that I can scan results before opening them. | Medium | Precomputed summaries (Celery job at ingestion) | Former US-06-D |
| US-09-D | As a user, I would like to ask up to 10 follow-up questions under a result, where each follow-up re-searches the legal corpus using my original facts plus the new question, so that I can dig deeper without re-entering my situation and every follow-up answer is still cited. | Medium | `/research/query` with `parent_query_id`; thread table | Former US-05-D, rewritten: follow-ups are retrieval-grounded, cited, and persisted, unlike default LLM chat |
| US-10-D | As a user, I would like to select exactly two jurisdictions and see a side-by-side table of how each treats my issue, so that I understand the differences if I'm moving or my dispute crosses state lines. | Medium | Parallel retrieval across two jurisdiction filters | Former US-07-D with defined acceptance criteria |
| US-11-D | As a user, I would like to choose between "Simple" and "Detailed" explanations, so that answers match my comfort with legal language. | Medium | Prompt variant passed to generator model | Former US-09-A, moved to this section |
| US-12-D | As a user I would like to have research alerts/saved searches that lets me save a query and receive updates when new relevant cases or laws appear so I can stay up to date on my legal work | Medium |  | New story |
| US-13-D | As a user I would like to build a timeline in my case and record events, dates, communications, and documents chronologically within a matter, and see how different laws may have affected my case in different periods of time. | Medium |  | New Story |

### E) Contract / Document Analysis

| ID | User Story | Priority | Backend | Notes |
| --- | --- | --- | --- | --- |
| US-01-E | As a user, I would like to upload a PDF, DOCX, or TXT file up to 20 MB, or paste up to 100,000 characters of text, with these limits shown before I choose, so that I can analyze a contract or a Terms of Service copied from a website. | High | FastAPI upload endpoint → Celery parse job | Merges former US-01-E, US-02-E |
| US-02-E | As a user, I would like my document split into individual numbered clauses, so that each term can be explained and tagged on its own. | High | Celery worker: clause segmentation | New story split from former US-03-E |
| US-03-E | As a user, I would like each clause highlighted in my document with a plain-language explanation of at most 60 words, so that I understand what I'm agreeing to before I sign. | High | Celery worker: generator model per clause |  |
| US-04-E | As a user, I would like clauses matching mandatory arbitration, auto-renewal, unilateral amendment, liability waiver, or non-compete to be labelled with that category and a one-line reason, so that I know what to look out for. | Medium | Classifier model tags risk category per clause |  |
| US-05-E | As a user, I would like to see the current processing stage and a clauses-analysed count while my document runs, and be able to leave the page without losing the job, so that I can tell it's still working. | Medium | Celery job status polling endpoint |  |
| US-06-E | As a user, I would like a list of all my uploaded documents where I can open, rename, or delete any of them, so that I can revisit past analyses and remove contracts I no longer want stored. | Medium | `GET /documents`, `DELETE /documents/{id}` (hard delete + clause rows + stored file) | Merges former US-06-E, US-07-E |
| US-07-E | As a user, I would like to ask a question about a specific clause and get an answer of at most 150 words that quotes the clause and cites relevant law in my jurisdiction, so that I get clarification in context. | Medium | Clause-scoped RAG query (reuses research pipeline) | Former US-08-E; now committed since it reuses the core RAG pipeline |
| US-08-E | As a user, I would like each risk-flagged clause to show up to 3 statutes or cases from my jurisdiction that address that type of clause, so that I can see whether the law limits it (e.g. how my state treats non-competes). | Medium | Retrieval keyed on risk category + clause text | New story; delivers the contract-to-case-law link described in Limitations |

### F) Matter Management

| ID | User Story | Priority | Backend | Notes |
| --- | --- | --- | --- | --- |
| US-01-F | As a user, I would like to save a research session or document analysis as a matter, see all my matters on a board, and edit each matter's name, description, jurisdiction, status, and tags, so that I can manage several legal situations in one place. | High | `POST` / `GET` / `PATCH /matters` | Merges former US-01-F, US-02-F, US-03-F, US-09-F |
| US-02-F | As a user, I would like to search my matters by keyword and filter them by status, tag, and jurisdiction, with archived matters hidden unless I filter for them, so that I can find past research quickly and keep my board uncluttered. | Medium | Filtered/paginated `GET /matters` with full-text index | Merges former US-04-F, US-06-F |
| US-03-F | As a user, I would like to write multiple formatted notes inside a matter, so that I can record what happened and what I plan to do. | High | Notes table linked to matter | Former US-10a-F |
| US-04-F | As a user, I would like to add research answers, cases, statutes, clauses, and uploaded documents to a matter from wherever they appear, and remove them without deleting the original, so that everything about one issue stays together. | High | Matter-source / matter-document join tables; `POST /matters/{id}/sources`, `/documents` | Merges former US-10b-F, US-11-F |
| US-05-F | As a user, I would like to bookmark a case, statute, or clause either into a specific matter or to a general saved-sources list, and pin bookmarks to the top of that list, so that key sources stay reachable. | Medium | Saved-sources table with nullable matter_id; pinned flag | Former US-05-F; Case Level Priority |
| US-06-F | As a user, I would like a timeline of activity within a matter, so that I can see how my research developed. | Medium | Event log per matter | Former US-07-F; same event log as US-01-G, filtered to one matter |
| US-07-F | As a user, I would like to export a matter as a PDF or create a read-only share link that expires, so that I can bring my research to a consultation with an attorney. | Medium | Celery PDF job; `share_links` table with token + expiry | Former US-08-F, combined with expiry/revocation |

### G) Search History & Saved Sources

| ID | User Story | Priority | Backend | Notes |
| --- | --- | --- | --- | --- |
| US-01-G | As a user, I would like to see my past searches and re-run any of them with the new results shown next to the original results, so that I can retrace what I looked into and tell whether anything changed. | Medium | Query history table; replay stored query params | Merges former US-01-G, US-02-G |
| US-02-G | As a user, I would like to delete individual history entries, clear all history, or pause history recording, so that my past legal questions are not kept in the app. | Medium | Delete / bulk delete on query history; `history_paused` flag | Former US-03-G, expanded; privacy-sensitive domain |

### H) Trust, Compliance & Safety

| ID | User Story | Priority | Backend | Notes |
| --- | --- | --- | --- | --- |
| US-01-H | As a user, I would like the "research, not legal advice" disclaimer on every results, document, and export view, and Jurix to never phrase output as a recommended legal action, so that I don't mistake the tool for a lawyer. | High | Server-side response middleware + advice-language check | Former US-01-H, adds NFR-14 guard; compliance/liability requirement |
| US-02-H | As a user whose intake mentions a deadline, court date, or eviction notice, I would like a banner recommending licensed counsel with contact details for legal aid organizations in my jurisdiction, so that I don't miss a deadline relying on self-research. | High | Urgency classifier on intake text; `legal_aid_orgs` table | Key differentiator for this domain |
| US-03-H | As a user, I would like each answer labelled High, Moderate, or Low support with a tooltip explaining the rule, so that I know how much weight to give it. | Medium | Support level computed from validated citation count + retrieval relevance scores | Condensed |
| US-04-H | As a user, I would like to rate a research answer or clause explanation thumbs up or down and choose a reason, so that the team can identify weak spots in retrieval or generation quality. | Medium | `/research/query/{id}/feedback`; admin view |  |
| US-05-H | As a user, I would like to report a technical problem through a form that automatically captures what I was doing, and see a confirmation that it was sent, so that the team can reproduce it. | Medium | Reports table; admin view |  |
| US-06-H | As a user, I would like Jurix to tell me when it cannot answer and why, so that I don't mistake silence or speculation for established law. | High | Retrieval relevance threshold + citation validation | Former US-07-H; Two cases: 
  1. No law found in jurisdiction (offer to broaden to federal).
  2. Sources found but below citation threshold. |
| US-07-H | As a Jurix team member, I would like an automated evaluation that runs the benchmark questions and sample contracts through the full pipeline, so that retrieval, citation, and readability quality are measured on every change. | High | Evaluation scripts + GitHub Actions | New story; supports NFR-12, NFR-19 |

### I) Miscellaneous

| ID | User Story | Priority | Backend | Notes |
| --- | --- | --- | --- | --- |
| US-01-I | As a user, I would like to hover over or tap an unfamiliar legal term to see a plain-language definition, so that I don't have to leave the page to look it up. | Medium | `GET /glossary/{term}`, cached in PostgreSQL | Glossary/jargon translation layer |
| US-02-I | As a user, I would like to copy any citation in Bluebook format, or copy all sources in a matter as one formatted list, so that I can paste them into my own documents. | Medium | Citation formatter | Expanded to matter-level citation list |
| US-03-I | As a user, I would like every error message to name what failed and whether retrying will help (e.g. "Upload failed: file over 20 MB. Try a smaller file."), so that I know my next step. | Medium | Standardized API error envelope |  |
| US-04-I | As a user, I would like one search box (also opened with Ctrl/Cmd+K) that finds my matters, documents, notes, and saved sources, so that I can reach any of my work from any page. | Medium | `GET /search` across user-owned tables | New story; supports NFR-09 |

---

## Non-Functional Requirements (Quality Attributes)

| ID | Requirement | Category | Notes |
| --- | --- | --- | --- |
| NFR-01 | A typical research query (intake → retrieval → generated answer) should return a result within 5–8 seconds under normal load. | Performance | Depends on hybrid retrieval (vector + keyword) and generator latency |
| NFR-02 | Contract/ToS clause analysis on a document up to ~20 pages should complete within 60 seconds. | Performance | Longer docs processed asynchronously via Celery/Redis |
| NFR-03 | Non-AI page loads and navigation should complete within 500ms. | Performance | Matter board, document list, profile pages |
| NFR-04 | The system should support at least 20–50 concurrent users without noticeable degradation. | Scalability | Realistic course-project load, not production scale |
| NFR-05 | All user data in transit must use HTTPS/TLS, and passwords/credentials must never be stored in plaintext (hashed via Auth.js/Clerk). | Security |  |
| NFR-06 | A user must only be able to view, edit, or delete their own matters, documents, and account data — enforced at the API/database layer, not just the UI. | Security | Row-level access control in PostgreSQL |
| NFR-07 | Uploaded documents must be stored encrypted at rest. | Security | Contracts often contain personal/financial details |
| NFR-08 | Legal explanations should be written at approximately an 8th–10th grade reading level by default, avoiding unexplained legal jargon. | Usability | Spot-checked with a readability score (e.g. Flesch-Kincaid) |
| NFR-09 | Any primary action (new search, upload, matter board) should be reachable from anywhere in the app within 3 clicks. | Usability |  |
| NFR-10 | The web app should meet WCAG 2.1 AA accessibility guidelines (contrast, keyboard navigation, screen-reader labels). | Usability / Accessibility |  |
| NFR-11 | The app should render correctly on the current versions of Chrome, Firefox, and Safari, on both desktop and mobile viewports. | Compatibility |  |
| NFR-12 | Every AI-generated legal explanation must include at least one traceable citation to a real source; answers without a supporting citation should be flagged or suppressed rather than shown as fact. | Accuracy / Reliability | Directly addresses hallucination risk |
| NFR-13 | The legal corpus should be refreshed from upstream sources at least monthly, with the last-updated date visible to users. | Data Freshness | Ingestion pipeline (US-01-D through US-03-D) |
| NFR-14 | Jurix must never generate advice phrased as a recommended legal course of action; output is limited to research, explanation, and source citation. | Compliance / UPL | Unauthorized practice of law boundary |
| NFR-15 | The system should target 95% uptime during active development/demo periods. | Availability | Academic deployment target, not a production SLA |
| NFR-16 | Background jobs should be retried automatically on failure, up to 3 attempts, before surfacing an error to the user. | Reliability | Celery + Redis task queue |
| NFR-17 | User-uploaded documents and account data should be deletable on request, with deletion completed within 24 hours. | Privacy | Basic data-rights compliance |
| NFR-18 | Application errors and failed model calls should be logged with enough context to debug, without logging document contents or query text. | Observability / Privacy |  |
| NFR-19 | Core backend logic (retrieval, citation validation, access control) should have automated test coverage of at least 60%. | Maintainability |  |
| NFR-20 | Jurix must state, wherever case results are displayed, that it does not verify whether a cited case has been overruled or superseded. | Compliance / UPL | Treatment-status checking is iceboxed |

---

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

![UML Interactions between components (high level)](images/interactions_between_components_(high_level).png)

UML Interactions between components (high level)

## State Diagram

### Uploaded document

The states match the `DocumentStatus` enumeration in Figure 3, plus Deleted. Processing is a composite state because the worker moves through three internal stages, which is what the progress display in US-05-E shows. A failed attempt goes to Retrying and re-enters the queue until the third attempt is used (NFR-16). Only Complete and Failed documents can be deleted by the user (US-06-E).

![image.png](images/image.png)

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
- Option 2: Ingest, chunk, and embed the data on a monthly basis into our own law database, then search that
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
- Option 2: Auth.js/Clerk

*Choice:* Option 2

*Justification:* We should never store passwords ourselves (NFR-05), and both providers include OAuth, email verification, password reset, and session handling. The server only depends on verified tokens, so the final pick can be made at setup.

---

# Design Details

## Class diagrams

### Accounts, Matters, and Saved Work

![image.png](images/image%201.png)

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

![2.png](images/2.png)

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

![image.png](images/image%202.png)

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

![Request Path — Support Services.png](images/Request_Path__Support_Services.png)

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

![image.png](images/image%203.png)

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

![Sign-up, verification, and first sign-in](images/image%204.png)

Sign-up, verification, and first sign-in

### Save to a matter, add notes, export or share

Covers US-01-F, US-03-F, US-04-F, US-06-F and US-07-F. Every matter read first checks the owner in PostgreSQL (NFR-06). Note bodies go to the NoSQL store. Export is a background job because a PDF can pull many answers and notes together. A visitor who opens the share link sees a read-only view until it expires or is revoked.

![Save to a matter, add notes, export or share](images/save_to_matter.png)

Save to a matter, add notes, export or share

### Research query, from intake to validated answer

This diagram covers US-01-C, US-02-C, US-04-D, US-05-D, US-06-D, US-03-H and US-06-H. The two "cannot answer" exits are the cases required by US-06-H.

![Research query, from intake to validated answer](images/Research_query_from_intake_to_validated_answer.png)

Research query, from intake to validated answer

### Monthly Corpus Refresh

Covers US-01-D, US-02-D, US-03-D and NFR-13. The scheduler triggers one job per month; the worker pulls each source, embeds the chunks through Purdue GenAI, and upserts them into the Law database. If a step fails after 3 attempts, the run is marked failed and the previous data stays in place, so users never lose searchable law.

![Monthly corpus refresh](images/image%205.png)

Monthly corpus refresh

## Navigation Flow + UI Mockup

### Page-to-page navigation

Every primary action (new search, upload, matter board) is one click from the main page, which satisfies NFR-09 (three clicks from anywhere).

![Navigation flow](images/image%206.png)

Navigation flow

### UI Mockups (AI prompted)

> “Using the context of Jurix, make a UI mockup of all the functionality and navigation that we described” 
***NOTE*: *This document and important designs were provided as reference***
> 

#### Research Home

![image.png](images/image%207.png)

#### Matter Board Dashboard

![Screenshot 2026-09-24 at 5.24.21 PM.png](images/Screenshot_2026-09-24_at_5.24.21_PM.png)

### Individual Matter View

![Screenshot 2026-09-24 at 5.24.38 PM.png](images/Screenshot_2026-09-24_at_5.24.38_PM.png)

#### Upload Contracts

![Screenshot 2026-09-24 at 5.25.07 PM.png](images/Screenshot_2026-09-24_at_5.25.07_PM.png)