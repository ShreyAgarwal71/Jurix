# 06 Sprint 2 Planning Document Group 8 • Jurix

[Gantt.pdf](gantt/Sprint_2.pdf)

## Team Members

Shrey Agarwal, Khue Pham, Noah Pien, Rachel Rafik

## 1. Sprint Overview

Sprint 2 runs for three weeks, from 10/19/2026 to 11/08/2026, and the demo is on Friday 11/06. Sprint 1 delivered the connected research flow. A user signs up, accepts the terms, and describes their situation. Then they review the extracted facts, search Indiana and federal law, and read a validated answer with citations that open their sources. Two of the four charter objectives are still open: highlighting the important clauses of a contract, and saving research into ongoing matters.

By the end of Sprint 2, a user will be able to upload or paste a contract and read a plain-language explanation under every clause. They can also save their research as a matter and keep notes in it. Answers, cases and statutes can be added to a matter from wherever they appear. Other additions include a default jurisdiction setting, a light or dark theme, LinkedIn sign-in, and a clear message when Jurix can't answer. To make the answers more trustworthy, we're adding a second citation check with a visible report, an urgency banner with legal-aid contacts, automated checks on every pull request, and an evaluation command.

| Track | Owner(s) | Deliverables by 11/06 |
| --- | --- | --- |
| Matters | Rachel Rafik, Khue Pham | A matter board; matters saved from research; answers, cases and statutes added to a matter from any page; notes inside a matter |
| Contract analysis | Shrey Agarwal, Noah Pien | Upload or paste a contract within stated limits; numbered clauses; a plain-language explanation of at most 60 words under every clause |
| Site and accounts | Rachel Rafik, Khue Pham | A settings page with a default jurisdiction and a light/dark theme; the first-login walkthrough and example queries; Google sign-in linked to the existing account |
| Trust and quality | Noah Pien, Shrey Agarwal, Khue Pham | A second citation check with a report of what was removed and why; automated checks on every pull request and an evaluation command; the urgency banner with legal-aid contacts; explicit "cannot answer" messages. |

### Scrum master and meetings

- **Scrum master (team leader):** Rachel Rafik
- **Standups:** every Wednesday and Saturday, about 30 minutes
- **Sprint planning:** 10/17
- **Sprint review and retrospective:** 11/08

### Risks and challenges

- **Model-heavy contract work**
    - Clause explanations depend on the model's output quality and on the 20-calls-a-minute limit. The prompt and batching are proven on two sample contracts in week 1 (T-71) before the service is built, and a failed run keeps the finished clauses.
- **Document variety**
    - Real PDFs and DOCX files come in many layouts; scanned PDFs have no text. The upload rejects what it cannot read with a clear message, and the clause splitter falls back to paragraphs.
- **Three stories share the matter tables**
    - Khue builds the matter and item endpoints in week 1 (T-54, T-59) and the notes endpoints in week 2 (T-62); Rachel's pages use them a week later (T-55 to T-57, T-60, T-63), against the contract shapes. If an endpoint slips, the page is built against the contract with mock data, as in Sprint 1.
- **A Friday demo with one rehearsal day**
    - All story tasks end on 11/04. The integration check and rehearsal are on 11/05.

## 2. Current Sprint Detail

### 2.1 User stories in this sprint

