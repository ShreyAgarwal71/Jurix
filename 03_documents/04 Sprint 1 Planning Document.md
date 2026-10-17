# 04 Sprint 1 Planning Document Group 8 • Jurix

[Gantt.pdf](gantt/Sprint_1.pdf)

## Team Members

Shrey Agarwal, Khue Pham, Noah Pien, Rachel Rafik

## 1. Sprint Overview

Sprint 1 runs for three weeks, from 09/28/2026 to 10/19/2026. Our goal is one connected research flow, grounded in citations: a user signs up, accepts the "research, not legal advice" terms, picks a jurisdiction and issue category, describes their situation, and gets a plain-language answer whvose every sentence cites real, validated case law or statutes they can open.

We build the core of that flow as four independent tracks, each owned end to end (backend + its own frontend page) by one person:

| Track | Owner | What it delivers by 10/19 |
| --- | --- | --- |
| Accounts, source view, trust | Khue Pham | Sign up / log in / reset, source excerpt view, advice-language check, corpus refresh date |
| Case law + retrieval | Rachel Rafik | Ingested case law, hybrid vector + keyword retrieval, results page |
| Statutes + answer generation | Noah Pien | Ingested statutes, cited ≤200-word answer, citation validation, answer page |
| Onboarding + intake | Shrey Agarwal | Landing page and terms, jurisdiction/category intake, LLM fact extraction |

Each person plans about 10 hours per week (30 hours for the sprint, 120 for the team). Jurix is planned as three 3-week sprints; Section 3 shows which backlog stories go to Sprint 2 and Sprint 3.

### Scrum master and meetings

- **Scrum master (team leader):** Rachel Rafik
- **Standups:** every Wednesday and Saturday, about 15 minutes: what each person finished, what's next, and any blockers
- **Sprint planning:** at the start of the sprint (09/28), including a kickoff where the team agrees on the shared API contracts (T-41)
- **Sprint review and retrospective:** at the end of the sprint (10/19), demoing the connected flow

### Risks and challenges

- **LLM and API work is the hardest and least predictable.** Ingestion, retrieval, answer generation, and fact extraction depend on outside data sources and model output. Each has a dedicated owner and the largest hour blocks.
- **We depend on each other's output.** To avoid blocking one another or causing merge conflicts, each person works in their own files, tables, and routes each week, and builds against agreed JSON contracts with mock data. Dependencies only cross from one week to the next. For example, Rachel's Week 2 retrieval uses the case law and statutes ingested in Week 1.
- **One integration point.** In the final days of Week 3, the mocks are swapped for the real services (extraction → retrieval → generation → source view), checked by the end-to-end test (T-53). A delay in one track can show up here, so we check on it at the Wednesday and Saturday standups.
- **Data source limits.** Public case law and statute sources can rate-limit or change format. Sprint 1 ingests one state plus federal law to keep this manageable.
- **Reduced scope for two stories.** US-03-D ships the refresh date display but not the monthly automatic refresh job, and US-06-D ships a basic citation check. The remaining work for both is in the Sprint 2 backlog.

## 2. Current Sprint Detail

### 2.1 User stories in this sprint

| ID | User Story | Priority | Owner(s) |
| --- | --- | --- | --- |
| US-01-A | As a new or returning user, I would like to create an account with my email and password, verify my email, log in, reset a forgotten password, and log out, so that my research and matters are saved under my own profile and cannot be opened by anyone else on a shared device. | High | Khue |
| US-01-B | As a new user, I would like the landing page to state what Jurix does and does not do, and to accept the "research, not legal advice" terms before my account is created, so that I know its limits before relying on it. | High | Shrey |
| US-01-H | As a user, I would like the "research, not legal advice" disclaimer on every results, document, and export view, and Jurix to never phrase output as a recommended legal action, so that I don't mistake the tool for a lawyer. | High | Khue, Shrey (combined with 3D) |
| US-01-C | As a user, I would like every search to be scoped to a jurisdiction and an issue category, using my profile default unless I override it for a single search, so that results never come from the wrong place or area of law. | High | Shrey |
| US-02-C | As a user, I would like to describe my situation in 20–2,000 characters of plain language and see the facts Jurix extracted before the search runs, so that I can start without legal terminology and correct anything it misread. | High | Shrey |
| US-01-D | As a user, I would like court opinions from my jurisdiction to be searchable in Jurix, so that answers are grounded in real case law. | High | Rachel |
| US-02-D | As a user, I would like federal and state statutes to be searchable in Jurix, so that answers can cite the written law, not only court cases. | High | Noah |
| US-03-D | As a user, I would like each result to show its source name and the date the corpus was last refreshed, and the corpus to update at least monthly, so that I can judge whether the law I'm reading is current. *(Sprint 1: source name and refresh date display; monthly auto-refresh job in Sprint 2.)* | High | Khue |
| US-04-D | As a user, I would like Jurix to retrieve the statutes and cases most relevant to my described situation, so that every explanation is based on the right law. | High | Rachel |
| US-05-D | As a user, I would like a plain-language answer of at most 200 words explaining what the retrieved law says about my situation, with a clickable citation on every sentence, so that I understand the law without legal training and can see where each statement came from. | High | Noah |
| US-06-D | As a user, I would like every citation to be checked against the source it points to before I see it, so that I'm never shown a claim its cited source doesn't support. *(Sprint 1: basic existence and support check; deeper semantic validation in Sprint 2.)* | High | Noah |
| US-07-D | As a user, I would like to click a citation and see the exact source excerpt in a visually separate quote block with a link to the full text, so that I can verify the explanation and tell source text apart from AI-written text. | High | Khue |

