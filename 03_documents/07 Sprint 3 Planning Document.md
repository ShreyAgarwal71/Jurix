# 07 Sprint 3 Planning Document Group 8 • Jurix

[Gantt.pdf](gantt/Sprint_3.pdf)

## Team Members

Shrey Agarwal, Khue Pham, Noah Pien, Rachel Rafik

## 1. Sprint Overview

Sprint 3 finishes into the complete product. Every page gets the same navigation bar, layout and components, and every page works on a phone and by keyboard. A refresh command updates the corpus every month, and every source states the date it is current through. The contract view labels risky clauses, shows the law behind each one and answers a user’s question about a clause. Legal terms in answers and explanations get plain-language definitions. A citation shows the exact passage it cites, and answers can be written in a simpler style. A matter can be exported as a PDF with its citations in Bluebook form. For their data, users get account deletion, a past-searches page and history controls, and ratings and problem reports let them send the team feedback. Every error message says what failed and what to do next.

| Track | Owner(s) | Deliverables by 12/04 |
| --- | --- | --- |
| Site and design | Rachel Rafik | One header, menu and footer on every page; every page restyled with shared components; the site usable by keyboard and at phone width; a matter exported as a PDF and citations copied in Bluebook form |
| Contract analysis | Shrey Agarwal, Noah Pien | Risk labels with a reason on arbitration, auto-renewal, amendment, waiver and non-compete clauses; up to three sources of law under each flagged clause; processing stages on the documents list; rename and delete documents; questions about a clause answered with citations |
| Research quality and currency | Noah Pien | The monthly refresh with a "current through" date on every source; the cited passage shown beside every citation; glossary definitions on legal terms; a Simple or Detailed answer style |
| Accounts, privacy and feedback | Khue Pham, Shrey Agarwal | Account deletion with a preview of what is removed; a past-searches page; delete, clear or pause research history; thumbs up or down with a reason on answers and explanations; a problem-report form; every error message names what failed and the next step |

### Scrum master and meetings

- **Scrum master (team leader):** Rachel Rafik
- **Standups:** every Wednesday and Saturday, about 30 minutes. Thanksgiving week is one standup on Monday 11/23
- **Sprint planning:** 11/09
- **Sprint review and retrospective:** 12/06

### Risks and challenges

- **The new design everyone builds on rests on one person**
    
    Rachel’s designs for the header, footer and components need to be on main by 11/22. If they aren’t, the frontend keeps its current styling for the rest of the sprint.
    
- **The redesign touches every page while the others add pages**
    
    Until the new design is done, new pages use the existing header. After that, every new page is built from the shared components. The restyling goes in small pull requests, one per page group, so that nobody’s branch conflicts with a whole-site change. The page-level defects found in Sprint 2 get fixed as each page is restyled. They don’t get tasks of their own, and their time comes out of US-03-B-02’s hours.
    
- **Four model features share the 20-calls-a-minute key**
    
    Risk labels, law lookups, clause questions and Simple answers all go through the pacing queue built in Sprint 2 (T-100), so a busy minute shows a wait message instead of an error. In the first week of each feature, its prompt is tested on the two sample contracts or the evaluation suite before the service is built, as the explanation prompt was in Sprint 2 (T-71).
    
- **The refresh depends on three outside sources and takes time**
    
    The U.S. Code release points, the Indiana Code download and CourtListener’s daily request limit can each fail or change. When a step fails, the previous data stays in place and the failure is reported on the status pages. A full Indiana re-ingestion takes about an hour. The refresh command accepts the same scope options as the ingestion commands, so before the demo we’ll do a small run instead of a full one.
    

## 2. Current Sprint Detail

### 2.1 User stories in this sprint