| ID | User Story | Priority | Owner(s) |
| --- | --- | --- | --- |
| US-01-F | As a user, I would like to save a research session or document analysis as a matter, see all my matters on a board, and edit each matter's name, description, jurisdiction, status, and tags, so that I can manage several legal situations in one place. | High | Khue, Rachel |
| US-04-F | As a user, I would like to add research answers, cases, statutes, clauses, and uploaded documents to a matter from wherever they appear, and remove them without deleting the original, so that everything about one issue stays together. | High | Khue, Rachel |
| US-03-F | As a user, I would like to write multiple formatted notes inside a matter, so that I can record what happened and what I plan to do. | High | Khue, Rachel |
| US-01-E | As a user, I would like to upload a PDF, DOCX, or TXT file up to 20 MB, or paste up to 100,000 characters of text, with these limits shown before I choose, so that I can analyze a contract or a Terms of Service copied from a website. | High | Shrey |
| US-02-E | As a user, I would like my document split into individual numbered clauses, so that each term can be explained and tagged on its own. | High | Shrey |
| US-03-E | As a user, I would like each clause highlighted in my document with a plain-language explanation of at most 60 words, so that I understand what I'm agreeing to before I sign. | High | Noah |
| US-04-A | As a user, I would like to edit my name, email, default jurisdiction, and display theme (light/dark) on one settings page, so that my account and search defaults stay current. | Medium | Rachel |
| US-02-B | As a new user, I would like a skippable walkthrough on first login and clickable example queries on every empty screen, so that I know how to start a search and upload a contract. | Medium | Rachel |
| US-02-A | As a user, I would like to sign in with LinkedIn, and have Jurix link it to my existing account when the LinkedIn email matches an email/password account, so that I don't end up with two separate accounts holding different matters. | High | Khue |
| US-06-D (rest) | As a user, I would like every citation to be checked against the source it points to before I see it, so that I'm never shown a claim its cited source doesn't support. *(Sprint 1 shipped the existence and support check; Sprint 2 adds a second independent check and shows what was removed and why.)* | High | Noah |
| US-07-H | As a Jurix team member, I would like an automated evaluation that runs the benchmark questions and sample contracts through the full pipeline, so that retrieval, citation, and readability quality are measured on every change. | High | Noah |
| US-02-H | As a user whose intake mentions a deadline, court date, or eviction notice, I would like a banner recommending licensed counsel with contact details for legal aid organizations in my jurisdiction, so that I don't miss a deadline relying on self-research. | High | Shrey |
| US-06-H | As a user, I would like Jurix to tell me when it cannot answer and why, so that I don't mistake silence or speculation for established law. | High | Khue |

### 2.2 Tasks and acceptance criteria by user story

#### US-01-F: Save research as a matter and manage a matter board (15 hrs, Khue and Rachel)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-54 | Matters table and endpoints: `app.matters` (name, description, jurisdiction, status open/archived, tags, the research request it was saved from) with its migration; POST/GET/PATCH /matters and GET /matters/{id}, each limited to the signed-in user's own matters (shapes from the contract v0.3) | Khue | 5.5 |
| T-55 | Frontend: "Save as a matter" on the answer page and the results page: creates a matter named from the request's scope and first fact, links the request, opens the new matter | Rachel | 3 |
| T-56 | Frontend: /matters board with one card per matter (name, status, jurisdiction, tags, last updated), the "New matter" form, archived matters listed below open ones, an empty state, with component tests | Rachel | 3.5 |
| T-57 | Frontend: /matters/{id} page with the edit form (name, description, jurisdiction, status, tags), a "Saved" confirmation, and the saved research request with a link to its answer, with component tests | Rachel | 2 |
| T-58 | Tests: another user's matter is 404, name required and status values checked, the saved request is linked, a matter lists for its owner only | Khue | 1 |

**Acceptance criteria (1–7)**

1. Given I am on the answer page or the results page of a research request, when I click "Save as a matter", then a matter is created with its name pre-filled from the request's scope and first fact, and that matter's page opens.
2. Given I have saved at least one matter, when I open /matters, then I see a board with one card per matter showing its name, status, jurisdiction, tags and last-updated date, newest first.
3. Given I am on /matters, when I click "New matter" and enter a name (and optionally a description, jurisdiction, status and tags), then the new matter appears on the board as soon as I save it.
4. Given a matter's page, when I change its name, description, jurisdiction, status or tags and save, then the page shows "Saved" and the board shows the new values.
5. Given I set a matter's status to "Archived", when I return to the board, then its card shows "Archived" and is listed below the open matters.
6. Given a matter saved from a research request, when I open the matter's page, then I see the request's scope and description and a link that opens its answer.
7. Given a matter that belongs to another account, when I open its address while signed in as someone else, then I see "Matter not found" and nothing about it is shown.

#### US-04-F: Add answers, cases and statutes to a matter from wherever they appear (9.5 hrs, Khue and Rachel)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-59 | Matter items table and endpoints: `app.matter_items` (matter, item type answer/case/statute/document, item id, added at; one row per item and matter); POST /matters/{id}/items, DELETE /matters/{id}/items/{item}, GET resolves each item's title or citation from the answers, corpus and documents tables | Khue | 5 |
| T-60 | Frontend: a shared `AddToMatterButton` on each results hit, on the answer and each of its sources, and on the source page: a picker of my matters or "New matter", an "Added to <matter>" state; the matter page lists its items by type with "Remove" | Rachel | 3.5 |
| T-61 | Tests: add and remove endpoints, a repeated add is a no-op, another user's matter is 404, the picker and the item list render, removing keeps the original | Khue | 1 |