*US-01-C note: saving a profile default jurisdiction needs the settings page (US-04-A, Sprint 2), so in Sprint 1 the user picks the jurisdiction and category on each search.*

### 2.2 Tasks and acceptance criteria by user story

Every task has one owner and an hour estimate, and every story includes at least one testing task. Dates for each task are in the Gantt chart (2.4).

#### NEW SPLIT: US-01-A-01: Account creation and verification (7.5 hrs, Khue)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-01 | Build signup and login endpoints (Auth.js/Clerk, email + password) and the users table (id, email, password hash, email_verified, created_at) | Khue | 5 |
| T-04 | Frontend: signup, login, and reset-password pages plus a logged-in shell page with a logout button | Khue | 2.5 |

#### NEW SPLIT: US-01-A-02: Password Reset, Logout, and Route Protection (6 hrs, Khue)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-02 | Add email verification tokens, forgot/reset password endpoints, logout (session invalidation), and route-protection middleware | Khue | 5 |
| T-03 | Unit tests: signup validation, duplicate email, correct/incorrect login, no user enumeration, expired verify/reset tokens | Khue | 0.5 |
| T-05 | Integration tests: full signup → verify → login → logout flow; protected route returns 401 when logged out | Khue | 0.5 |

**Acceptance criteria**

1. Given a new email that is not registered, when I submit it with a password that meets the password rules, then an unverified account is created and a verification email is sent.
2. Given an email that is already registered, when I try to sign up with it, then signup is refused with a message that does not reveal whether the account exists.
3. ~~Given I received a verification email, when I open the link before it expires, then my account is marked verified; when I open an expired or used link, then I see an error and a button to resend it.~~
Given I received a verification email, when I enter the code in the email before it expires, then my account is marked verified; when I enter an expired or used code, then I see an error and a button to resend it.
4. Given a verified account, when I log in with the correct email and password, then I am taken to my logged-in page; when I use a wrong password, then I see "email or password incorrect" and stay logged out.
5. ~~Given I forgot my password, when I request a reset and submit a new password through the emailed link, then my password changes and the reset link stops working.~~
Given I forgot my password, when I request a reset and enter the correct code from the email, I can submit a new password, then my password changes.
6. Given I am logged in, when I click Log out, then my session ends and opening any protected page sends me to the login page.
7. Given I am not logged in, when a request is made to a protected API route, then the server returns 401, even if the request bypasses the UI.

#### NEW COMBINED: US-01-B and US-01-C: Jurisdiction and issue-category scoping and Landing page and terms acceptance (8 hrs, Shrey)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-42 | Landing page stating what Jurix does and does not do; terms checkbox gating signup; terms_versions table + acceptance record | Shrey | 4 |
| T-43 | Tests: signup blocked without acceptance; acceptance stored with version + timestamp; re-prompt on a new version | Shrey | 0.5 |
| T-45 | Jurisdiction + issue-category selectors and POST /intake that validates and saves both on the query record | Shrey | 3 |
| T-46 | Unit tests: search blocked without both fields, unsupported jurisdiction rejected, values persisted | Shrey | 0.5 |

**Acceptance criteria**

1. Given I am a first-time visitor, when I open the landing page, then I see what Jurix does and a clear statement that it does not give legal advice, before any signup button.
2. ~~Given I try to create an account through the API without accepting the terms, when the request reaches the server, then it is rejected and no account is created.~~
    
    Given I am on the sign-up form, when I have not ticked the terms box, then “Create account” stays disabled and no account is created; ticking the box enables it.
    
3. ~~Given I accept the terms and sign up, when my account is created, then an acceptance record is saved with my user id, the terms version, and the time.~~
Given I accept the terms and complete signup, when my account is created, then I can log in and access Jurix.
4. ~~Given the terms change to a new version, when I next log in, then I must accept the new version before I can continue.~~
    
    Given the research terms have a version, when I open /terms, then I see the version number and, for an account that has accepted it, “Current terms accepted”; an account without an acceptance of the current version sees the checkbox and “Accept and continue” and cannot use research until it accepts.
    
5. Given I start a new search, when I have not chosen both a jurisdiction and an issue category, then the Search button stays disabled and I see which field is missing.
6. ~~Given I choose a jurisdiction and an issue category, when I submit, then both values are saved on the query record.~~
    
    Given I choose a jurisdiction and an issue category and save my request, when the saved request is shown, then its scope line shows both choices (“Scope: Indiana + federal law · Housing”) and the results page carries the same scope in its heading.
    