| ID | User Story | Priority | Owner(s) |
| --- | --- | --- | --- |
| US-03-B-01 | As a user, I would like the same navigation bar and footer on every page of Jurix, so that I can reach any part of it from wherever I am. | High | Rachel |
| US-03-B-02 | As a user, I would like every page of Jurix to share one layout and one set of controls, so that I can use each page the way I learned on the others. | High | Rachel |
| US-03-B-03 | As a user, I would like to use Jurix with only a keyboard and on a phone, so that it is comfortable on any screen and for any way of working. | High | Rachel |
| US-07-F | As a user, I would like to export a matter as a PDF and copy its citations in Bluebook form, so that I can bring my research to a consultation with an attorney and paste its sources into my own documents. *(US-02-I's citation copy is delivered here; the share link stays in the backlog.)* | Medium | Rachel |
| US-04-E | As a user, I would like clauses matching mandatory arbitration, auto-renewal, unilateral amendment, liability waiver, or non-compete to be labelled with that category and a one-line reason, so that I know what to look out for. | Medium | Shrey |
| US-08-E | As a user, I would like each risk-flagged clause to show up to 3 statutes or cases from my jurisdiction that address that type of clause, so that I can see whether the law limits it (e.g. how my state treats non-competes). | Medium | Shrey |
| US-06-E | As a user, I would like a list of all my documents that shows each one's processing stage and lets me open, rename or delete it, so that I can follow a running analysis and remove contracts I no longer want stored. *(US-05-E's stages and leaving the page without losing the job are delivered here.)* | Medium | Shrey |
| US-07-E | As a user, I would like to ask a question about a specific clause and get an answer of at most 150 words that quotes the clause and cites relevant law in my jurisdiction, so that I get clarification in context. | Medium | Noah |
| US-03-D (rest) | As a user, I would like each result to show its source name and the date the corpus was last refreshed, and the corpus to update at least monthly, so that I can judge whether the law I'm reading is current. *(Sprint 1 shipped the source name and the last-refreshed date; Sprint 3 adds the refresh itself, its monthly schedule and a "current through" statement on every source.)* | High | Noah |
| US-07-D (rest) | As a user, I would like to click a citation and see the exact source excerpt in a visually separate quote block with a link to the full text, so that I can verify the explanation and tell source text apart from AI-written text. *(Sprint 1 shipped the source view with the full text and its link; Sprint 3 adds the cited passage itself, beside the citation and first on the source page.)* | High | Noah |
| US-01-I | As a user, I would like to hover over or tap an unfamiliar legal term to see a plain-language definition, so that I don't have to leave the page to look it up. | Medium | Noah |
| US-11-D | As a user, I would like to choose between "Simple" and "Detailed" explanations, so that answers match my comfort with legal language. | Medium | Noah |
| US-03-A | As a user, I would like to delete my account through a confirmation dialog that lists exactly what will be removed, so that I control my own legal information. | Medium | Khue |
| US-01-G | As a user, I would like to see my past searches and re-run any of them with the new results shown next to the original results, so that I can retrace what I looked into and tell whether anything changed. | Medium | Khue |
| US-02-G | As a user, I would like to delete individual history entries, clear all history, or pause history recording, so that my past legal questions are not kept in the app. | Medium | Khue |
| US-04-H | As a user, I would like to rate a research answer or clause explanation thumbs up or down and choose a reason, so that the team can identify weak spots in retrieval or generation quality. | Medium | Khue |
| US-05-H | As a user, I would like to report a technical problem through a form that automatically captures what I was doing, and see a confirmation that it was sent, so that the team can reproduce it. | Medium | Khue |
| US-03-I | As a user, I would like every error message to name what failed and whether retrying will help (e.g. "Upload failed: file over 20 MB. Try a smaller file."), so that I know my next step. | Medium | Shrey |

### 2.2 Tasks and acceptance criteria by user story

#### US-03-B-01: The header, menu and footer on every page (9 hrs, Rachel)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-103 | Design tokens and the component set: the color, type, spacing and radius scales as shared variables on top of the Sprint 2 theme variables (T-77), and one component set (button, link, input, select, textarea, checkbox, card, badge, table, dialog, empty state, loading state, error text) in one folder with a short usage note for the team | Rachel | 4 |
| T-104 | The header and footer on every page: the primary links (Research, Matters, Documents, Settings, and Admin for administrators), the signed-in name and "Sign out", "Sign in" when signed out, a menu button at phone width, one page container with a single content width, and a footer with the "research, not legal advice" disclaimer and a link to the terms; the saved theme applied before the first paint on every page; on main by 11/22 | Rachel | 4 |
| T-105 | Tests: the header's links in order, the Admin link only for administrators, "Sign in" when signed out, the menu button at phone width, the footer on every route, the theme attribute set before paint | Rachel | 1 |

**Acceptance criteria (1–5)**

1. Given I am signed in, when I open any page of Jurix, including the terms, source, document and admin pages, then the same header appears with the same links in the same order (Jurix, Research, Matters, Documents, Settings, and Admin when I am an administrator) and my name with "Sign out".
2. Given I am signed out, when I open the landing page or the terms page, then the header shows "Sign in" and none of the account links.
3. Given a screen 375 px wide, when I open any page, then the navigation collapses into a menu button, every link is reachable from it, and the header does not scroll sideways.
4. Given the footer of any page, when I read it, then it carries the "research, not legal advice" disclaimer and a link to the terms.
5. Given my theme is set to Dark (or Light, or System), when I open any page, including the sign-in, terms, admin and document pages, then the page uses that theme from its first paint, with no flash of the other theme.

#### US-03-B-02: Every page in the new design (12 hrs, Rachel)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-106 | The research flow restyled with the shared components: the home page, the research form, the facts step, the results page and the answer page, each state they have (empty, loading, error, "cannot answer", the urgency banner) in one look; the page-level defects found in Sprint 2 fixed while each page is restyled | Rachel | 5 |
| T-107 | The workspace pages restyled: matters and the matter page, documents and the document page (clauses, explanations, labels, questions), settings, the source page, the terms page, and the sign-in, sign-up and reset pages | Rachel | 5 |
| T-108 | The admin pages restyled (statute status, case-law status, retrieval benchmark, evaluation, feedback, problem reports) and tests: every page renders inside the shell, no page keeps its own button or input styles, each empty, loading and error state renders | Rachel | 2 |

**Acceptance criteria (6–10)**

1. Given the research form, the upload box, the matter form and the settings form, when I compare them, then their inputs, labels, buttons and error texts share one look, and every primary action uses the same button style.
2. Given any page, when I count the clicks to start a new search, upload a document or open my matter board, then each takes at most 3 clicks (NFR-09).
3. Given the empty matter board, the empty documents list and the empty past-searches page, when I compare them, then each shows one sentence and one action button in the same style.
4. Given the research flow, when I move from the form to the facts, the results and the answer, then the four pages share one layout: the same page width, the same heading style and the same place for the step's main action.
5. Given the admin pages and the source page, when I compare them with the matter board, then their tables, cards and badges are the same components, and no page keeps a look of its own.