**Acceptance criteria (8–13)**

1. Given a results page, when I click "Add to matter" on a hit and pick one of my matters, then the button shows "Added to <matter name>" and the hit is listed on that matter's page.
2. Given an answer page, when I click "Add to matter" on the answer, then the answer is listed on the matter's page and opening it from there shows the same answer with the same sources.
3. Given a source page (a statute or an opinion), when I click "Add to matter" and choose "New matter", then a matter is created with the name I type and the source is its first item.
4. Given a document’s page, when I click “Add to matter” and pick a matter, then the matter lists it under Documents with its title, and clicking it opens the document.
5. Given a matter with items, when I click "Remove" on an item, then it disappears from the matter and the original answer, case or statute still opens from its own page.
6. Given a matter's page, when I look at its items, then each shows its type (Answer, Case, Statute or Document), its title or citation, the date it was added, and opens the original when clicked.

#### US-03-F: Formatted notes inside a matter (9 hrs, Khue and Rachel)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-62 | Notes table and endpoints: `app.matter_notes` (matter, body in Markdown, created and edited times); POST/GET/PATCH/DELETE under /matters/{id}/notes, owner-only, HTML in a body stored as text | Khue | 4 |
| T-63 | Frontend: notes on the matter page, newest first, a Markdown editor with a preview (bold, italic, lists, links), edit in place, delete with a confirmation, HTML shown as text never run | Rachel | 4 |
| T-64 | Tests: create, edit and delete paths, ownership, Markdown rendered and HTML escaped, newest-first order | Khue | 1 |

**Acceptance criteria (14–19)**

1. Given a matter's page, when I click "New note", write text and save, then the note appears at the top of the matter's notes with its saved time.
2. Given I write a note with bold, italic, a bulleted list and a link in Markdown, when I save it, then the note displays that formatting, and the preview showed it before I saved.
3. Given a matter with several notes, when I open the matter, then all its notes are listed newest first, each with its first line as its title.
4. Given an existing note, when I edit it and save, then the new text replaces the old one and the note shows its edited time.
5. Given a note, when I click "Delete" and confirm, then it is removed; when I cancel, it stays.
6. Given a note containing HTML tags or a script tag, when it is saved and shown, then the tags appear as plain text and nothing runs.

#### US-01-E: Upload or paste a contract with the limits shown first (11 hrs, Shrey)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-65 | Documents table and upload endpoint: `app.documents` (title, kind upload/paste, file name, size, character count, extracted text, status); POST /documents takes a PDF, DOCX or TXT file up to 20 MB (pypdf, python-docx) or pasted text up to 100,000 characters; limits and unreadable files refused with the error envelope naming the limit | Shrey | 5 |
| T-66 | Frontend: /documents page with the limits stated before choosing, the file picker, the paste box with a live character counter, my documents newest first with "Open"; /documents/{id} shows the extracted text | Shrey | 4 |
| T-67 | Tests: each format extracts text, an oversize file and an over-long paste are refused with the named limit, an unsupported type and a text-less PDF are refused, another user's document is 404 | Shrey | 1.5 |

**Acceptance criteria (20–26)**

1. Given I open /documents, when the page loads, then before I choose anything I see the accepted formats (PDF, DOCX, TXT), the 20 MB file limit and the 100,000-character paste limit.
2. Given I choose a PDF, DOCX or TXT file under 20 MB and upload it, when processing finishes, then the document appears in my list with its title, format, size and date, and opening it shows its extracted text.
3. Given I paste text of up to 100,000 characters, when I save it, then it is stored as a document, and the counter showed the character count while I typed.
4. Given a file over 20 MB or a paste over 100,000 characters, when I try to submit it, then it is refused with a message naming the limit and nothing is stored.
5. Given a file of an unsupported type (for example a .png), when I try to upload it, then it is refused with a message naming the accepted formats.
6. Given a PDF with no extractable text (a scanned image), when I upload it, then I see "No readable text was found in this file" instead of an empty document.
7. Given documents uploaded by two different accounts, when each account opens /documents, then each sees only its own documents, newest first, and the other account's document address shows "Document not found".