7. Given a search was scoped to one jurisdiction, when retrieval runs, then only sources tagged with that jurisdiction (or federal law) are returned.

#### US-01-H: Disclaimer on every view and no advice language (6.5 hrs, Khue and Shrey)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-44 | Build the reusable DisclaimerBanner component used by every results/document/export view | Shrey | 1 |
| T-09 | Server-side advice-language check middleware that flags directive phrasing ("you should", "file a claim") before responses are returned | Khue | 3.5 |
| T-10 | Wire the shared disclaimer banner into the results, answer, and source views | Khue | 1 |
| T-11 | Unit tests: directive phrases flagged, neutral text passes, banner present on every covered view | Khue | 1 |

**Acceptance criteria**

1. Given I am on the results, answer, or source view, when the page loads, then the "research, not legal advice" disclaimer is visible without scrolling or clicking.
2. ~~Given the disclaimer text is changed once in the shared component, when I open any covered view, then the new text appears everywhere.~~
    
    Given the results, answer and source views, when each loads, then the same disclaimer banner with the same wording appears on all three (one shared banner).
    
3. ~~Given a generated answer contains a directive phrase such as "you should" or "file a claim", when it passes through the server, then it is flagged and rewritten or held back before I see it.~~
    
    Given a generated answer, when it passes through the server, the returned answer does not contain any directive phrase such as “you should” or “file a claim”. 
    
4. ~~Given a generated answer only explains what the law says, when it passes through the server, then it is returned unchanged.~~
Given a generated answer only explains what the law says, when it passes through the server, then it is returned unchanged, and the frontend displays that the answer was not flagged.
5. Given I open a covered view on a phone-sized screen, when the page loads, then the disclaimer is still visible and readable.

#### NEW SPLIT STORY: US-02-C-01: Situation description and returns (7.5 hrs, Shrey)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-47 | Situation textarea with live 20–2,000 character counter and an editable "extracted facts" review step, wired to an endpoint | Shrey | 3.5 |
| T-48 | Frontend tests: character limits enforced; edited facts are what gets submitted | Shrey | 0.5 |
| T-51 | Edge cases: vague input, malformed output fr, timeouts; one automatic retry, then a clear error state | Shrey | 3.5 |

**Acceptance criteria**

1. Given I am typing my situation, when the text is under 20 or over 2,000 characters, then submitting is blocked and the live counter shows why.
2. Given I submit a description of 20–2,000 characters, when extraction finishes, then I see the facts Jurix extracted before any search runs.
3. Given the extracted facts are shown, when I edit or delete a fact and continue, then my corrected facts, not the original model output, are sent to the search.

#### NEW SPLIT STORY: US-02-C-02: Fact extraction (9 hrs, Shrey)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-50 | Validate LLM output against the JSON schema before returning it | Shrey | 2.5 |
| T-52 | Unit tests: schema-valid output for sample inputs, invalid output rejected, retry and timeout paths | Shrey | 1 |
| T-49 | Real extraction service: LLM call with JSON-mode output matching the mock's contract | Shrey | 5.5 |

**Acceptance criteria**

1. ~~Given the model returns output that does not match the facts schema, when the server checks it, then it retries once, and if it fails again I see an error instead of made-up facts.~~
Given a situation description of 20 to 2,000 characters that states what happened with at least one specific amount or date, when extraction finishes, then Jurix shows the extracted facts for review before any search runs, each numbered, each 1 to 500 characters long and editable on the page.
2. ~~Given extraction takes longer than the timeout, when the limit is reached, then I see a message saying extraction failed and that I can try again.~~
Given a situation description containing a specific amount or date, when extraction succeeds, then the displayed facts preserve that amount or date without changing it.
3. Given a very vague description (for example, "help with my landlord"), when extraction runs, then Jurix asks me to add detail instead of inventing facts.

#### US-01-D: Searchable case law (14.5 hrs, Rachel)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-15 | Case-law ingestion script: fetch and parse court opinions for one jurisdiction (e.g. CourtListener) | Rachel | 5.5 |
| T-16 | Split opinions into token chunks of about 500–1,000 with metadata (court, date, case name, citation, URL) | Rachel | 2 |
| T-17 | Embed chunks and upsert into case_law_chunks (pgvector); log each run to corpus_runs | Rachel | 3 |
| T-18 | Unit tests: parser skips malformed documents, chunk sizes and metadata correct | Rachel | 0.5 |
| T-19 | Make ingestion idempotent (re-running does not duplicate documents) | Rachel | 1 |
| T-20 | Frontend: /admin/case-law-status page showing document count, jurisdictions, last run, sample titles | Rachel | 2 |
| T-21 | Tests: upsert and dedupe behavior; status endpoint counts match the database | Rachel | 0.5 |

**Acceptance criteria**