#### US-03-B-03: Jurix by keyboard and on a phone (7 hrs, Rachel)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-109 | Keyboard and focus: every control reachable by Tab in reading order with a visible focus ring, a "Skip to content" link on the first Tab, labels on every input, dialogs that trap focus and close with Escape, the header menu usable by keyboard | Rachel | 3 |
| T-110 | Screen sizes: every page checked at 375 px, 768 px and 1280 px; tables that turn into cards or scroll inside their own box at phone width; buttons and list links at least 44 px tall on a phone; AA contrast in both themes checked with the browser's color picker | Rachel | 3 |
| T-111 | Tests: the focus order of the research form and of a dialog, Escape closes a dialog, the skip link, the phone-width layout of the results page and the matter page | Rachel | 1 |

**Acceptance criteria (11–15)**

1. Given I use only the keyboard, when I press Tab through the research form, then every link and control receives a visible focus ring in reading order, and Enter on the focused "Save research request" submits it.
2. Given a confirmation dialog is open (for example "Delete" on a note), when I press Tab, then the focus stays inside the dialog, and Escape closes it without deleting.
3. Given a screen 375 px wide, when I open the home, results, answer, document and matter pages, then nothing scrolls sideways, and tables appear as cards or scroll inside their own box.
4. Given any page, when I press Tab once after it loads, then a "Skip to content" link appears, and Enter on it moves the focus to the page's content past the header.
5. Given a screen 768 px wide, when I open the results page and the matter page, then the text is readable without zooming, nothing overlaps, and every button in a list is big enough to tap.

#### US-07-F: Export a matter and copy its citations (7 hrs, Rachel)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-112 | The export view /matters/{id}/export: a print-styled page with the matter's name, description, jurisdiction, status and tags, its saved answers (text with markers and their sources), cases, statutes, documents and notes, the "research, not legal advice" disclaimer at the top and the bottom; "Export as PDF" opens the browser's print dialog (Save as PDF); the print stylesheet hides the header, the menu and the buttons | Rachel | 2.5 |
| T-113 | Citation copy: a Bluebook formatter for statutes ("Ind. Code § 32-31-3-12", "15 U.S.C. § 1681") and opinions (case name, reporter citation, court and year, from the stored citation fields); "Copy citation" on every source page and beside each source of an answer; "Copy all sources" on the matter page and the export view, copying one list with one citation per line, each source once, statutes first then cases | Rachel | 3.5 |
| T-114 | Tests: the export view renders every item type and the disclaimer twice, the print stylesheet hides the header and buttons, the Bluebook form of a statute and of a case, the copied list's order and de-duplication, "No sources to copy" on an empty matter | Rachel | 1 |

**Acceptance criteria (16–20)**

1. Given a matter with saved answers, cases, statutes, documents and notes, when I click "Export", then the export view shows all of them under the matter's name, with the "research, not legal advice" disclaimer at the top and at the bottom.
2. Given the export view, when I click "Export as PDF", then the browser's print dialog opens and its preview shows only the matter's content, without the header, the menu or any button, and I can save it as a PDF.
3. Given a source page, when I click "Copy citation", then "Copied" appears and the clipboard holds the citation in Bluebook form (for example "Ind. Code § 32-31-3-12" for a statute, or the case name with its reporter citation, court and year for an opinion).
4. Given an answer, when I look at its Sources list, then each source has "Copy citation", and the copied text is the same Bluebook form.
5. Given a matter with sources, when I click "Copy all sources", then the clipboard holds one list with one citation per line, each source once, statutes first then cases; on a matter with no sources the button is disabled with "No sources to copy".

#### US-04-E: Risk labels with a one-line reason on flagged clauses (9 hrs, Shrey)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-115 | Classification prompt and batching proven on the two sample contracts (the lease and the terms of service): five categories (mandatory arbitration, auto-renewal, unilateral amendment, liability waiver, non-compete) or "none", a reason of at most 25 words quoting the words that triggered it, about 10 clauses per model call with JSON keyed by clause number; measured against hand labels of both documents for misses and false labels | Shrey | 2.5 |
| T-116 | Classification service and endpoint: POST /documents/{id}/classify runs the batches under the shared key's pacing as an operation job, stores one row per flagged clause (category, reason, time) in `app.clause_risks`, reports progress for polling, skips clauses already labelled on a re-run | Shrey | 3 |
| T-117 | Frontend: "Label risky clauses" on the document page, the progress line "Labelled n of N clauses", a category badge on each flagged clause with its reason beneath labelled "Risk label (AI-written)", "n of N clauses flagged" in the header, a "Flagged clauses only" filter, a legend of the five categories with a one-sentence meaning each, and "Label the rest" after a failure | Shrey | 2.5 |
| T-118 | Tests: batches of 10, the 25-word cap, a clause with no category gets no row, a failed batch keeps the finished labels, a re-run skips labelled clauses, the filter and the legend render | Shrey | 1 |

**Acceptance criteria (21–26)**