#### US-02-E: Split a document into numbered clauses (7 hrs, Shrey)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-68 | Clause splitter: numbered clauses from heading and numbering patterns (1., 1.1, (a), ARTICLE, Section) with a paragraph fallback, stored in `app.clauses` (document, position, heading, text, character range) at upload time | Shrey | 4 |
| T-69 | Frontend: the document page as numbered clause blocks with their headings and a clause count, a "Full text" toggle, a click on a clause number scrolls to and highlights its place, long clauses collapsed with "Show more" | Shrey | 2.5 |
| T-70 | Tests: a numbered contract gives its clauses in order with ranges covering the whole text, an unnumbered text falls back to paragraphs, a single paragraph is clause 1, the stored clauses are reused on reopen | Shrey | 1 |

**Acceptance criteria (27–32)**

1. Given an uploaded document with numbered sections (1., 1.1, (a), ARTICLE), when I open it, then it is shown as numbered clauses in document order, each with its heading when it has one.
2. Given the clause view, when I compare it with the "Full text" view, then the last clause ends with the document’s last sentence and the count in the header matches the clauses listed.
3. Given a document without numbering, when I open it, then each paragraph is a clause, numbered in order.
4. Given a clause, when I click its number, then the full-text view scrolls to that clause's place and highlights it.
5. Given a document I opened before, when I open it again, then it shows the same clauses with the same numbers.
6. Given a clause longer than 1,500 characters, when the clause view loads, then that clause is shown collapsed with "Show more".

#### US-03-E: Plain-language explanation of every clause (10 hrs, Noah)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-71 | Explanation prompt and batching proven on two sample contracts (a lease and a terms of service): at most 60 words per clause, plain language, third person, no advice phrasing, about 10 clauses per model call with JSON keyed by clause number; measured for word count, coverage and advice-check flags | Noah | 4 |
| T-72 | Explanation service and endpoint: POST /documents/{id}/explain runs the batches under the shared key's pacing, stores one explanation per clause with its time, reports progress (explained of total) for polling, and skips clauses already explained on a re-run; the advice check applied to every explanation | Noah  | 3.5 |
| T-73 | Frontend: "Explain clauses" on the document page, the progress line, each explanation under its clause labelled "Plain-language explanation (AI-written)", "Not explained yet" and "Continue explaining" after a failure, the disclaimer banner on the page | Noah | 1.5 |
| T-74 | Tests: batches of 10, the 60-word cap enforced, a failed batch leaves the finished clauses and marks the rest, a re-run skips explained clauses, pacing waits between batches | Noah | 1 |

**Acceptance criteria (33–37)**

1. Given a document's clause view, when I click "Explain clauses", then a progress line shows "Explained n of N clauses" and updates until every clause has an explanation.
2. Given explanations are shown, when I read any one of them, then it is 60 words or fewer with its word count shown under it, in plain language, placed directly under its clause, and visually separate from the clause text with the label "Plain-language explanation (AI-written)".
3. Given an explanation is shown, when I look at it, then it shows “✓ Advice check: not flagged”, 
4. Given the document page, when it loads, then the "research, not legal advice" banner is visible above the clauses.
5. Given a document whose clauses were explained, when I reload the page or open the document later, then the explanations appear right away, with no progress line.

#### US-04-A: Settings page: name, default jurisdiction and display theme (8 hrs, Rachel)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-75 | Settings columns and endpoint: display name, default jurisdiction, theme and the walkthrough-seen flag on `app.users` with a migration; GET/PATCH /users/me with the jurisdiction codes and theme values checked (shapes from the contract v0.3), with endpoint tests | Rachel | 2.5 |
| T-76 | Frontend: /settings page (display name, the account email read-only, default jurisdiction, theme) with a "Saved" confirmation and a header link; the home page greets by display name; the research form pre-selects the default jurisdiction for a new request | Rachel | 3 |
| T-77 | Theme: light, dark and system applied on every page from the saved setting through a root attribute and shared color variables (the groundwork for the Sprint 3 redesign) | Rachel | 1.5 |
| T-78 | Tests: an empty name or unsupported jurisdiction refused, settings saved and read back, the research form pre-filled, the theme attribute set, signed-out redirect | Rachel | 1 |

**Acceptance criteria (40–44)**