1. Given the ingestion script runs for the chosen jurisdiction, when it finishes, then real court opinions are stored in case_law_chunks with jurisdiction, court, date, case name, citation, and source URL.
2. ~~Given a source document is malformed, when ingestion reaches it, then it is logged and skipped and the rest of the run continues.~~
Given a sample opinion is malformed (no text, no case name, or no decision date), when I run it through the ingestion check on /admin/case-law-status, then the page shows “Skipped: <reason>”, and running all samples shows the malformed ones skipped while the valid ones still produce their chunks with court, date, citation and URL.
3. ~~Given the same opinions are ingested twice, when the second run finishes, then no duplicate documents exist.~~
    
    Given opinions from more than one court are stored, when I open /admin/case-law-status, then I see each court with its own opinion count and last run time.
    
4. Given ingestion finished, when I open /admin/case-law-status, then I see the document count, jurisdictions covered, last run time, and five sample case titles.
5. ~~Given ingestion finished, when a test query is run directly against case_law_chunks, then it returns relevant opinions with their correct citations.~~
    
    Given ingestion finished, when I type a query into ‘Test a query (case law only)’ on /admin/case-law-status, then it returns relevant opinions with their correct citations.
    
6. ~~Given a run completes, when I check corpus_runs, then a row records the run time, corpus type (case law), and number of documents.~~
    
    Given a run completes, when I open /admin/case-law-status, then ‘Recent ingestion runs’ lists it with its finish time, its type (case law), its status and the number of opinions saved.
    

#### US-02-D: Searchable federal and state statutes (13 hrs, Noah)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-28 | Statute ingestion script: fetch and parse federal (govinfo / U.S. Code) and one state's statutes | Noah | 3.5 |
| T-29 | Chunk statutes by section with metadata (jurisdiction, title/section, effective date, URL) | Noah | 2 |
| T-30 | Embed chunks and upsert into statute_chunks (pgvector); log each run to corpus_runs | Noah | 3 |
| T-31 | Unit tests: section parsing, citation metadata, malformed input skipped and logged | Noah | 0.5 |
| T-32 | Make ingestion idempotent (re-running does not duplicate sections) | Noah | 1.5 |
| T-33 | Frontend: /admin/statute-status page showing section count, jurisdictions, last run, samples | Noah | 2 |
| T-34 | Tests: upsert and dedupe behavior; status endpoint counts match the database | Noah | 0.5 |

**Acceptance criteria**

1. ~~Given the ingestion script runs, when it finishes, then federal statutes and the chosen state's statutes are stored in statute_chunks, one or more chunks per section.~~
    
    Given I search a situation scoped to Indiana + federal law, when the results page loads, then Indiana Code sections appear among the results, each labeled “Statute” with its code citation (for example Ind. Code § 32-31-3-12), alongside any court opinions.
    
2. ~~Given a statute section is stored, when I look at its record, then it has its jurisdiction, code title and section number, effective date, and source URL.~~
    
    Given a question scoped to federal law only, when I click “Run benchmark” on /admin/retrieval-benchmark, then that question’s “Top 5 found” column lists U.S. Code sections, so federal statutes are searchable too.
    
3. ~~Given a section is malformed or missing its section number, when ingestion reaches it, then it is logged and skipped.~~
    
    Given a statute section is in the corpus, when I open its source page, then I see its jurisdiction, its code title and section number (for example “Title 32 (PROPERTY) · Section 32-31-3-12”), and a link that opens the section at its original source.
    
4. ~~Given the same statutes are ingested twice, when the second run finishes, then no duplicate sections exist.~~
    
    Given a statute’s source states an effective date, when I open its source page, then the page shows that date (for example “Effective 2016-01-01”); given the source states none, the page says “No effective date stated by the source” rather than a guessed or default date. (A “current through” statement for each source moves to Sprint 2.)
    
5. Given ingestion finished, when I open /admin/statute-status, then I see the section count, jurisdictions covered, last run time, and sample sections.
6. ~~Given both corpora are loaded, when I query the data, then statute chunks are labeled as statutes and never mixed up with case law.~~
    
    Given I open a citation that points to a statute, when its source page loads, then it is labeled “Statute” and shows the statute’s title and citation rather than presenting it as a court opinion.
    

#### NEW COMBINED: US-03-D & US-07-D: Source name and last-refreshed date and Click a citation to see the exact source excerpt (11 hrs, Khue)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-12 | Show source name and "corpus last refreshed" date on results and source views, read from corpus_runs | Khue | 2 |
| T-13 | Unit tests: latest run date shown, fallback text when no run is recorded | Khue | 0.5 |
| T-06 | Build GET /sources/{id} returning full text + metadata (title, citation, jurisdiction, date, source URL) from the case-law and statute tables | Khue | 3.5 |
| T-07 | Frontend: quote-block source view, visually separate from AI text, with a "view full text" link and a 404 state | Khue | 2 |
| T-08 | Unit tests: valid id, unknown id (404), case vs statute metadata, component renders excerpt and link | Khue | 0.5 |
| T-14 | Integration: link the answer page's citation markers to the source view using real source ids | Khue | 2.5 |