1. Given a pasted document of five clauses, one per category, when I click "Label risky clauses" and it finishes, then each clause carries its own category label (Mandatory arbitration, Auto-renewal, Unilateral amendment, Liability waiver, Non-compete) and no other.
2. Given a flagged clause, when I read its label, then a reason of at most 25 words sits under the label, quotes words from the clause, and is marked "Risk label (AI-written)", visually separate from the clause text.
3. Given a clause with none of the five risks, when labelling finishes, then it carries no label.
4. Given labelling is running, when I watch the document page, then a progress line shows "Labelled n of N clauses" until it finishes, and the header then reads "n of N clauses flagged".
5. Given a labelled document, when I turn on "Flagged clauses only", then only the flagged clauses are listed, in document order, and turning it off shows every clause again.
6. Given a labelled document, when I reload the page or open it later, then the labels and reasons appear at once with no progress line, and the legend explains each of the five categories in one sentence.

#### US-08-E: The law behind each flagged clause (8 hrs, Shrey)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-119 | Law lookup per flagged clause: after the labels, one retrieval per flagged clause in the jurisdiction chosen for the document (the Settings default pre-selected), with the category's search text plus the clause text as the query, keeping at most three sources above the relevance gate; stored per clause with the rank and the matched excerpt, reused on reopen; run inside the classification job | Shrey | 3.5 |
| T-120 | Frontend: a jurisdiction picker beside "Label risky clauses"; "Law on this kind of clause" under each flagged clause with up to three sources (title or citation, a one-line excerpt, a link to the source page), the jurisdiction shown with it, and "No law found in your jurisdiction for this clause type" when nothing passes the gate | Shrey | 3 |
| T-121 | Tests: at most three sources, nothing stored for an unflagged clause, the gate respected, the federal-only scope returns no Indiana source, the stored sources reused on reopen, the empty state | Shrey | 1.5 |

**Acceptance criteria (27–31)**

1. Given a flagged clause and the scope "Indiana + federal law", when the law lookup finishes, then "Law on this kind of clause" lists at most three sources under the clause, each with its title or citation and a one-line excerpt, and each opens its source page.
2. Given a flagged clause for which no source passes the relevance gate, when the lookup finishes, then the section reads "No law found in your jurisdiction for this clause type" instead of a list.
3. Given the scope "Federal law only", when I read the sources under a flagged clause, then every one of them is a federal statute or opinion, or the "No law found" sentence appears.
4. Given a clause that is not flagged, when I look under it, then there is no law section.
5. Given a document whose lookups finished, when I reload the page or open it later, then the same sources appear at once and no new lookup runs.