1. Given I am signed in, when I open /settings from the header, then I see my display name, my email, my default jurisdiction and my display theme, each editable.
2. Given I change my display name and save, when I reload, then the settings page shows the new name and the home page greets me by it.
3. Given I set a default jurisdiction ("Indiana + federal law" or "Federal law only") and save, when I start a new research request, then that jurisdiction is pre-selected and I can still change it for that request.
4. Given I pick the "Dark" theme and save, when I open any page of Jurix, then it is shown in the dark theme; picking "Light" switches every page back, and "System" follows my device setting.
5. Given I clear my display name, when I click Save, then the field shows ‘Display name is required’ and nothing changes.
6. Given I have set no default, when I open the research form, then no jurisdiction is pre-selected, the same as in Sprint 1.
7. Given I am signed out, when I open /settings, then I am sent to the sign-in page and no settings are shown.

#### US-02-B: First-login walkthrough and example queries on empty screens (6 hrs, Rachel)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-79 | First-login walkthrough: a three-step dialog (describe your situation, review the law, save it in a matter) shown once per account, "Skip" and "Next", the seen flag saved through /users/me, "Show the tour again" in Settings | Rachel | 2.5 |
| T-80 | Frontend: example queries on empty screens: three example situations on the empty research form that fill scope and description, one-sentence empty states with a starting action on /matters and /documents | Rachel | 2.5 |
| T-81 | Tests: shown once then not, Skip stores the flag, the Settings link shows it again, an example click fills the form, phone-width layout | Rachel | 1 |

**Acceptance criteria (45–50)**

1. Given I sign in for the first time, when the home page loads, then a three-step walkthrough (describe your situation, review the law, save it in a matter) appears with "Next" and "Skip".
2. Given the walkthrough, when I click "Skip" or finish the last step, then it closes and does not appear again on my later sign-ins or page loads.
3. Given I have skipped the walkthrough, when I open Settings and click "Show the tour again", then the walkthrough appears once more.
4. Given the research form is empty, when I click one of the three example situations, then the form is filled with that example's jurisdiction, issue category and description, which I can edit before saving.
5. Given I have no matters yet, when I open /matters, then the empty board shows one sentence on what a matter is and a button that starts a new matter; the empty documents list does the same for uploads.
6. Given a phone-sized screen, when the walkthrough appears, then its text and buttons are fully visible without horizontal scrolling.

#### US-02-A: Sign in with LinkedIn, linked to the existing account (5.5 hrs, Khue)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-82 | Finish the LinkedIn sign-in flow on the sign-in and sign-up pages: the callback completes the attempt, the backend user row is created or matched by the verified email, the terms gate applies, the debug logging on the sign-in page removed | Khue | 2.5 |
| T-83 | Account linking: a LinkedIn sign-in whose verified email matches an email/password account signs into that account, with its terms acceptance, research results and matters; a cancelled or failed LinkedIn sign-in shows the retry message | Khue | 2 |
| T-84 | Tests: callback success and failure paths, the backend sync, the linked account keeps its data, a failed attempt leaves the user signed out | Khue | 1 |

**Acceptance criteria (51–55)**

1. Given I am on the sign-in page, when I click “Continue with LinkedIn” and choose a LinkedIn account, then I am signed in and land on the home page.
2. Given an email/password account already exists for the same email as my LinkedIn account, when I sign in with LinkedIn, then I am signed into that existing account: my research results and matters are the same ones.
3. Given a LinkedIn account with no Jurix account yet, when I sign up with LinkedIn, then an account is created, the terms page appears first, and after accepting I reach the research page.
4. Given I signed in with LinkedIn and have accepted the terms, when I open /research, then I can use research the same as an email/password account.
5. Given I signed in with LinkedIn, when I click Sign out and open /research, then I am sent to the sign-in page.

#### US-06-D (rest): Deeper citation validation with a visible report (7 hrs, Noah)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-85 | Per-citation support check: when a sentence cites more than one source, each citation is judged on its own against its passage; a citation that does not support the sentence is dropped from it and counted in the validation report (T-86), and the sentence stays only while at least one citation supports it. Closes the Sprint 1 limit where a padding citation passed because the other citations carried the sentence  | Noah | 2 |
| T-86 | Second independent check: every kept sentence is checked again with an "unsupported claim" prompt (name any part the passages do not state) and dropped if either check fails; the reasons stored per answer as a validation report (no citation, source not in the results, not supported by [n]) | Noah | 3.5 |
| T-87 | Frontend: the "Checked: n kept, m removed" line on the answer page, the expandable list of removed sentences with their reasons, "Checked by two independent checks" on each source | Noah | 1 |
| T-88 | Tests: a sentence failing only the second check is dropped, the report counts match the kept and removed sentences, the page renders the report, padding citation is dropped and its sentence kept | Noah | 0.5 |