**Acceptance criteria**

1. Given I am viewing search results or source view, when each result is shown, then it displays its source name (for example, the court or code it came from) and “Corpus last refreshed on [date]" taken from the latest corpus_runs entry.
2. Given case law and statutes were refreshed on different dates, when I view a result, then the date shown matches that result's corpus. If no ingestion run has been recorded, the page displays “Refresh date unavailable” instead of a blank or incorrect date.
3. ~~Given a new ingestion run finishes, when I reload the page, then the new date appears without any code change.~~
    
    Given a newer ingestion run has finished for a corpus, when I reload a result or source page from that corpus, then ‘Corpus last refreshed on’ shows that run’s date without any code change.
    
4. Given an answer with citations, when I click a citation, then the exact source excerpt appears in a quote block that looks different from the AI-written text.
5. Given a citation excerpt is displayed, the excerpt matches the exact source text that was validated, and a link to the full opinion or relevant statute section is provided below it.
6. ~~Given a source id that does not exist, when GET /sources/{id} is called, then it returns 404 and the page shows "Source not found" instead of a blank panel.~~
    
    Given a source id that does not exist, when I open its source page, then the page shows ‘Source not found’ instead of a blank panel.
    
7. Given the source is a case or a statute, when the excerpt view opens, then it shows the matching details (court and date for cases; code and section for statutes).

*Sprint 1 scope: the date reflects manual ingestion runs. The scheduled monthly refresh job (NFR-13) is in the Sprint 2 backlog.*

#### US-04-D: Retrieve the most relevant statutes and cases (15 hrs, Rachel - 1, Shrey)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-22 | Retrieval: pgvector cosine-similarity search filtered by jurisdiction | Rachel | 3.5 |
| T-23 | Retrieval: Postgres full-text keyword search over case law and statutes | Rachel | 3.5 |
| T-24 | Merge vector + keyword results with rank fusion behind POST /research/retrieve (agreed contract shape) | Rachel | 3 |
| T-25 | Add minimum relevance threshold and an explicit "no relevant results" response | Rachel | 2 |
| T-26 | Frontend: /research/results page listing hits with title, snippet, source type, and score | Rachel | 3 |
| T-27 | Unit tests + 10-query benchmark: jurisdiction filter respected, stable ranking, empty-result case | Rachel | 1 |

**Acceptance criteria**

1. ~~Given a scoped query with extracted facts, when retrieval runs, then it returns ranked results from both case law and statutes, combining vector and keyword search.~~
Given retrieval returns results, when I open /research/results, each hit shows how it was found (by meaning, by matching words, or both) with its rank in each search.
2. Given a query scoped to one state, when results come back, then every result is from that state or federal law.
3. Given no source scores above the relevance threshold, when retrieval runs, then it returns an explicit "no relevant results" response instead of weak matches.
4. Given the same query is run twice on an unchanged corpus, when results come back, then they are in the same order.
5. ~~Given the 10 benchmark questions, when the test suite runs, then at least 8 have a known relevant source in the top 5 results.~~
Given I open /admin/retrieval-benchmark and click “Run benchmark”, when it finishes, then I see each of the 10 questions with its expected source, the rank it was found at, pass/fail, and a total of at least 8/10.
6. Given retrieval finishes, when I open /research/results, then I see each hit's title, a short snippet, whether it is a case or statute, and its score.

#### US-05-D: Plain-language answer with a citation on every sentence (10 hrs, Noah)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-35 | Prompt template + LLM call producing structured {sentence, citations[]} output from a mock retrieval fixture | Noah | 6 |
| T-36 | Enforce the 200-word limit and suppress any sentence without a citation | Noah | 1 |
| T-37 | Unit tests with fixed fixtures: word limit, every sentence cited, malformed LLM output handled | Noah | 1 |
| T-38 | Frontend: /research/answer page showing the answer with numbered, clickable citation markers | Noah | 3 |

**Acceptance criteria**

1. Given retrieved sources for my situation, when the answer is generated, then it is 200 words or fewer.
2. Given a generated answer, when I read it, then every sentence has at least one citation marker linked to a retrieved source.
3. ~~Given the model produces a sentence with no supporting source, when the answer is assembled, then that sentence is removed rather than shown as fact.~~
    
    Given answer generation succeeds, when I open /research/answer, then the answer is shown as a paragraph of complete sentences in plain text, with no JSON, field names or model markup on screen.
    
4. ~~Given the model returns malformed output, when the server parses it, then it retries once and otherwise shows an error instead of a broken answer.~~
Given an answer is shown, when I look at the Sources list under it, then each cited source is listed once with its citation and title, under the same number its markers use, even when several sentences cite it.
5. Given the answer is shown on /research/answer, when I click a citation number, then it opens that source.
6. ~~Given a typical answer, when its readability is scored, then it is at about an 8th–10th grade reading level (NFR-08).~~
    
    No sentence contains a statute number, case name or citation in its text; the legal references are the numbered markers
    

