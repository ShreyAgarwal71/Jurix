# 06 Sprint 2 Retrospective Group 8 • Jurix

## Team Members

Shrey Agarwal, Khue Pham, Noah Pien, Rachel Rafik

### What went well during Sprint 2?

We met our sprint goal. By the end of the sprint, a user can do all of the following:

- Upload or paste a contract and see it split into numbered clauses
- Read a plain-language explanation of 60 words or fewer under every clause
- Save research as a matter, manage it on a board, and keep formatted notes in it
- Add answers, cases, statutes and documents to a matter from wherever they appear
- Set a display name, default jurisdiction and light/dark theme, and sign in with LinkedIn
- See what the citation check removed and why, an urgency banner with legal-aid contacts, and a clear message when Jurix can’t answer

All 13 planned stories are merged to `main`, and every feature worked in the demo. The only problem was how slowly the Purdue GenAI service responded (more on that below). Several fixes from last sprint paid off. During planning we wrote every acceptance criterion as “given / when / then the page shows,” so none needed rewording at the end. The shared model-call pacing (T-100) kept us under the 20-calls-a-minute limit while clause explanations ran in batches. GitHub Actions now runs ruff, pytest, vitest, tsc and eslint on every pull request. We merged 28 PRs and finished with about 750 backend tests and 310 frontend tests.

---

#### US-01-F: Save research as a matter and manage a matter board

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-54 | Matters table and endpoints, limited to the signed-in user’s own matters | 5.5 hours | Khue |
| T-55 | “Save as a matter” on the answer and results pages | 3 hours | Rachel |
| T-56 | /matters board with cards, the “New matter” form, archived matters below open ones | 3.5 hours | Rachel |
| T-57 | /matters/{id} page with the edit form, “Saved”, and the saved research request | 2 hours | Rachel |
| T-58 | Tests for ownership, required name, status values and the linked request | 1 hour | Khue |

**Completed**

Users can save a research request as a matter from the results page or the answer page. The server names the matter from the request’s scope and first confirmed fact, then opens it. The board shows one card per matter with its status, jurisdiction, tags and last-updated date. Archived matters are listed below open ones. A matter’s page has an edit form that shows “Saved.” The page also shows the research request the matter came from and links to its results. Opening someone else’s matter shows “Matter not found.”

#### US-04-F: Add answers, cases, statutes and documents to a matter

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-59 | Matter items table and endpoints, one row per item and matter | 5 hours | Khue |
| T-60 | Shared `AddToMatterButton` with a matter picker, and the matter’s item list with “Remove” | 3.5 hours | Rachel |
| T-61 | Tests for add, remove, repeated adds, ownership, and the picker | 1 hour | Khue |

**Completed**

“Add to matter” appears on every results hit, on the answer and each of its sources, on the source page, and on documents. Picking a matter changes the button to “Added to <matter name>.” Choosing “New matter” instead creates a matter with the item as its first entry.

#### US-03-F: Formatted notes inside a matter

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-62 | Notes table and endpoints, owner-only, HTML stored as text | 4 hours | Khue |
| T-63 | Notes on the matter page, newest first, Markdown editor with preview, edit in place, delete with confirmation | 4 hours | Rachel |
| T-64 | Tests for create, edit, delete, ownership, escaping and order | 1 hour | Khue |

**Completed**

Users can write notes in Markdown, preview them before saving, and edit them in place. Each note shows when it was saved or last edited. Notes are listed newest first, and each note’s first line is its title. Deleting a note asks for confirmation first. HTML and script tags are shown as plain text and never run.

#### US-01-E: Upload or paste a contract with the limits shown first

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-65 | Documents table and upload endpoint for PDF, DOCX and TXT up to 20 MB, or pasted text up to 100,000 characters | 5 hours | Shrey |
| T-66 | /documents page with the limits, file picker, paste box and counter, and the document list | 4 hours | Shrey |
| T-67 | Tests for each format, oversize and over-long input, unsupported types, and text-less PDFs | 1.5 hours | Shrey |

**Completed**

The /documents page lists the accepted formats and both limits before the user picks a file. The upload is refused, with a message naming the problem, if the file is over a limit, is an unsupported type, or is a scanned PDF with no text. PDF extraction is layout-aware, so it keeps the structure of multi-column documents better than plain text extraction does.

#### US-02-E: Split a document into numbered clauses

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-68 | Clause splitter from numbering patterns with a paragraph fallback, stored at upload time | 4 hours | Shrey |
| T-69 | Numbered clause blocks, “Full text” toggle, click-to-highlight, “Show more” on long clauses | 2.5 hours | Shrey |
| T-70 | Tests for clause order, full-text coverage, paragraph fallback, and reuse on reopen | 1 hour | Shrey |

**Completed**

Documents open as a list of numbered clauses with their headings, and the clause count in the header matches the list. Documents without numbering are split into one clause per paragraph. Clicking a clause number jumps to that clause in the full text and highlights it. Clauses are stored when the document is uploaded, so reopening a document shows the same numbers. We also added a backfill for documents uploaded before the splitter existed.