**Acceptance criteria (56–58)**

1. Given an answer is shown, when I read the "Checked" line under it, then it says how many sentences were kept and how many were removed by the citation check (for example "Checked: 5 sentences kept, 2 removed, 1 citation removed").
2. Given a kept sentence, when I look at its entry in the Sources list, then it says "Checked by two independent checks: supports the cited sentence".
3. Given the answer page, when I count the sentences on screen and the removed ones in the report, then the two counts add up to the "Checked" line's total, so nothing was dropped silently.

#### US-07-H: Automated checks on every change and an evaluation command (7 hrs, Noah)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-89 | GitHub Actions workflow on every pull request and on main: ruff check and format, pytest with the database-marked tests skipped, vitest, tsc and eslint as separate steps; the check required before merging | Noah | 4 |
| T-90 | Evaluation command `python -m app.eval`: the 10 benchmark questions (rank, pass/fail, total) and an 8-case answer evaluation set (sentences kept and removed, word count, every sentence cited, advice-check result, readability grade) written to a dated Markdown report with the git commit; "Last evaluation" shown on /admin/retrieval-benchmark | Noah | 2 |
| T-91 | Tests: the workflow file validated, the evaluation command on a fixture writes the report with the expected rows, the admin page shows the last report | Noah | 1 |

**Acceptance criteria (59–64)**

1. Given I am signed in as an admin, when I open /admin/evaluation, then I see every stored evaluation run, newest first, with its date, the git commit it ran on, its retrieval score (questions found in the top 5, n of 10) and its answer scores (cases with every sentence cited, cases within 200 words and cases not flagged by the advice check, each n of 8, and the average readability grade).
2. Given I open a run, when I read its retrieval section, then each of the 10 benchmark questions shows its expected source, the rank it was found at or "not found", and pass or fail, and the total is marked PASS at 8 of 10 or more.
3. Given I open a run, when I read one of its 8 answer cases, then I see the sentences kept and the sentences removed with the reason for each removal, the word count, whether every kept sentence is cited, the advice-check result and the readability grade, and I can open the answer text that was evaluated.
4. Given at least two runs exist, when I open the newest, then a "Compared with the previous run" line shows, for each score, the previous value, the new value and whether it improved, stayed the same or dropped, and a dropped score is marked "Regression".
5. Given the newest run was made on an older commit than the app is running, when I open /admin/evaluation, then the page says "Evaluated at <commit>; the app now runs <commit>, n commits later"; when the run matches the app's commit it says "Up to date".
6. Given a run's readability grades, when I read them, then each case's grade names its formula (Flesch-Kincaid) and the run's average is shown next to the target of grade 8 to 10 (NFR-08), marked "within target" or "above target".

#### US-02-H: Urgency banner with legal-aid contacts (9 hrs, Shrey)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-92 | Urgency detection in extraction: the extraction schema and prompt gain an `urgency` field (flags deadline, court date, eviction notice with the quoted evidence), with a phrase check as a fallback when the model misses one; stored on the research request | Shrey | 3.5 |
| T-93 | Legal-aid directory: `app.legal_aid_orgs` (name, jurisdiction, phone, website, notes) seeded with Indiana and national organizations from their public sites; GET /legal-aid?jurisdiction= | Shrey | 2 |
| T-94 | Frontend: the urgency banner on the facts step and the answer page naming the reason and recommending licensed counsel, with the organizations for the request's jurisdiction, dismissible per request | Shrey | 2.5 |
| T-95 | Tests: each flag detected from sample texts and none on the deposit text, the phrase fallback, the directory filtered by jurisdiction, the banner shows the right organizations and dismisses | Shrey | 1 |

**Acceptance criteria (65–71)**

1. Given my situation mentions a deadline (for example "I have until October 30 to respond"), when the extracted facts are shown, then a banner above them says my situation mentions a deadline and recommends consulting licensed counsel.
2. Given my situation mentions a court date or hearing, when the facts are shown, then the banner names "a court date" as the reason.
3. Given my situation mentions an eviction notice, when the facts are shown, then the banner names "an eviction notice" as the reason.
4. Given the banner is shown for an "Indiana + federal law" request, when I read it, then it lists legal-aid organizations for Indiana with their phone number and website; for a "Federal law only" request it lists the national ones.
5. Given a situation with no deadline, court date or eviction notice (the security-deposit demo text), when the facts are shown, then no urgency banner appears.
6. Given the urgency banner, when I click "Dismiss", then it is hidden for that request, and a new urgent request shows it again.
7. Given an urgent request, when I open its answer page, then the same banner with the same organizations appears above the answer.