#### US-06-D: Citations checked against their sources (6 hrs, Noah)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-39 | Citation validation step: each cited source id exists and its text supports the sentence (keyword overlap or one judge call) | Noah | 5 |
| T-40 | Unit tests: supported, unsupported, and missing-source citations; validator error fails safe | Noah | 1 |

**Acceptance criteria**

1. ~~Given a generated answer, when it is validated, then every citation is checked before the answer is returned to me.~~
2. ~~Given a citation points to a source id that does not exist, when validation runs, then that citation and its sentence are removed.~~
3. ~~Given a cited source does not support its sentence, when validation runs, then the sentence is removed or flagged, never shown as supported.~~
4. ~~Given every citation passes, when validation runs, then the answer is returned unchanged.~~
5. ~~Given the validator itself fails (for example, a database error), when the answer is processed, then it is not shown as validated and I see an error instead.~~

1. Given a generated answer, when it is shown on the answer page, then every sentence has at least one citation marker, and no sentence appears without one (a sentence the model wrote without a source is left out).
2. Given an answer is shown, when I look at the Sources list under it, then every citation number used in the answer appears there with that source’s citation and title, so every cited source exists.
3. Given an answer is shown, when I compare its Sources list with the results page it was generated from, then every cited source is one of those search results; nothing is cited from outside them.
4. Given an answer is shown, when I read the Sources list, then each source carries “Checked: supports the cited sentence”, meaning its citations passed the support check before the answer was shown; a sentence whose cited source does not support it is not shown.
5. Given an answer is shown, when I click a citation marker, then it opens the exact source text that sentence was checked against.

*Sprint 1 scope: an existence check plus a lightweight support check. Deeper semantic validation is in the Sprint 2 backlog.*

#### Shared tasks (not tied to one story)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-41 | Write the shared API contract doc: JSON shapes for intake, extraction, retrieval, and generation responses, agreed at the kickoff | Shrey | 3.5 |
| T-53 | End-to-end test: intake → extraction → retrieval → generation → validation → source view, run after the mocks are replaced | Shrey | 1 |

### 2.3 Workload summary

The table shows each person's hours by week and the stories they cover.

| Team member | Week 1 (09/28–10/04) | Week 2 (10/05–10/11) | Week 3 (10/12–10/19) | Total hours |
| --- | --- | --- | --- | --- |
| Khue Pham | US-01-A backend + tests (10) | US-01-A frontend, US-07-D source view (10) | US-01-H, US-03-D, citation linking (10) | 30 |
| Rachel Rafik | US-01-D ingestion (10) | US-01-D status page, US-04-D search (10) | US-04-D ranking, results page, benchmark (10) | 30 |
| Noah Pien | US-02-D ingestion (10) | US-02-D status page, US-05-D generation (10) | US-05-D answer page, US-06-D validation (10) | 30 |
| Shrey Agarwal | API contracts, US-01-B, banner, US-01-C (10) | US-01-C tests, US-02-C intake UI + extraction (10) | US-02-C hardening, end-to-end test (10) | 30 |
| **Team** | **40** | **40** | **40** | **120** |

### 2.4 Gantt chart

All 53 tasks run from 09/28 to 10/19.

**Task schedule**

