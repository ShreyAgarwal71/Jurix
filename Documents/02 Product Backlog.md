# 02 Product Backlog Group 8 • Jurix

## Team Members

Shrey Agarwal, Khue Pham, Noah Pien, Rachel Rafik

## Problem Statement

Today, many people do not have in-depth legal knowledge or know their rights when navigating everyday situations like housing disputes, workplace issues, or contracts they're asked to sign. Many professional tools like Westlaw and LexisNexis are built for practicing attorneys and government officials, making both pricing and accessibility out of reach for the common person. Jurix's goal is to make law a more accessible domain while maintaining the accuracy needed to navigate any legal troubles a user may have.

## Background Info

**Audience:** Jurix is for everyday people without legal training: tenants, employees, or anyone asked to sign a contract or Terms of Service they don't fully understand. It can also be for people in the legal field looking to organize their materials and research more on a case.

**Similar Platforms:** Professional tools like Westlaw and LexisNexis offer case law and statute search. Consumer contract tools (e.g. ToS-summarizing browser extensions) exist too, but are narrower in scope.

**Limitations:** Westlaw and LexisNexis are priced and designed for attorneys and institutions, putting them out of reach for the average person. ToS summarizers only handle the document in front of them and don't connect it to broader case law. Jurix ties contract analysis, case law research, and organized "matter" tracking together in one citation-grounded tool.

---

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

## Icebox / Future Considerations

- Multi-language support for non-English speakers
- Attorney referral/marketplace integration for cases beyond self-service scope
- Native mobile app
- Deadline/reminder notifications tied to a matter (e.g. court filing dates, response windows)
- Team/shared matters for households or small businesses
- Browser extension that analyzes a ToS in place on any website
- Support for non-U.S. jurisdictions
- Accessibility support such as dyslexic font, text resizing, text to speech, color inversion/ color blindness filter
- Share boards to other users of the site (like Google Drive folder sharing)
- Advanced legal search: allow searches by case name, citation, judge, court, date range, statute section, or Boolean operators
- Personal legal timeline: let users record events, dates, communications, and documents chronologically within a matter.
- Contract comparison / redlining: compare two versions of a contract and explain meaningful clause changes.
- Case-law comparison view: compare multiple cases side-by-side by facts, holding, jurisdiction, and outcome.
- Research alerts / saved searches: let users save a query and receive updates when new relevant cases or laws appear. Maybe a newsletter like feature
- Case treatment badges: show whether a cited case is still good law, overruled, or superseded, with the status source and last-checked date. Requires reliable treatment data; deferred because partial coverage risks showing a case as good law when it isn't.
- Calendar integration: sync important matter deadlines or events with Google/Apple/Outlook calendars. This could build on the deadline/reminder item above.