#### US-03-E: Plain-language explanation of every clause

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-71 | Explanation prompt and batching proven on sample contracts | 4 hours | Noah |
| T-72 | Explanation service and endpoint with pacing, progress polling and re-run skipping | 3.5 hours | Noah |
| T-73 | “Explain clauses,” the progress line, and labelled explanations | 1.5 hours | Noah |
| T-74 | Tests for batches of 10, the 60-word cap, failed batches, re-runs and pacing | 1 hour | Noah |

**Completed**

Before building the service, we tested the prompt on five sample contracts instead of the planned two. While “Explain clauses” runs, it shows “Explained n of N clauses.” Each explanation appears under its clause with its word count and the label “Plain-language explanation (AI-written).” If a batch fails, the finished clauses are kept, and a re-run explains only the rest.

#### US-04-A: Settings page: name, default jurisdiction and display theme

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-75 | Settings columns and GET/PATCH /users/me, with endpoint tests | 2.5 hours | Rachel |
| T-76 | /settings page, header link, home greeting, default jurisdiction on the research form | 3 hours | Rachel |
| T-77 | Light, dark and system theme on every page | 1.5 hours | Rachel |
| T-78 | Tests for settings, the greeting, the default jurisdiction, the theme and the redirect | 1 hour | Rachel |

**Completed**

This was the first story finished, on 10/25. Users can change their display name, default jurisdiction and theme, and the home page greets them by name. A new research request pre-selects the default jurisdiction, and users can still change it. The theme applies on every page through shared color variables, which the Sprint 3 redesign will build on. The settings section of the API contract was updated in the same PR.

#### US-02-B: First-login walkthrough and example queries on empty screens

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-79 | First-login walkthrough shown once, “Skip,” and “Show the tour again” in Settings | 2.5 hours | Rachel |
| T-80 | Three example situations on the empty research form, and empty states on /matters and /documents | 2.5 hours | Rachel |
| T-81 | Tests for the walkthrough, Skip, Show the tour again, example clicks and phone width | 1 hour | Rachel |

**Completed**

The walkthrough appears once per account, highlights the buttons on the home page, and ends with “Try it.” Skipping or finishing it saves the seen flag, and users can replay it from Settings. Clicking an example situation fills in the research form. When the matters or documents page is empty, it explains what goes there and has a button to get started.

#### US-02-A: Sign in with LinkedIn, linked to the existing account

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-82 | Finish the LinkedIn sign-in flow and backend user sync | 2.5 hours | Khue |
| T-83 | Link a LinkedIn sign-in to the matching email/password account | 2 hours | Khue |
| T-84 | Tests for callback success and failure, backend sync, and linked data | 1 hour | Khue |

**Completed**

Users can sign in or sign up with LinkedIn. If the LinkedIn account’s verified email matches an existing account, the user is signed into that account and sees the same research and matters. New LinkedIn users see the terms page first.

#### US-06-D (rest): Deeper citation validation with a visible report

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-85 | Judge each citation of a multi-citation sentence on its own | 2 hours | Noah |
| T-86 | Second independent “unsupported claim” check and a stored validation report | 3.5 hours | Noah |
| T-87 | The “Checked” line, removed sentences with reasons, and the two-check label | 1 hour | Noah |
| T-88 | Tests for the second check, report counts, padding citations, and the page | 0.5 hours | Noah |

**Completed**

This fixes the Sprint 1 gap where a padding citation could pass because the other citations supported the sentence. Each citation is now judged on its own, and every kept sentence goes through a second check. The answer page shows “Checked: n kept, m removed” with an expandable list of what was removed and why. The counts add up, so nothing is dropped silently.

#### US-07-H: Automated checks on every change and an evaluation command

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-89 | GitHub Actions workflow on every PR and on main | 4 hours | Noah |
| T-90 | `python -m app.eval` with the benchmark, 8 answer cases, and a stored report | 2 hours | Noah |
| T-91 | Tests for the workflow, the evaluation command, and the admin page | 1 hour | Noah |

**Completed**

Every PR now runs ruff, pytest, vitest, tsc and eslint as separate steps. The evaluation command runs the runs the 10 benchmark questions, eight answer cases and two contracts through the full pipeline, then saves a dated report tagged with the git commit. /admin/evaluation lists every run and compares each one with the previous run. It flags regressions and shows the Flesch-Kincaid readability grade against the target of grade 8 to 10.

#### US-02-H: Urgency banner with legal-aid contacts

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-92 | Urgency field in extraction with a phrase-check fallback | 3.5 hours | Shrey |
| T-93 | Legal-aid directory seeded with Indiana and national organizations | 2 hours | Shrey |
| T-94 | Urgency banner on the facts step and the answer page, dismissible per request | 2.5 hours | Shrey |
| T-95 | Tests for each flag, the fallback, the directory filter and dismissing | 1 hour | Shrey |

**Completed**

When a request’s description mentions a deadline, a court date or an eviction notice, the page shows a banner that names the reason and recommends licensed counsel. The banner also lists legal-aid organizations for the request’s jurisdiction. The security-deposit demo text doesn’t trigger the banner. Dismissing the banner hides it for that request only.