#### US-06-E: The documents list with stages, rename and delete (9 hrs, Shrey)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-122 | Document stages on the API: `stage` and its progress on GET /documents and GET /documents/{id}, derived from the latest operation job: "explaining n of N", "labelling n of N", "ready" with the clause, explained and labelled counts, or "failed" with the job's reason; the upload response is unchanged, since text extraction and clause splitting finish inside the upload request | Shrey | 2 |
| T-123 | Frontend: the stage on each card of /documents and on the document page, polled every 2 seconds while a job runs; "Ready" with the counts; "Failed: <reason>" with "Try again" for the explanation and labelling jobs; the upload form shows "Extracting text…" while its request runs | Shrey | 2.5 |
| T-124 | PATCH /documents/{id} (title of 1 to 120 characters, the schema's limit) and DELETE /documents/{id}, which removes the clauses, explanations, risk labels, law lookups, clause questions, the stored file and the matter items that point to the document; owner-only | Shrey | 2 |
| T-125 | Frontend: rename in place from the list and the document page, delete with a confirmation naming the document, "Document not found" at a deleted document's address | Shrey | 1.5 |
| T-126 | Tests: each stage from its job, the failed state and "Try again", the rename limits, delete removes every dependent row and the file, another user's document is 404, a matter no longer lists the deleted document | Shrey | 1 |

**Acceptance criteria (32–39)**

1. Given I upload a file, when the upload runs, then the upload form shows "Extracting text…", and the document then appears in my list as "Ready" with its clause count and "none explained".
2. Given I click "Explain clauses" or "Label risky clauses", when the job runs, then the document's card on /documents and its page show "Explaining clauses (n of N)" or "Labelling clauses (n of N)", updating without my reloading the page.
3. Given a job is running, when I leave the page and come back later, then the stage shown is the current one and the work has continued without me.
4. Given a job that failed (for example one interrupted by a server restart), when I look at the card, then it reads "Failed: <reason>", and the document page offers "Try again", which continues from the clauses already done.
5. Given a finished document, when I look at its card, then it reads "Ready" with the number of clauses and how many are explained and labelled.
6. Given a document, when I rename it from the list or from its page, then the new title appears in the list, on the page and in every matter that lists the document.
7. Given a document, when I click "Delete" and confirm in the dialog, then it disappears from the list, its address shows "Document not found", and a matter that listed it no longer shows it under Documents. When I cancel the deletion, the document stays.
8. Given the rename box, when I clear the title or type more than 120 characters, then saving is refused with "Title is required" or "Title must be 120 characters or fewer" and nothing changes.

#### US-07-E: Ask a question about a clause (8 hrs, Noah)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-127 | Clause question service and endpoint: POST /documents/{id}/clauses/{clause_id}/questions takes a question of 5 to 500 characters and a jurisdiction; retrieval for the clause text plus the question in that scope; the clause and the question fed to the existing generation prompt as its single fact with a 150-word cap; the two citation checks and the advice check unchanged; the question, the answer, its sources and its validation report stored in `app.clause_questions`; the "cannot answer" responses reused when nothing passes | Noah | 4.5 |
| T-128 | Frontend: "Ask about this clause" under each clause with the question box and the jurisdiction (the Settings default pre-selected), the clause quoted in a separate quote block above the answer, citation markers opening source pages, the "Checked" line and the removed-sentence list as on research answers, questions listed newest first under their clause | Noah | 2.5 |
| T-129 | Tests: the 150-word cap, every sentence cited, a dropped sentence counted in the report, the cannot-answer case stores no partial answer, the length limits refused, another user's document is 404, the list order | Noah | 1 |

**Acceptance criteria (40–45)**

1. Given a clause, when I type a question of 5 to 500 characters in "Ask about this clause" and submit it, then an answer of at most 150 words appears under the clause, with the clause's text quoted in a visually separate block above the answer.
2. Given the answer, when I read it, then every sentence ends with a citation marker, and each marker opens the source page of a statute or opinion in the jurisdiction I chose for the question.
3. Given the answer, when I read below it, then a "Checked" line says how many sentences were kept and how many were removed by the citation checks, as on research answers.
4. Given a question that the law in my jurisdiction does not answer, when the check finishes, then I see "Jurix cannot answer this from <scope>" with the reason and no partial answer.
5. Given a clause I asked about before, when I reload the page or open the document later, then my questions and their answers are listed under the clause, newest first.
6. Given a question shorter than 5 or longer than 500 characters, when I submit it, then it is refused with a message naming the limit, and a document that belongs to another account shows "Document not found".

#### US-03-D (rest): The monthly refresh and a "current through" date on every source (8 hrs, Noah)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-130 | Refresh command `python -m app.ingestion.refresh`: finds the newest U.S. Code release point and re-ingests the changed titles, re-ingests the Indiana Code, and adds the Indiana opinions newer than the last run through CourtListener within its daily limit; the chunks of sections no longer in the source are removed; each source is one `corpus_runs` row with the counts of sections added and removed; a step that fails after 3 attempts is marked failed and the previous data stays searchable; the same `--titles` and `--limit` options as the ingestion commands, so that a small run can be made before a demo | Noah | 3.5 |
| T-131 | "Current through" statements: each run stores a label (the release point's name for the U.S. Code, the edition and download date for the Indiana Code, the newest opinion's date for case law), shown on every source page, under each result's source name beside the last-refreshed date, and on the admin status pages with the run's counts | Noah | 2 |
| T-132 | The monthly schedule: a scheduled entry on the machine that runs the API, running the command on the first day of each month and keeping its log; the next scheduled date computed from the last successful run and shown on the status pages; a README section on running it by hand | Noah | 1.5 |
| T-133 | Tests: a removed section's chunks deleted and counted, an added section counted, a failed step leaves the previous rows and its row reads failed, the statement derived from the latest successful run, the next date | Noah | 1 |

**Acceptance criteria (46–50)**

1. Given a source page (a statute section or an opinion), when it loads, then under the source it says "Current through <label and date>" for that corpus, taken from the latest successful refresh.
2. Given the results page, when I read a hit, then its source name shows the corpus's "current through" date beside the last-refreshed date.
3. Given the admin statute and case-law status pages, when I open them, then the latest refresh is listed with its date, its outcome and its counts of sections added and removed.
4. Given the status pages, when I read them, then they show the date of the next scheduled refresh, one month after the last successful one.
5. Given a refresh run that failed (one is kept in the history), when I open the status page, then it reads "Failed" with the step and its reason, and the law from before that run is still searchable.

#### US-07-D (rest): The cited passage beside every citation (6 hrs, Noah)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-134 | The passage beside the citation: clicking a citation marker on a research answer or a clause answer opens a popover with the exact cited passage as a quote block, visually separate from the answer, and "Open the full text"; the answer's sources carry the passage, so no extra request is made | Noah | 2.5 |
| T-135 | The cited passage on the source page: /sources/{id} shows the passage first, as a quote block headed "Cited passage", with the whole section or opinion below it and a "Jump to the passage" link that scrolls to and highlights its place in the full text; a source opened from the results page shows the hit's passage the same way | Noah | 2.5 |
| T-136 | Tests: the popover's text equals the stored passage, the source page with and without a cited passage, the jump link, the results-page path, the clause-answer path | Noah | 1 |

**Acceptance criteria (51–55)**

1. Given an answer, when I click a citation marker, then a popover shows the exact passage the sentence cites as a quote block, visually separate from the answer, with "Open the full text".
2. Given the popover, when I click "Open the full text", then the source page opens with that passage first, in a quote block headed "Cited passage", and the whole section or opinion below it.
3. Given the source page, when I click "Jump to the passage", then the full text scrolls to the passage and highlights it.
4. Given a hit on the results page, when I open its source, then the source page shows the hit's passage the same way, first and in a quote block.
5. Given a clause question's answer, when I click one of its markers, then the same popover appears and "Open the full text" opens the same source page.

#### US-01-I: Glossary definitions on legal terms (6 hrs, Noah)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-137 | The glossary: `app.glossary_terms` (term, a definition of at most 40 words, an optional "see also") seeded from a JSON file of about 40 terms written by the team (lease, lessor, lessee, security deposit, statute, opinion, holding, jurisdiction, liability, indemnify, arbitration, waiver, consideration, breach, damages, remedy, notice, tenant, landlord, eviction and the like), GET /glossary; a matcher that marks whole-word, longest-first matches in answer sentences and clause explanations only, never in quoted clause or statute text, one mark per term per page | Noah | 3 |
| T-138 | Frontend: a dotted underline on each matched term, a tooltip on hover or tap with the definition and the label "Glossary", a /glossary page listing every term alphabetically with a search box, linked from the footer | Noah | 2.5 |
| T-139 | Tests: the matcher (whole words, longest first, quoted text skipped, one mark per term), the tooltip, the glossary page and its search | Noah | 0.5 |

**Acceptance criteria (56–59)**

1. Given an answer, when I read it, then the legal terms in it carry a dotted underline, and hovering over or tapping one shows a tooltip with a definition of at most 40 words labelled "Glossary".
2. Given a clause explanation, when I read it, then its legal terms carry the same underline and tooltip, while the clause's own text and quoted statute text are never underlined.
3. Given a term that appears several times on a page, when I look at it, then only its first appearance is underlined.
4. Given the footer's "Glossary" link, when I open /glossary, then every term is listed alphabetically with its definition, and typing in the search box narrows the list as I type.

#### US-11-D: A Simple or Detailed answer style (6 hrs, Noah)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-140 | The Simple prompt variant proven on the evaluation suite's eight cases: sentences of at most 25 words, everyday words, at most 120 words in all, the same citation rules and the same checks; the suite runs both styles and reports each case's Flesch-Kincaid grade per style with the two averages | Noah | 2 |
| T-141 | The setting: "Answer style" (Detailed, the current style, or Simple) on /settings through /users/me, applied to every new answer; the answer page shows "Style: Simple" or "Style: Detailed", the word count and the longest sentence's length under the "Checked" line | Noah | 3 |
| T-142 | Tests: the setting saved and read, a new answer in the chosen style, the Simple caps measured, the style and counts shown, both styles in the report | Noah | 1 |

**Acceptance criteria (60–63)**

1. Given /settings, when I choose "Simple" or "Detailed" under "Answer style" and save, then the setting is shown when I return, and my next answer is written in that style, which the answer page names ("Style: Simple").
2. Given a Simple answer, when I read the line under "Checked", then it shows the word count, at most 120, and the longest sentence's length, at most 25 words.
3. Given a Simple answer, when I read it, then every sentence still ends with a citation marker and the "Checked" line is present, the same as for a Detailed answer.
4. Given the evaluation page, when I open the newest run, then each case shows a Flesch-Kincaid grade for both styles, or "not measured" where a style kept no sentence, and the Simple average is lower than the Detailed one over the cases that passed in both styles.

#### US-03-A: Delete my account (9 hrs, Khue)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-143 | GET /users/me/deletion-preview (the counts of matters, notes, documents, research requests and answers) and DELETE /users/me, which removes in one transaction the matters, matter items, notes, documents with their clauses, explanations, labels, questions and files, research requests with facts, retrievals and answers, operation jobs, ratings, problem reports, the terms acceptance and the user row, then deletes the sign-in provider's user; a failure before the provider step rolls everything back | Khue | 5 |
| T-144 | Frontend: "Delete my account" in Settings opens a dialog that lists the counts from the preview, enables "Delete my account" only after I type DELETE, signs me out to the landing page with "Your account and its data were deleted", and shows "Deletion did not complete, nothing was removed. Try again." on a failure | Khue | 3 |
| T-145 | Tests: the preview counts, every table empty for the user after deletion while another user's rows stay, the rollback on a failing step, the typed confirmation, the sign-out | Khue | 1 |

**Acceptance criteria (64–68)**

1. Given /settings, when I click "Delete my account", then a dialog lists exactly what will be removed with counts: my matters, notes, documents, research requests and answers, and the account itself.
2. Given the dialog, when I type anything other than DELETE, then the "Delete my account" button stays disabled; typing DELETE enables it.
3. Given the dialog, when I cancel, then nothing changes and I am still signed in with all my data.
4. Given the dialog, when I type DELETE and confirm, then I am signed out to the landing page, which says "Your account and its data were deleted".
5. Given my account was deleted, when I sign up again with the same email address, then I get a fresh account that shows the terms page first and has no matters, documents or past searches.

#### US-01-G: Past searches, re-run beside the original (6 hrs, Khue)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-146 | GET /research/queries gains the fields the page needs (date, scope, the description's first line, the outcome: answered, no answer or not finished) and paging; "Run again" returns the new retrieval with the comparison against the original (the existing comparison) | Khue | 2 |
| T-147 | Frontend: the "Past searches" page at /research/history, every request newest first with its date, scope, first line and outcome, "Open" to its results or answer, "Run again" showing the new results beside the original in two columns with the hits that moved, appeared or disappeared marked; a link from the results page's picker and from the header's Research menu | Khue | 3 |
| T-148 | Tests: the list and its order, the outcome labels, Run again's two columns and its markers, another user's request is 404, the empty state | Khue | 1 |

**Acceptance criteria (69–73)**

1. Given I have run research requests, when I open "Past searches", then every request is listed newest first with its date, its scope, the first line of its description and its outcome ("Answered", "No answer" or "Not finished").
2. Given a past search, when I click "Open", then its results page opens, or its answer page when it has an answer.
3. Given a past search, when I click "Run again", then the new results appear beside the original results in two columns, and each hit that moved, appeared or disappeared is marked.
4. Given the two columns, when nothing changed, then the page says "Same results as the original run".
5. Given I have run no research request yet, when I open "Past searches", then it shows one sentence and a button that starts a new research request.

#### US-02-G: Delete, clear or pause my research history (6 hrs, Khue)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-149 | DELETE /research/queries/{id} (one request with its facts, retrieval and answer), DELETE /research/queries (every request not saved in a matter, the count returned; saved means linked by a matter or added to one as an answer), and `history_paused` on /users/me; while paused a new request is marked unrecorded, left out of the past-searches list and deleted when the user's next request starts | Khue | 3 |
| T-150 | Frontend: "Delete" on each past search with a confirmation, "Clear all history" with the count in its confirmation, saved requests marked "Saved in <matter>" and kept, "Pause history recording" in Settings, and a banner on the research form while paused | Khue | 2 |
| T-151 | Tests: a deleted request and its answer are gone, a saved request survives "Clear all", a paused request is unlisted and deleted when the next one starts, resuming records again, another user's request is 404 | Khue | 1 |

**Acceptance criteria (74–78)**

1. Given my past searches, when I click "Delete" on one and confirm, then it disappears from the list, its address shows "Research request not found", and its answer no longer opens.
2. Given my past searches, when I click "Clear all history" and confirm the count shown, then every request that is not saved in a matter is deleted, and the saved ones stay, marked "Saved in <matter>".
3. Given /settings, when I turn on "Pause history recording", then the research form shows "History recording is paused" and a new request I run does not appear in my past searches.
4. Given a request run while paused, when I start my next request, then the paused request's address shows "Research request not found".
5. Given I turn recording back on, when I run a new request, then it appears in my past searches again.

#### US-04-H: Rate an answer or an explanation (7 hrs, Khue)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-152 | `app.feedback` (target type answer or explanation, target id, rating up or down, reason, a comment of at most 500 characters, time) with POST /feedback (one rating per person and target; a second call replaces it) and GET /admin/feedback (totals per target type and reason, the latest 50 with links); the reasons: "Wrong or outdated law", "Hard to understand", "Missing something important", "Not about my situation", "Other" | Khue | 3 |
| T-153 | Frontend: thumbs up and down under each answer and each clause explanation; thumbs down opens the reason list with an optional comment; "Thanks for the feedback" after sending; my choice highlighted on reload | Khue | 2 |
| T-154 | Admin page /admin/feedback: the totals, the reason counts, and the latest 50 ratings with the date, the target (the answer, or the document title and clause number) and a link to it; no email address shown | Khue | 1 |
| T-155 | Tests: one rating per person and target, the replacement, the reasons list, the comment cap, the admin totals, a non-admin gets the admin message | Khue | 1 |

**Acceptance criteria (79–83)**

1. Given an answer or a clause explanation, when I click thumbs up, then it is recorded at once and "Thanks for the feedback" appears; when I click thumbs down, then a list of reasons appears ("Wrong or outdated law", "Hard to understand", "Missing something important", "Not about my situation", "Other") with an optional comment of at most 500 characters.
2. Given I rated an item, when I reload the page, then my choice is still highlighted, and clicking the other thumb replaces my rating instead of adding a second one.
3. Given my rating, when I read the answer or explanation afterwards, then its text, citations and "Checked" line are unchanged.
4. Given I am an administrator, when I open /admin/feedback, then I see the totals of up and down ratings per target type, the count per reason, and the latest 50 ratings with their date and a link to the answer or document, without any user's email address.
5. Given a rating on a clause explanation, when I read it on /admin/feedback, then it names the document's title and the clause number.

#### US-05-H: Report a technical problem (6 hrs, Khue)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-156 | `app.problem_reports` (page address, time, browser, the last failed request's error code and request id when there was one, a description of 10 to 2,000 characters, status open or resolved) with POST /problem-reports (returns the reference number), GET /problem-reports/mine, GET /admin/problem-reports and PATCH to resolve | Khue | 2.5 |
| T-157 | Frontend: "Report a problem" in the footer opens a form prefilled with the captured context (from the request helper's failure record, T-159), each field visible, and a description box; "Report sent. Reference R-<n>." on success; "My reports" in Settings listing my reports with their status; /admin/problem-reports newest first with a "Resolved" button | Khue | 3 |
| T-158 | Tests: the context captured, the description limits, the reference number, my reports, the admin list and resolve, a non-admin gets the admin message | Khue | 0.5 |

**Acceptance criteria (84–88)**

1. Given any page, when I click "Report a problem" in the footer, then a form opens prefilled with the page address, the time, my browser, and the last failed request's error code and request id when there was one, each shown so that I can see what will be sent, plus a description box.
2. Given a description of 10 to 2,000 characters, when I send the report, then I see "Report sent. Reference R-<n>."
3. Given a description outside those limits, when I send, then it is refused with the limit named and my text is kept.
4. Given I sent reports, when I open "My reports" in Settings, then each is listed with its reference, date and status ("Open" or "Resolved").
5. Given I am an administrator, when I open /admin/problem-reports, then I see the reports newest first with their captured context and description, and marking one "Resolved" moves it out of the open list and changes its status in the reporter's "My reports".

#### US-03-I: Error messages that name the failure and the next step (6 hrs, Shrey)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-159 | The error catalogue completed: every code the API returns has a message that names what failed and a `retryable` flag; the codes that still arrive as a generic failure (`research_query_not_found`, `source_not_found`) mapped; the shared request helper records the last failed request's code, request id and time (read by US-05-H) and turns a network failure into "Jurix could not be reached. Check your connection and try again." | Shrey | 2.5 |
| T-160 | Frontend: one error component used on every page: the message, a "Try again" button when the failure is retryable, the next step otherwise, and a small "Reference: <code>, request <id>" line; one pattern for every form's validation text ("<Field> is required", "<Field> must be at most n characters"), applied to the research, upload, paste, matter, note, settings and rename forms | Shrey | 2.5 |
| T-161 | Tests: every code has a message, the retryable rendering, the mapped codes, the offline case, the reference line, the validation pattern on two forms | Shrey | 1 |

**Acceptance criteria (89–92)**

1. Given any action fails, when I read the message, then it names what failed and ends with the next step: a failure that may pass on a retry ends with "Try again." and shows a "Try again" button, and one that needs a change says what to change (for example "Upload failed: the file is over 20 MB. Choose a smaller file.").
2. Given Jurix cannot reach its server, when a request fails, then I see "Jurix could not be reached. Check your connection and try again.".
3. Given a source or a research request that does not exist, when I open its address, then I see "Source not found" or "Research request not found", not a generic failure message.
4. Given any error message or form validation message, when I read it, then the main text is a complete sentence without a code in it, every form names the field and the limit the same way, and a failed request's code and request id appear below the message as a small "Reference" line that I can quote in a problem report.

#### Shared tasks (not tied to one story)

| Task | Description | Owner | Hours |
| --- | --- | --- | --- |
| T-162 | API contract v0.4 agreed at the kickoff: document stages, rename and delete, risk labels and law lookups, clause questions, the refresh and current-through fields, the cited passage, the glossary, the answer style, account deletion, past searches and history controls, feedback and problem reports, the export view, with examples and the error codes | Shrey | 2 |
| T-163 | Integration check, week 2 (11/22): pull main, run every gate, open every route, fix or report before the weekend | Noah | 1 |
| T-164 | Integration check, week 4 (12/03): pull main, every gate, every route, the demo script written with the data each criterion needs prepared, the servers warmed up | Noah | 1 |

### 2.3 Workload summary

| eam member | Week 1 (11/09–11/15) | Week 2 (11/16–11/22) | Week 3 (11/23–11/29) | Week 4 (11/30–12/06) | Total hours |
| --- | --- | --- | --- | --- | --- |
| Khue Pham | US-03-A, US-05-H (10.5) | US-01-G, US-02-G, US-05-H (11) | US-02-G, US-04-H (8) | US-03-A, US-01-G, US-02-G, US-04-H, US-05-H tests (4.5) | 34 |
| Rachel Rafik | US-03-B-01 (9) | US-03-B-02, US-07-F (9) | US-03-B-02, US-07-F (10) | US-03-B-03 (7) | 35 |
| Noah Pien | US-07-E, US-03-D (rest) (9) | US-07-E, US-03-D (rest), US-07-D (rest), T-163 integration check (12) | US-03-D (rest), US-07-D (rest), US-01-I, US-11-D (10) | US-11-D, T-164 integration check (5) | 36 |
| Shrey Agarwal | T-162 API contract, US-04-E (10) | US-04-E, US-08-E, US-03-I (10.5) | US-08-E, US-06-E (9) | US-06-E (4.5) | 34 |
| Team | 38.5 hrs | 42.5 hrs  | 37 hrs | 21 hrs | 139 |

## 3. Backlog (Ice Box)

### Remaining

| ID | User Story | Priority |
| --- | --- | --- |
| US-05-A | As a user, I would like to see every device where I am logged in and sign out of any of them remotely, so that I can secure my legal research if I used a shared or lost device. | Medium |
| US-08-D | As a user, I would like each case in my results to show a summary of at most 60 words with court, date, and jurisdiction, so that I can scan results before opening them. | Medium |
| US-09-D | As a user, I would like to ask up to 10 follow-up questions under a result, where each follow-up re-searches the legal corpus using my original facts plus the new question, so that I can dig deeper without re-entering my situation and every follow-up answer is still cited. | Medium |
| US-10-D | As a user, I would like to select exactly two jurisdictions and see a side-by-side table of how each treats my issue, so that I understand the differences if I'm moving or my dispute crosses state lines. | Medium |
| US-12-D | As a user I would like to have research alerts/saved searches that lets me save a query and receive updates when new relevant cases or laws appear so I can stay up to date on my legal work | Medium |
| US-13-D | As a user I would like to build a timeline in my case and record events, dates, communications, and documents chronologically within a matter, and see how different laws may have affected my case in different periods of time. | Medium |
| US-02-F | As a user, I would like to search my matters by keyword and filter them by status, tag, and jurisdiction, with archived matters hidden unless I filter for them, so that I can find past research quickly and keep my board uncluttered. | Medium |
| US-05-F | As a user, I would like to bookmark a case, statute, or clause either into a specific matter or to a general saved-sources list, and pin bookmarks to the top of that list, so that key sources stay reachable. | Medium |
| US-06-F | As a user, I would like a timeline of activity within a matter, so that I can see how my research developed. | Medium |
| US-07-F (rest) | A read-only share link to a matter that expires, so that I can send my research to an attorney without an account. | Medium |
| US-03-H | As a user, I would like each answer labelled High, Moderate, or Low support with a tooltip explaining the rule, so that I know how much weight to give it. | Medium |
| US-04-I | As a user, I would like one search box (also opened with Ctrl/Cmd+K) that finds my matters, documents, notes, and saved sources, so that I can reach any of my work from any page. | Medium |