#### US-06-H: Tell me when Jurix cannot answer and why (7 hrs, Khue)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-96 | The two "cannot answer" cases as explicit responses: no source above the relevance gate in the chosen scope (with a broaden-to suggestion for federal-only requests) and sources found but no sentence passed the check (with the sources listed); agreed with Rachel and Noah, whose services return them | Khue | 3 |
| T-97 | Frontend: the "Jurix cannot answer this yet" panel on the results and answer pages with the reason, "Search Indiana and federal law" (creates a wider request with the same description and facts and runs it), "Edit the details", and a "No answer" mark in the results picker | Khue | 3 |
| T-98 | Tests: both cases return their codes and texts, the broaden button creates the wider request, the panel renders each reason, no partial answer is shown | Khue | 1 |

**Acceptance criteria (72–75)**

1. Given a "Federal law only" request whose search finds no source above the relevance gate, when the results page loads, then it says "Jurix cannot answer this from federal law alone", gives the reason (no source in the selected scope scored high enough), and offers "Search Indiana and federal law".
2. Given that offer, when I click it, then a new request with the wider scope and the same description and facts is created and searched, and its results page opens.
3. Given an "Indiana + federal law" request that finds no relevant source, when the results page loads, then it says Jurix found no relevant law for the description and offers "Edit the details", which returns to the facts step.
4. Given the results picker on the results page, when a request ended without an answer, then it is marked "No answer" so I can tell it apart from answered requests.

#### Shared tasks (not tied to one story)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-99 | API contract v0.3 agreed at the kickoff: matters, matter items, notes, documents, clauses and explanations, settings, urgency, legal aid and the cannot-answer responses, with examples | Shrey | 3 |
| T-100 | Model-call pacing: one queue for the app's GenAI calls within the shared key's 20 calls a minute, a wait message naming the seconds instead of a 503 when the budget is used up | Noah | 3 |
| T-101 | Integration check, week 2: pull main, run every gate, open every route, fix or report before the weekend | Noah | 1 |
| T-102 | Integration check, week 3: pull main, every gate, every route, the demo walkthrough written and the servers warmed up | Noah | 1 |

### 2.3 Workload summary

The table shows each person's hours by week and the stories they cover. Week 3 is lighter on purpose: story work ends on Wednesday 11/04, Thursday 11/05 is the integration check and rehearsal, and the demo is on 11/06.

| Team member | Week 1 (10/19–10/25) | Week 2 (10/26–11/01) | Week 3 (11/02–11/08) | Total hours |
| --- | --- | --- | --- | --- |
| Khue Pham | US-01-F, US-04-F (11.5) | US-04-F, US-03-F, US-02-A (10) | US-03-F, US-06-H, rehearsal (8.5) | 30 |
| Rachel Rafik | US-04-A, US-02-B (10.5) | US-01-F, US-04-F (10) | US-01-F, US-03-F, US-02-B, rehearsal (9.5) | 30 |
| Noah Pien | US-03-E, US-06-D (rest), US-07-H (10) | US-03-E, US-06-D (rest), shared (11) | US-03-E, US-06-D (rest), US-07-H, shared, rehearsal (9) | 30 |
| Shrey Agarwal | US-01-E, US-02-H, shared (10.5) | US-01-E, US-02-E (10) | US-02-E, US-02-H, rehearsal (9.5) | 30 |
| **Team** | **42.5** | **41** | **36.5** | **120** |

## 3. Backlog

### Remaining