#### US-06-H: Tell me when Jurix cannot answer and why

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-96 | The two “cannot answer” cases as explicit responses | 3 hours | Khue |
| T-97 | The “Jurix cannot answer this yet” panel with “Search Indiana and federal law” and “Edit the details” | 3 hours | Khue |
| T-98 | Tests for both cases, the broaden button and the panel | 1 hour | Khue |

**Completed**

When no source scores high enough, Jurix now says so instead of showing an empty page. For a federal-only request, it offers “Search Indiana and federal law,” which reruns the same description and facts with the wider scope. Requests that ended without an answer are marked “No answer” in the results picker.

#### Shared tasks

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-99 | API contract v0.3 | 3 hours | Shrey |
| T-100 | Model-call pacing within the shared 20-calls-a-minute key | 3 hours | Noah |
| T-101 | Integration check, week 2 | 1 hour | Noah |
| T-102 | Integration check, week 3, and the demo walkthrough | 1 hour | Noah |

**Completed**

Contract v0.3 covered matters, items, notes, documents, clauses, settings, urgency, legal aid and the cannot-answer responses. When the pacing queue is full, it shows a wait message with the number of seconds instead of a 503 error. The week 3 integration check on 11/05 caught and fixed review issues, a migration that added the shared columns twice, and the social sign-in callback, which now syncs the user through a new POST /auth/sync endpoint. The check confirmed that every route worked, but it didn’t test how fast the model responds on demo day.

---

### What did not go so well in Sprint 2?

The biggest problem was during the demo itself. The Purdue GenAI service was very slow to respond, so every step that calls the model kept our grader waiting: fact extraction, answer generation, both citation checks and the clause explanations. The features worked, but we spent a lot of our time slot waiting on loading screens instead of showing them. Sprint 2 also made each answer more expensive. The per-citation check and the second independent check add model calls on top of Sprint 1’s, so a slow service hurts us more than it used to. We had no backup ready, so all we could do was wait.

In the code, database migrations caused the most trouble. Three stories shared the matter tables, and documents, clauses, urgency and settings all added migrations at the same time. We ended up with two Alembic heads four separate times: PR #35, PR #42, Khue’s fix on 11/05, and migration 0019, which had to be changed to add its columns only when they were missing.

The CI gates didn’t fully stop formatting problems from reaching main. After the workflow went in on 10/22, we still needed PR #36 and three more commits just to fix ruff formatting and import order on code that had already been merged, and direct pushes skip the check entirely.

Outside services cost us time again:

- The Purdue GenAI service was slow during the demo.
- Our GenAI key still only allows 20 calls a minute for the whole app, so clause explanations and the two-check answers wait in the pacing queue.
- CourtListener’s request limit still keeps our case-law corpus small.

---

### Not Completed

#### US-03-D (rest): Monthly corpus refresh

**Not Completed:**

This was left in the backlog for Sprint 2 and still isn’t done. Ingestion already avoids duplicates and logs every run, so what’s left is the scheduled job, the alerts, and the “current through” date for each source.

#### US-01-D (rest): Case-law corpus size

**Not Completed:**

Sprint 1 ended with only 100 opinions because of CourtListener’s 125-requests-a-day limit, and we planned to switch to the bulk data download. That switch wasn’t scheduled in Sprint 2, so searches still return very few cases and the demo machine only has a small set of opinions loaded. The ingestion script and its dedupe already work, so the remaining work is loading opinions from the bulk export instead of the API. This isn’t in the backlog yet, so it needs to be added as US-01-D (rest) for Sprint 3.

#### US-02-B: Walkthrough design

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-79 | First-login walkthrough | 2.5 hours | Rachel |

**Completed with Changes:**

The plan called for a three-step dialog. What shipped is a tour that highlights the home page’s own buttons and ends with “Try it.” It still covers the same three steps and meets the skip, show-once and phone-width criteria.

---

### How should we improve?

**Prerecord every demo result as a backup**

We can’t control how fast the Purdue GenAI service responds on demo day, so we won’t rely on it. Before each demo, we’ll run every step of the demo script and record the results: fact extraction, the answer with its “Checked” report, the urgency banner, the cannot-answer panel and the clause explanations. If the service is slow during the demo, we’ll switch to the recording for that step and stay live everywhere else. Making the recordings goes in the planning doc as its own task, with an owner and hours, and it has to be done before the rehearsal. The demo script will mark which steps call the model, so the presenter knows where a backup might be needed.

**Protect `main` and make the checks actually required**

We’ll turn on branch protection for main: no direct pushes, and every PR has to pass CI before it merges. That keeps unformatted code from reaching main and stops last-minute pushes from skipping the tests. Anyone who’s unsure their code passes can run ruff format and ruff check locally before pushing.

**Coordinate database migrations**

Before merging a PR that adds a migration, pull main and run alembic heads to make sure there’s only one head. We’ll add that check to CI so the build fails if there are two heads. When several stories share tables, the person writing the endpoints posts in the group chat before adding a migration.