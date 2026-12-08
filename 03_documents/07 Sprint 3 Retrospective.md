# 07 Sprint 3 Retrospective Group 8 • Jurix

## Team Members

Shrey Agarwal, Khue Pham, Noah Pien, Rachel Rafik

### What went well during Sprint 3?

We met our sprint goal, and Jurix is now the full product we planned. By the end of the sprint, a user can:

- Use the same header, menu and footer on every page, all in one design, with a keyboard or on a phone
- Watch a document’s processing stage, rename or delete the document, label its risky clauses, and read the law behind each flagged clause
- Ask a question about a clause and get a cited answer of 150 words or fewer
- See the cited passage beside every citation, read glossary definitions on legal terms, and choose a Simple or Detailed answer
- See what date each source is current through, with a refresh every month to keep it up to date
- Export a matter as a PDF and copy its citations in Bluebook form
- Delete their account, re-run or delete past searches, pause their history, rate answers and explanations, and report a problem
- Read error messages that say what failed and what to do next

All 18 planned stories are merged to `main`. We merged 30 PRs (#58 to #87). In the last full run, 1,591 backend tests and 694 frontend tests passed, and lint, type checks and the production build were clean. Some changes we made after the last two sprints paid off:

- The new header, footer and components were on main on 11/15, a week before the 11/22 deadline in our risk list, so every page built after that used the shared components from the start.
- We tested each new model feature’s prompt before building its service, like we did with T-71 in Sprint 2. Shrey checked the risk prompt against both sample contracts and four more examples, and Noah measured the Simple style on the evaluation suite before adding the setting.
- All four new model features (risk labels, law lookups, clause questions and Simple answers) go through the T-100 pacing queue from Sprint 2, so a busy minute shows a wait message instead of an error.
- The run-through says who owns each step, and it uses prepared documents and saved answers where it can, so fewer demo steps have to wait on the Purdue GenAI service.

---

#### US-03-B-01: The header, menu and footer on every page

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-103 | Design tokens and the shared component set with a usage note | 4 hours | Rachel |
| T-104 | The header and footer on every page, the phone-width menu, and the theme before first paint | 4 hours | Rachel |
| T-105 | Tests for the links, the Admin link, Sign in, the menu, the footer and the theme | 1 hour | Rachel |

**Completed**

The header, menu and footer went to main on 11/15 in PR #64, a week early. Every page has the same links in the same order. The Admin link shows only for administrators, and signed-out users see “Sign in.” On a phone, the links fold into a Menu button. The footer has the disclaimer and a link to the terms. The saved theme loads before the page paints, so a page never flashes the other theme.

#### US-03-B-02: Every page in the new design

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-106 | The research flow restyled with the shared components, with every state it has | 5 hours | Rachel |
| T-107 | The workspace pages restyled: matters, documents, settings, source, terms and sign-in | 5 hours | Rachel |
| T-108 | The admin pages restyled, and tests that every page uses the shared design | 2 hours | Rachel |

**Completed**

We restyled the research flow, the workspace pages and the admin pages between 11/22 and 12/03. The four research pages have the same width, heading style and step bar, and the main action is in the same place on each. A test checks that a new search, an upload and the matter board are each at most three clicks away. The admin pages are now tabs, and they use the same tables, cards and badges as the matter board. On 12/02 we gave the internal pages a second pass in a soft glass pastel design, with tiles on the home page, a bento layout for Settings and the gavel logo. We also added a landing page with a 3D gavel at /landing on 12/03, which wasn’t in the plan.

#### US-03-B-03: Jurix by keyboard and on a phone

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-109 | Keyboard and focus: Tab order, focus rings, the skip link, labels, dialogs and the header menu | 3 hours | Rachel |
| T-110 | Screen sizes at 375, 768 and 1280 px, 44 px controls, and AA contrast in both themes | 3 hours | Rachel |
| T-111 | Tests for focus order, dialogs, Escape, the skip link and the phone layouts | 1 hour | Rachel |

**Completed**

Pressing Tab once on any page shows “Skip to content.” Dialogs keep the focus inside them, close with Escape without deleting anything, and return the focus to where it was. The header menus work by keyboard too. We darkened the hint and brass text so they pass AA contrast in both themes. At 375 px nothing scrolls sideways, and tables either turn into cards or scroll inside their own box.

#### US-07-F: Export a matter and copy its citations

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-112 | The export view with Export as PDF through the print dialog | 2.5 hours | Rachel |
| T-113 | The Bluebook formatter, Copy citation, and Copy all sources | 3.5 hours | Rachel |
| T-114 | Tests for the export view, the print styles, the Bluebook form and the copied list | 1 hour | Rachel |

**Completed**

Export opens a print-ready view of the matter with its answers, cases, statutes, documents and notes, and the disclaimer at the top and bottom. Export as PDF opens the print dialog. The printed page leaves out the header, menu and buttons, and it prints black on white even in the dark theme. Copy citation, on every source page and next to each source of an answer, copies the Bluebook form, like “Ind. Code § 32-31-3-12 (2026).” Copy all sources copies one list with each source once and statutes first. On an empty matter that button is disabled and reads “No sources to copy.”

#### US-04-E: Risk labels with a one-line reason on flagged clauses

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-115 | Classification prompt and batching proven on the two sample contracts | 2.5 hours | Shrey |
| T-116 | Classification service and endpoint with pacing, progress and re-run skipping | 3 hours | Shrey |
| T-117 | Label risky clauses, the progress line, badges and reasons, the filter and the legend | 2.5 hours | Shrey |
| T-118 | Tests for batches, the 25-word cap, failed batches, re-runs, the filter and the legend | 1 hour | Shrey |

**Completed**

Before building the service, we checked the prompt against both sample contracts and four more examples. While labelling runs, the page shows “Labelled n of N clauses.” Each flagged clause gets a category badge and a reason of 25 words or fewer, marked “Risk label (AI-written).” Above the list are a Flagged clauses only filter and a legend of the five categories. If a batch fails, the finished labels stay and “Label the rest” continues from there. The whole story merged on 11/11, in the first week.

#### US-08-E: The law behind each flagged clause

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-119 | One law lookup per flagged clause in the chosen jurisdiction, stored and reused | 3.5 hours | Shrey |
| T-120 | The jurisdiction picker and “Law on this kind of clause” under each flagged clause | 3 hours | Shrey |
| T-121 | Tests for the three-source cap, the gate, the federal scope, reuse and the empty state | 1.5 hours | Shrey |

**Completed**

After labelling, each flagged clause lists up to three sources from the chosen jurisdiction under “Law on this kind of clause.” Each source has a one-line excerpt and a link to its source page. The sources are saved, so reopening the document shows them right away with no new lookup. Switching back to a jurisdiction that already finished shows its saved sources too.

#### US-06-E: The documents list with stages, rename and delete

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-122 | Document stages on the API, from the latest operation job | 2 hours | Shrey |
| T-123 | Stages on the cards and the document page, polled every 2 seconds, with “Try again” | 2.5 hours | Shrey |
| T-124 | Rename and delete endpoints, with every dependent row and the file removed | 2 hours | Shrey |
| T-125 | Rename in place and delete with a confirmation | 1.5 hours | Shrey |
| T-126 | Tests for stages, retries, title limits, ownership and deletion cleanup | 1 hour | Shrey |

**Completed**

The stage shows on each document’s card and page and updates every 2 seconds, so users can leave while clauses are being explained and come back to find the job still running. A failed job reads “Failed: <reason>,” and “Try again” picks up from the clauses already done. Users can rename a document (1 to 120 characters) from the list or its page. Delete asks first, then removes the analysis, feedback, jobs and matter links together. It’s blocked while a job is running.

#### US-03-I: Error messages that name the failure and the next step

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-159 | The error catalogue completed, the not-found codes mapped, and the last failed request recorded | 2.5 hours | Shrey |
| T-160 | One error component on every page and one pattern for form validation | 2.5 hours | Shrey |
| T-161 | Tests for every code, retries, the mapped codes, offline, the reference line and validation | 1 hour | Shrey |

**Completed**

Every error code the API returns now has a sentence that says what failed and whether trying again will help. If a retry might work, the message has a “Try again” button, and every message has a small Reference line below it with the code and request id. With no connection, users see “Jurix could not be reached. Check your connection and try again.” A missing source or research request now says “Source not found” or “Research request not found.” Every form names the field and its limit the same way.

#### US-07-E: Ask a question about a clause

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-127 | Clause question service and endpoint, reusing the answer checks | 4.5 hours | Noah |
| T-128 | “Ask about this clause” with the clause quoted above a cited answer | 2.5 hours | Noah |
| T-129 | Tests for the 150-word cap, citations, the report, cannot-answer, limits, 404 and order | 1 hour | Noah |

**Completed**

Every clause has “Ask about this clause” under it. The answer quotes the clause in its own block, is 150 words or fewer, and cites every sentence. It runs through the same citation and advice checks as research answers and shows the same “Checked” line. If the law in the chosen jurisdiction doesn’t answer the question, users get the cannot-answer message and no partial answer. Questions are listed under their clause, newest first.

#### US-03-D (rest): The monthly refresh and a “current through” date on every source

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-130 | The refresh command for the U.S. Code, the Indiana Code and new Indiana opinions | 3.5 hours | Noah |
| T-131 | “Current through” on every source page, search hit and status page | 2 hours | Noah |
| T-132 | The monthly schedule, the next scheduled date and the README section | 1.5 hours | Noah |
| T-133 | Tests for added and removed sections, failed steps, the statement and the next date | 1 hour | Noah |

**Completed**

This story had been left over since Sprint 1. `python -m app.ingestion.refresh` re-ingests the U.S. Code and the Indiana Code, and it adds new Indiana opinions as far as CourtListener’s daily limit allows. Each source records how many sections were added and removed. If a step fails three times, it’s marked failed and the old data stays searchable. Every source page and search hit shows a “Current through” date. The status pages list each run and the next refresh, which is scheduled for the 1st of the month. The December 1 run added 27 opinions and is current through November 30.

#### US-07-D (rest): The cited passage beside every citation

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-134 | A popover with the exact cited passage and “Open the full text” | 2.5 hours | Noah |
| T-135 | The cited passage first on the source page, with “Jump to the passage” | 2.5 hours | Noah |
| T-136 | Tests for the popover, the source page, the jump link and both link paths | 1 hour | Noah |

**Completed**

Clicking a citation marker opens a popover with the exact passage it cites and “Open the full text.” The source page shows that passage first, under “Cited passage,” and “Jump to the passage” scrolls down to it in the full text and highlights it. Clause answers use the same popover, since both share one component. During review we found a NUL character in a link’s id that caused a 500 error, and we fixed it before merging.

#### US-01-I: Glossary definitions on legal terms

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-137 | The glossary table, GET /glossary, and the whole-word matcher | 3 hours | Noah |
| T-138 | The dotted underline and tooltip, and the /glossary page with search | 2.5 hours | Noah |
| T-139 | Tests for the matcher, the tooltip, the glossary page and its search | 0.5 hours | Noah |

**Completed**

We seeded 44 terms, four more than planned. Legal terms in answers and clause explanations get a dotted underline and a “Glossary” tooltip. Only a term’s first appearance on the page is underlined, and quoted clause or statute text never is. The /glossary page lists every term in alphabetical order with a search box, and the footer links to it.

#### US-11-D: A Simple or Detailed answer style

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-140 | The Simple prompt proven on the evaluation suite, with both styles in the report | 2 hours | Noah |
| T-141 | The “Answer style” setting, applied to every new answer, with the style and counts shown | 3 hours | Noah |
| T-142 | Tests for the setting, the Simple caps, the style shown and both styles in the report | 1 hour | Noah |

**Completed**

Users choose Simple or Detailed under “Answer style” in Settings, and every new answer uses that style. The answer page shows the style, the word count and the longest sentence under the “Checked” line. Simple answers are 120 words or fewer, no sentence goes over 25 words, and the citation checks are the same. The evaluation now runs both styles. On the five cases that passed in both, Simple averaged a reading grade of 9.6 and Detailed averaged 16.1.

#### US-03-A: Delete my account

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-143 | The deletion preview and DELETE /users/me in one transaction, with the Clerk user removed | 5 hours | Khue |
| T-144 | “Delete my account” in Settings with the counts and the typed DELETE confirmation | 3 hours | Khue |
| T-145 | Tests for the counts, the emptied tables, the rollback, the confirmation and the sign-out | 1 hour | Khue |

**Completed**

“Delete my account” in Settings opens a dialog listing how many matters, notes, documents, research requests and answers will be removed. The button stays disabled until the user types DELETE. After confirming, the user is signed out to the landing page, which says “Your account and its data were deleted.” Signing up again with the same email starts a fresh account at the terms page. The story merged in week 1, and on 11/30 a fix changed it to read the Clerk secret key through the settings.

#### US-01-G: Past searches, re-run beside the original

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-146 | GET /research/queries with dates, scope, first line, outcome and paging | 2 hours | Khue |
| T-147 | The Past searches page with Open and Run again in two columns | 3 hours | Khue |
| T-148 | Tests for the list, the outcomes, Run again, 404 and the empty state | 1 hour | Khue |

**Completed**

Past searches lists every request, newest first, with its date, scope, first line and outcome (“Answered,” “No answer” or “Not finished”). Open goes to the answer if there is one, and to the results if not. Run again puts the new results next to the original in two columns and marks the hits that moved, appeared or disappeared. If nothing changed, it says “Same results as the original run.”

#### US-02-G: Delete, clear or pause my research history

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-149 | Delete one request, clear all unsaved requests, and history_paused | 3 hours | Khue |
| T-150 | The confirmations, “Saved in <matter>,” the Settings switch and the paused banner | 2 hours | Khue |
| T-151 | Tests for deletion, saved requests kept, paused cleanup, resuming and ownership | 1 hour | Khue |

**Completed**

Users can delete one past search or clear all of them. Clear all history says how many requests will be deleted and keeps any that are saved in a matter, marked “Saved in <matter>.” When “Pause history recording” is on, the research form shows a banner. A request run while paused doesn’t show up in the list, and it’s deleted when the next request starts.

#### US-04-H: Rate an answer or an explanation

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-152 | The feedback table, POST /feedback with replacement, and GET /admin/feedback | 3 hours | Khue |
| T-153 | Thumbs up and down, the reasons and comment, and the saved choice | 2 hours | Khue |
| T-154 | The /admin/feedback page with totals, reason counts and the latest 50 ratings | 1 hour | Khue |
| T-155 | Tests for one rating per target, replacement, reasons, the comment cap and admin access | 1 hour | Khue |

**Completed**

Answers and clause explanations have thumbs up and thumbs down. Thumbs down asks for one of five reasons and an optional comment. Rating again replaces the first rating, and the user’s choice is still highlighted after a reload. The admin page shows totals per type, counts per reason and the latest 50 ratings with links, with no email addresses. A rating on an explanation names the document and the clause number.

#### US-05-H: Report a technical problem

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-156 | The problem reports table, reference numbers, My reports, the admin list and resolve | 2.5 hours | Khue |
| T-157 | “Report a problem” in the footer with the captured context, My reports and the admin page | 3 hours | Khue |
| T-158 | Tests for the context, the description limits, references, My reports and admin access | 0.5 hours | Khue |

**Completed**

“Report a problem” in the footer opens a form with the page address, the time, the browser and the last failed request’s code and id already filled in, and users can see all of it before sending. After sending, it shows “Report sent. Reference R-n.” Users can check their reports and their status under “My reports” in Settings. Administrators see all reports, newest first, and marking one resolved updates the reporter’s list too.

#### Shared tasks

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-162 | API contract v0.4 | 2 hours | Shrey |
| T-163 | Integration check, week 2 | 1 hour | Noah |
| T-164 | Integration check, week 4, and the demo script | 1 hour | Noah |

**Completed**

Contract v0.4 merged on 11/10, the day after planning, and covered every Sprint 3 feature with examples and error codes. In the final check on 12/03, we pulled main, ran every gate and went through all 92 criteria. We found about 15 problems and fixed them that day in PRs #83 and #84. Some examples were the export printing dark in the dark theme, Run again not comparing with the original run, and Escape closing more than one layer at once.

---

### What did not go so well in Sprint 3?

Like in Sprint 1, most of the integration happened at the end. Eleven PRs (#76 to #86) merged between 11/30 and 12/03, five of them on 12/03, the day before the demo. The final check that day was the first time anyone went through all 92 criteria, and we had a few hours to fix the roughly 15 problems it found. The week 2 integration check (T-163) isn’t in the commits or the weekly reports, so we can’t tell if it happened. The soft glass redesign on 12/02 changed pages that were already done, and the landing page went in on 12/03.

Two stories came in later than planned. US-05-H was planned for weeks 1 and 2 but merged on 12/01, and US-06-E, planned across weeks 3 and 4, merged on 11/30 as one 9-hour commit. We planned 37 team hours for Thanksgiving week (11/23 to 11/29), but most of that work landed after it.

We didn’t make two of the fixes from the Sprint 2 retrospective:

- Unformatted code still got onto main. We had to run ruff fixes after merging three more times: on 11/15, on 11/22, and on 11/30, when 22 backend files from PRs #74 and #75 needed it.
- Nobody added a migration-head check to CI, and we had to combine migration histories by hand in three merges (39749ed, fc3b47e and 57f3cd0).

Some smaller setup problems also cost us time:

- The account deletion tests skip on a database that holds the corpus, because the suite didn’t finish there.
- A test failed only on Windows and needed its own fix on 11/22.
- Account deletion read the Clerk secret key the wrong way until 11/30.
- CourtListener’s request limit still keeps the case-law corpus small.

---

### Not Completed

#### US-01-D (rest): Case-law corpus size

**Not Completed:**

In the Sprint 2 retrospective we said we’d add loading opinions from CourtListener’s bulk export to the Sprint 3 backlog, but we didn’t. The monthly refresh adds new opinions now, as many as the daily limit allows (27 on December 1). The corpus is still small, though, and searches still return only a few cases.

#### US-07-F (rest): Share link

**Not Completed:**

The expiring read-only share link stays in the backlog, as planned. US-07-F delivered the citation copy from US-02-I.

#### US-11-D: Simple style criteria

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-140 | The Simple prompt proven on the evaluation suite | 2 hours | Noah |

**Completed with Changes:**

On 11/23 we raised the sentence cap in T-140 and criterion 61 to 25 words, and changed criterion 63 to accept “not measured” when a style keeps no sentence. We updated the planning document the same day.

#### US-03-B-03: Tablet width

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-110 | Screen sizes, 44 px controls and AA contrast | 3 hours | Rachel |

**Completed with Changes:**

The plan only asked for the Menu button and 44 px controls at phone width. When we checked 768 px, the header and the results and matter pages didn’t fit on a tablet, so now the Menu button and 44 px controls apply to every width below 1024 px.

---

### How should we improve?

**Freeze main before the final presentation**

The final presentation is on 12/10. The last feature or design PR goes in by 12/07, and after that we only merge fixes for the presentation. On 12/08 we’ll go through the whole run-through on the presentation machine and record every step that calls the model. We said we’d do this after Sprint 2, and it means a slow GenAI service won’t use up our time again.

**Check the criteria as stories merge**

The 12/03 check found real problems, but only a day before the demo. From now on, each integration check goes in the weekly report with what it found, and each owner walks through their own criteria in the app when their story merges. Design changes that touch every page should go in before the last week, so they don’t reopen pages other people already finished.

**Make CI block merges, and estimate from logged hours**

We’ll turn on branch protection so a PR can’t merge until CI passes, and add `alembic heads` to `gates.yml` so the build fails when there are two migration heads. Both were action items from Sprint 2. Until they’re in, run `ruff format` and `ruff check` before pushing. For future estimates, we’ll start from the hours we logged this sprint.