| Task | Story | Owner | Start | End | Hours |
| --- | --- | --- | --- | --- | --- |
| T-01 | US-01-A | Khue | 09/28 | 10/01 | 5 |
| T-02 | US-01-A | Khue | 10/01 | 10/03 | 3 |
| T-03 | US-01-A | Khue | 10/03 | 10/04 | 2 |
| T-04 | US-01-A | Khue | 10/05 | 10/07 | 3 |
| T-05 | US-01-A | Khue | 10/07 | 10/07 | 1 |
| T-06 | US-07-D | Khue | 10/07 | 10/09 | 3 |
| T-07 | US-07-D | Khue | 10/09 | 10/11 | 2 |
| T-08 | US-07-D | Khue | 10/11 | 10/11 | 1 |
| T-09 | US-01-H | Khue | 10/12 | 10/14 | 3 |
| T-10 | US-01-H | Khue | 10/14 | 10/15 | 1 |
| T-11 | US-01-H | Khue | 10/15 | 10/15 | 1 |
| T-12 | US-03-D | Khue | 10/16 | 10/17 | 2 |
| T-13 | US-03-D | Khue | 10/17 | 10/18 | 1 |
| T-14 | US-07-D | Khue | 10/18 | 10/19 | 2 |
| T-15 | US-01-D | Rachel | 09/28 | 09/30 | 4 |
| T-16 | US-01-D | Rachel | 09/30 | 10/02 | 2 |
| T-17 | US-01-D | Rachel | 10/02 | 10/04 | 3 |
| T-18 | US-01-D | Rachel | 10/04 | 10/04 | 1 |
| T-19 | US-01-D | Rachel | 10/05 | 10/05 | 1 |
| T-20 | US-01-D | Rachel | 10/05 | 10/07 | 2 |
| T-21 | US-01-D | Rachel | 10/07 | 10/07 | 1 |
| T-22 | US-04-D | Rachel | 10/07 | 10/09 | 3 |
| T-23 | US-04-D | Rachel | 10/09 | 10/11 | 3 |
| T-24 | US-04-D | Rachel | 10/12 | 10/14 | 3 |
| T-25 | US-04-D | Rachel | 10/14 | 10/15 | 2 |
| T-26 | US-04-D | Rachel | 10/16 | 10/17 | 2 |
| T-27 | US-04-D | Rachel | 10/17 | 10/19 | 3 |
| T-28 | US-02-D | Noah | 09/28 | 09/30 | 4 |
| T-29 | US-02-D | Noah | 09/30 | 10/02 | 2 |
| T-30 | US-02-D | Noah | 10/02 | 10/04 | 3 |
| T-31 | US-02-D | Noah | 10/04 | 10/04 | 1 |
| T-32 | US-02-D | Noah | 10/05 | 10/05 | 1 |
| T-33 | US-02-D | Noah | 10/05 | 10/07 | 2 |
| T-34 | US-02-D | Noah | 10/07 | 10/07 | 1 |
| T-35 | US-05-D | Noah | 10/07 | 10/11 | 6 |
| T-36 | US-05-D | Noah | 10/12 | 10/12 | 1 |
| T-37 | US-05-D | Noah | 10/12 | 10/13 | 1 |
| T-38 | US-05-D | Noah | 10/13 | 10/15 | 2 |
| T-39 | US-06-D | Noah | 10/15 | 10/18 | 4 |
| T-40 | US-06-D | Noah | 10/18 | 10/19 | 2 |
| T-41 | Shared | Shrey | 09/28 | 09/29 | 2 |
| T-42 | US-01-B | Shrey | 09/29 | 10/02 | 4 |
| T-43 | US-01-B | Shrey | 10/02 | 10/02 | 1 |
| T-44 | US-01-H | Shrey | 10/02 | 10/03 | 1 |
| T-45 | US-01-C | Shrey | 10/03 | 10/04 | 2 |
| T-46 | US-01-C | Shrey | 10/05 | 10/05 | 1 |
| T-47 | US-02-C | Shrey | 10/05 | 10/07 | 3 |
| T-48 | US-02-C | Shrey | 10/07 | 10/08 | 1 |
| T-49 | US-02-C | Shrey | 10/08 | 10/11 | 5 |
| T-50 | US-02-C | Shrey | 10/12 | 10/13 | 2 |
| T-51 | US-02-C | Shrey | 10/13 | 10/15 | 3 |
| T-52 | US-02-C | Shrey | 10/16 | 10/18 | 3 |
| T-53 | Shared | Shrey | 10/18 | 10/19 | 2 |

## 3. Backlog

These are the other 38 user stories from our Product Backlog, plus the remaining scope of US-03-D and US-06-D.

### Remaining