| ID | User Story | Priority |
| --- | --- | --- |
| US-03-D (rest) | Scheduled monthly corpus refresh job and a "current through" statement for each source, completing NFR-13. | High |
| US-03-B (NEW) | As a user, I would like a consistent navigation bar, page layout and light/dark theme on every page, so that I can find my way around Jurix and use it comfortably on any screen.  | High |
| US-03-A | As a user, I would like to delete my account through a confirmation dialog that lists exactly what will be removed, so that I control my own legal information. | Medium |
| US-05-A | As a user, I would like to see every device where I am logged in and sign out of any of them remotely, so that I can secure my legal research if I used a shared or lost device. | Medium |
| US-08-D | As a user, I would like each case in my results to show a summary of at most 60 words with court, date, and jurisdiction, so that I can scan results before opening them. | Medium |
| US-09-D | As a user, I would like to ask up to 10 follow-up questions under a result, where each follow-up re-searches the legal corpus using my original facts plus the new question, so that I can dig deeper without re-entering my situation and every follow-up answer is still cited. | Medium |
| US-10-D | As a user, I would like to select exactly two jurisdictions and see a side-by-side table of how each treats my issue, so that I understand the differences if I'm moving or my dispute crosses state lines. | Medium |
| US-11-D | As a user, I would like to choose between "Simple" and "Detailed" explanations, so that answers match my comfort with legal language. | Medium |
| US-12-D | As a user I would like to have research alerts/saved searches that lets me save a query and receive updates when new relevant cases or laws appear so I can stay up to date on my legal work | Medium |
| US-13-D | As a user I would like to build a timeline in my case and record events, dates, communications, and documents chronologically within a matter, and see how different laws may have affected my case in different periods of time. | Medium |
| US-04-E | As a user, I would like clauses matching mandatory arbitration, auto-renewal, unilateral amendment, liability waiver, or non-compete to be labelled with that category and a one-line reason, so that I know what to look out for. | Medium |
| US-05-E | As a user, I would like to see the current processing stage and a clauses-analysed count while my document runs, and be able to leave the page without losing the job, so that I can tell it's still working. | Medium |
| US-06-E | As a user, I would like a list of all my uploaded documents where I can open, rename, or delete any of them, so that I can revisit past analyses and remove contracts I no longer want stored. | Medium |
| US-07-E | As a user, I would like to ask a question about a specific clause and get an answer of at most 150 words that quotes the clause and cites relevant law in my jurisdiction, so that I get clarification in context. | Medium |
| US-08-E | As a user, I would like each risk-flagged clause to show up to 3 statutes or cases from my jurisdiction that address that type of clause, so that I can see whether the law limits it (e.g. how my state treats non-competes). | Medium |
| US-02-F | As a user, I would like to search my matters by keyword and filter them by status, tag, and jurisdiction, with archived matters hidden unless I filter for them, so that I can find past research quickly and keep my board uncluttered. | Medium |
| US-05-F | As a user, I would like to bookmark a case, statute, or clause either into a specific matter or to a general saved-sources list, and pin bookmarks to the top of that list, so that key sources stay reachable. | Medium |
| US-06-F | As a user, I would like a timeline of activity within a matter, so that I can see how my research developed. | Medium |
| US-07-F | As a user, I would like to export a matter as a PDF or create a read-only share link that expires, so that I can bring my research to a consultation with an attorney. | Medium |
| US-01-G | As a user, I would like to see my past searches and re-run any of them with the new results shown next to the original results, so that I can retrace what I looked into and tell whether anything changed. | Medium |
| US-02-G | As a user, I would like to delete individual history entries, clear all history, or pause history recording, so that my past legal questions are not kept in the app. | Medium |
| US-03-H | As a user, I would like each answer labelled High, Moderate, or Low support with a tooltip explaining the rule, so that I know how much weight to give it. | Medium |
| US-04-H | As a user, I would like to rate a research answer or clause explanation thumbs up or down and choose a reason, so that the team can identify weak spots in retrieval or generation quality. | Medium |
| US-05-H | As a user, I would like to report a technical problem through a form that automatically captures what I was doing, and see a confirmation that it was sent, so that the team can reproduce it. | Medium |
| US-01-I | As a user, I would like to hover over or tap an unfamiliar legal term to see a plain-language definition, so that I don't have to leave the page to look it up. | Medium |
| US-02-I | As a user, I would like to copy any citation in Bluebook format, or copy all sources in a matter as one formatted list, so that I can paste them into my own documents. | Medium |
| US-03-I | As a user, I would like every error message to name what failed and whether retrying will help (e.g. "Upload failed: file over 20 MB. Try a smaller file."), so that I know my next step. | Medium |
| US-04-I | As a user, I would like one search box (also opened with Ctrl/Cmd+K) that finds my matters, documents, notes, and saved sources, so that I can reach any of my work from any page. | Medium |