| ID | User Story | Priority |
| --- | --- | --- |
| US-03-D (rest) | Scheduled monthly corpus refresh job (Celery beat), completing NFR-13. | High |
| US-06-D (rest) | Deeper semantic citation validation beyond the Sprint 1 existence and support check. | High |
| US-02-A | As a user, I would like to sign in with Google, and have Jurix link it to my existing account when the Google email matches an email/password account, so that I don't end up with two separate accounts holding different matters. | High |
| US-04-A | As a user, I would like to edit my name, email, default jurisdiction, and display theme (light/dark) on one settings page, so that my account and search defaults stay current. | Medium |
| US-02-B | As a new user, I would like a skippable walkthrough on first login and clickable example queries on every empty screen, so that I know how to start a search and upload a contract. | Medium |
| US-08-D | As a user, I would like each case in my results to show a summary of at most 60 words with court, date, and jurisdiction, so that I can scan results before opening them. | Medium |
| US-09-D | As a user, I would like to ask up to 10 follow-up questions under a result, where each follow-up re-searches the legal corpus using my original facts plus the new question, so that I can dig deeper without re-entering my situation and every follow-up answer is still cited. | Medium |
| US-11-D | As a user, I would like to choose between "Simple" and "Detailed" explanations, so that answers match my comfort with legal language. | Medium |
| US-01-E | As a user, I would like to upload a PDF, DOCX, or TXT file up to 20 MB, or paste up to 100,000 characters of text, with these limits shown before I choose, so that I can analyze a contract or a Terms of Service copied from a website. | High |
| US-02-E | As a user, I would like my document split into individual numbered clauses, so that each term can be explained and tagged on its own. | High |
| US-03-E | As a user, I would like each clause highlighted in my document with a plain-language explanation of at most 60 words, so that I understand what I'm agreeing to before I sign. | High |
| US-04-E | As a user, I would like clauses matching mandatory arbitration, auto-renewal, unilateral amendment, liability waiver, or non-compete to be labeled with that category and a one-line reason, so that I know what to look out for. | Medium |
| US-05-E | As a user, I would like to see the current processing stage and a clauses-analyzed count while my document runs, and be able to leave the page without losing the job, so that I can tell it's still working. | Medium |
| US-01-F | As a user, I would like to save a research session or document analysis as a matter, see all my matters on a board, and edit each matter's name, description, jurisdiction, status, and tags, so that I can manage several legal situations in one place. | High |
| US-03-F | As a user, I would like to write multiple formatted notes inside a matter, so that I can record what happened and what I plan to do. | High |
| US-04-F | As a user, I would like to add research answers, cases, statutes, clauses, and uploaded documents to a matter from wherever they appear, and remove them without deleting the original, so that everything about one issue stays together. | High |
| US-02-H | As a user whose intake mentions a deadline, court date, or eviction notice, I would like a banner recommending licensed counsel with contact details for legal aid organizations in my jurisdiction, so that I don't miss a deadline relying on self-research. | High |
| US-03-H | As a user, I would like each answer labeled High, Moderate, or Low support with a tooltip explaining the rule, so that I know how much weight to give it. | Medium |
| US-06-H | As a user, I would like Jurix to tell me when it cannot answer and why, so that I don't mistake silence or speculation for established law. | High |
| US-07-H | As a Jurix team member, I would like an automated evaluation that runs the benchmark questions and sample contracts through the full pipeline, so that retrieval, citation, and readability quality are measured on every change. | High |
| US-03-A | As a user, I would like to delete my account through a confirmation dialog that lists exactly what will be removed, so that I control my own legal information. | Medium |
| US-05-A | As a user, I would like to see every device where I am logged in and sign out of any of them remotely, so that I can secure my legal research if I used a shared or lost device. | Medium |
| US-10-D | As a user, I would like to select exactly two jurisdictions and see a side-by-side table of how each treats my issue, so that I understand the differences if I'm moving or my dispute crosses state lines. | Medium |
| US-12-D | As a user, I would like to have research alerts/saved searches that lets me save a query and receive updates when new relevant cases or laws appear, so I can stay up to date on my legal work. | Medium |
| US-13-D | As a user, I would like to build a timeline in my case and record events, dates, communications, and documents chronologically within a matter, and see how different laws may have affected my case in different periods of time. | Medium |
| US-06-E | As a user, I would like a list of all my uploaded documents where I can open, rename, or delete any of them, so that I can revisit past analyses and remove contracts I no longer want stored. | Medium |
| US-07-E | As a user, I would like to ask a question about a specific clause and get an answer of at most 150 words that quotes the clause and cites relevant law in my jurisdiction, so that I get clarification in context. | Medium |
| US-08-E | As a user, I would like each risk-flagged clause to show up to 3 statutes or cases from my jurisdiction that address that type of clause, so that I can see whether the law limits it. | Medium |
| US-02-F | As a user, I would like to search my matters by keyword and filter them by status, tag, and jurisdiction, with archived matters hidden unless I filter for them, so that I can find past research quickly and keep my board uncluttered. | Medium |
| US-05-F | As a user, I would like to bookmark a case, statute, or clause either into a specific matter or to a general saved-sources list, and pin bookmarks to the top of that list, so that key sources stay reachable. | Medium |
| US-06-F | As a user, I would like a timeline of activity within a matter, so that I can see how my research developed. | Medium |
| US-07-F | As a user, I would like to export a matter as a PDF or create a read-only share link that expires, so that I can bring my research to a consultation with an attorney. | Medium |
| US-01-G | As a user, I would like to see my past searches and re-run any of them with the new results shown next to the original results, so that I can retrace what I looked into and tell whether anything changed. | Medium |
| US-02-G | As a user, I would like to delete individual history entries, clear all history, or pause history recording, so that my past legal questions are not kept in the app. | Medium |
| US-04-H | As a user, I would like to rate a research answer or clause explanation thumbs up or down and choose a reason, so that the team can identify weak spots in retrieval or generation quality. | Medium |
| US-05-H | As a user, I would like to report a technical problem through a form that automatically captures what I was doing, and see a confirmation that it was sent, so that the team can reproduce it. | Medium |
| US-01-I | As a user, I would like to hover over or tap an unfamiliar legal term to see a plain-language definition, so that I don't have to leave the page to look it up. | Medium |
| US-02-I | As a user, I would like to copy any citation in Bluebook format, or copy all sources in a matter as one formatted list, so that I can paste them into my own documents. | Medium |
| US-03-I | As a user, I would like every error message to name what failed and whether retrying will help (e.g. "Upload failed: file over 20 MB. Try a smaller file."), so that I know my next step. | Medium |
| US-04-I | As a user, I would like one search box (also opened with Ctrl/Cmd+K) that finds my matters, documents, notes, and saved sources, so that I can reach any of my work from any page. | Medium |