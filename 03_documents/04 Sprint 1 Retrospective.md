# Sprint 1 Retrospective Group 8 • Jurix

# Team Members

Shrey Agarwal, Khue Pham, Noah Pien, Rachel Rafik

## What went well during Sprint 1?

We met our sprint goal. By the end of the sprint, a user can do all of the following in one connected flow:

- Sign up and accept the terms
- Pick a jurisdiction and issue category
- Describe their situation and review the extracted facts
- Search statutes and case law
- Read a short answer where every sentence has a checked citation
- Open each cited source

All 12 planned user stories shipped, and the two with reduced scope shipped exactly what we planned for them. Splitting the work into four tracks, with each person owning a backend piece and its page, worked really well. We had almost no merge conflicts in weeks 1 and 2. We merged 28 PRs and finished with 647 backend tests and 140 frontend tests passing. Lint, type checks and the build are all clean on `main`. On our laptops, search takes under half a second, and a full answer generates in about 3 seconds.

---

#### US-02-D: Searchable federal and state statutes

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-28 | Ingestion script to fetch and parse the U.S. Code and Indiana Code | 3.5 hours | Noah |
| T-29 | Chunk statutes by section with metadata | 2 hours | Noah |
| T-30 | Embed chunks, store them in pgvector, and log each run | 3 hours | Noah |
| T-31 | Unit tests for parsing, metadata, and skipping bad input | 0.5 hours | Noah |
| T-32 | Make ingestion idempotent | 1.5 hours | Noah |
| T-33 | Admin statute status page | 2 hours | Noah |
| T-34 | Tests for dedupe and status page counts | 0.5 hours | Noah |

**Completed**

We loaded the full U.S. Code and Indiana Code (about 127k sections) in week 1. uscode.house.gov was down for maintenance from 10/02 to 10/05, so we pulled the files from the Wayback Machine instead. Re-running ingestion updates sections in place instead of duplicating them. The status page shows counts per jurisdiction, the last run, and some sample sections.

#### US-01-A: Account creation, verification, reset, logout and route protection

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-01 | Sign-up and login with Clerk, plus the users table | 5 hours | Khue |
| T-02 | Email verification, password reset, logout, and route protection | 5 hours | Khue |
| T-03 | Unit tests for sign-up, login, and expired tokens | 0.5 hours | Khue |
| T-04 | Sign-up, login, and reset pages plus a logged-in shell | 2.5 hours | Khue |
| T-05 | Integration test for the full sign-up to logout flow | 0.5 hours | Khue |

**Completed**

Users can sign up, verify their email, log in, reset their password, and log out. Clerk sends codes instead of links, so we updated the two criteria that said “link.” Protected pages redirect to sign-in, and login errors don’t reveal whether an account exists. We found two sign-in bugs while rehearsing on 10/14, one with Google sign-in and one with “Use a different email.” We fixed both that day.

#### US-01-B and US-01-C: Landing page, terms, jurisdiction and issue category

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-42 | Landing page, terms checkbox, and acceptance record | 4 hours | Shrey |
| T-43 | Tests for terms acceptance and re-prompting on a new version | 0.5 hours | Shrey |
| T-45 | Jurisdiction and category selectors with the intake endpoint | 3 hours | Shrey |
| T-46 | Tests for blocked search and saved values | 0.5 hours | Shrey |

**Completed**

The landing page explains what Jurix does, and that it isn’t a lawyer, before users can sign up. The sign-up button stays disabled until the user accepts the terms. The server also rejects accounts without an acceptance. If the terms change, users are asked to accept again. On the research form, users can’t search until you pick both a jurisdiction and a category, and the form tells you which one is missing.

#### US-02-C: Situation description, fact extraction and review

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-47 | Text box with a 20–2,000 character counter and editable facts | 3.5 hours | Shrey |
| T-48 | Frontend tests for character limits and edited facts | 0.5 hours | Shrey |
| T-49 | LLM fact extraction service | 5.5 hours | Shrey |
| T-50 | Validate LLM output against a JSON schema | 2.5 hours | Shrey |
| T-51 | Handle vague input, bad output, and timeouts | 3.5 hours | Shrey |
| T-52 | Unit tests for schema, retry, and timeout paths | 1 hour | Shrey |

**Completed**

Users can describe their situation in plain English, the model pulls out the key facts, and users can edit or delete them before searching. On demo text, it found five facts and kept details like “$900” and “September 1” exactly as written. If the description is too vague, like “help with my landlord,” it asks follow-up questions instead of making facts up.

#### US-01-D: Searchable case law

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-15 | Ingestion script for Indiana opinions from CourtListener | 5.5 hours | Rachel |
| T-16 | Split opinions into chunks with metadata | 2 hours | Rachel |
| T-17 | Embed chunks, store them in pgvector, and log each run | 3 hours | Rachel |
| T-18 | Unit tests for skipping bad documents and chunk metadata | 0.5 hours | Rachel |
| T-19 | Make ingestion idempotent | 1 hour | Rachel |
| T-20 | Admin case-law status page | 2 hours | Rachel |
| T-21 | Tests for dedupe and status page counts | 0.5 hours | Rachel |

**Completed**

We built case-law ingestion on the same pattern as the statutes, so it went pretty smoothly. The status page shows document counts, the last run, sample titles, and a “Skipped” reason for any malformed opinion. We ran ingestion three times over overlapping sets of opinions, and the count stayed at 100, so re-runs don’t duplicate anything.

#### US-04-D: Retrieve the most relevant statutes and cases

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-22 | Vector similarity search filtered by jurisdiction | 3.5 hours | Rachel |
| T-23 | Keyword search over statutes and case law | 3.5 hours | Rachel |
| T-24 | Merge both result lists with rank fusion | 3 hours | Rachel |
| T-25 | Relevance cutoff and a “no relevant results” message | 2 hours | Rachel |
| T-26 | Results page with title, snippet, type, and score | 3 hours | Rachel |
| T-27 | Unit tests and a 10-question benchmark | 1 hour | Rachel |

**Completed**

Search combines meaning-based and keyword results, so it catches things either method alone would miss. Each result shows its citation, score, and whether it matched by meaning, by words, or both. Off-topic descriptions get a “No relevant sources” message instead of junk results. The benchmark passed 10 out of 10; the criterion only asked for 8.

#### US-05-D: Plain-language answer with a citation on every sentence

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-35 | Prompt and LLM call that returns each sentence with its citations | 6 hours | Noah |
| T-36 | Enforce the 200-word limit and drop uncited sentences | 1 hour | Noah |
| T-37 | Unit tests for word limit, citations, and bad LLM output | 1 hour | Noah |
| T-38 | Answer page with numbered, clickable citations | 3 hours | Noah |

**Completed**

The answer page shows a short paragraph with a numbered citation after every sentence, plus the word count and a source list. Any sentence without a citation gets dropped. Answers are saved, so reopening one doesn’t call the model again. That helped a lot with our rate limit.

#### US-06-D: Citations checked against their sources

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-39 | Check that each citation exists and supports its sentence | 5 hours | Noah |
| T-40 | Unit tests for supported, unsupported, and missing citations | 1 hour | Noah |

**Completed (Sprint 1 scope)**

A sentence is only kept if it cites a real search result and a second model call confirms that source actually backs it up. If the check itself fails, we show an error instead of pretending the answer was checked.

#### US-03-D and US-07-D: Source name, refresh date, and source view

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-06 | Source endpoint with full text and metadata | 3.5 hours | Khue |
| T-07 | Source page, kept separate from AI text, with a 404 state | 2 hours | Khue |
| T-08 | Unit tests for valid and unknown sources | 0.5 hours | Khue |
| T-12 | Show source name and “last refreshed” date | 2 hours | Khue |
| T-13 | Unit tests for the refresh date and fallback text | 0.5 hours | Khue |
| T-14 | Link answer citations to the source page | 2.5 hours | Khue |

**Completed (Sprint 1 scope)**

Clicking any citation opens that source’s full text, labeled “not AI-generated,” with a link to the original. Statutes show their title and section, and cases show their court and date. Every page shows when its corpus was last refreshed. A bad link shows “Source not found.”

#### US-01-H: Disclaimer on every view and no advice language

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-44 | Reusable disclaimer banner | 1 hour | Shrey |
| T-09 | Server-side check that flags advice-like wording | 3.5 hours | Khue |
| T-10 | Add the banner to the results, answer, and source pages | 1 hour | Khue |
| T-11 | Unit tests for flagged phrases and the banner | 1 hour | Khue |

**Completed**

The “Research, not legal advice.” banner shows on every covered page and is visible without scrolling on a phone. The advice check flags wording like “you should” or “file a lawsuit.” A flagged answer is held back and the page explains why. A clean answer gets a “not flagged” badge.

#### Shared tasks

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-41 | Shared API contract for all four tracks | 3.5 hours | Shrey |
| T-53 | End-to-end test of the whole flow | 1 hour | Shrey |

**Completed**

We agreed on the API contract at kickoff, which let all four of us build against mock data at the same time. The end-to-end test runs the full flow from intake to the source page.

#### Integration and demo prep

Before the demo, we:

- Audited the whole flow against the acceptance criteria
- Checked each teammate’s merge before pulling it
- Wrote a timed run sheet for our 20-minute slot

---

## What did not go so well in Sprint 1?

The biggest problem was that most of the integration happened at the very end. Seven PRs and three direct pushes landed in the last 36 hours, and that was the first time the connected pieces actually met.

We also had to reword our acceptance criteria in the last two days. The grader wanted every criterion to be something we can see on the screen, not something we check by calling an endpoint, and wanted vague wording like “valid” removed. If we’d written them that way from the start, we would have saved both rounds. We followed the Gantt chart by week, not by day, so a lot of tasks finished in the last three days.

Outside services also cost us time:

- uscode.house.gov was down for four days.
- The Purdue GenAI service went down for an evening.
- CourtListener only allows 125 requests a day.
- Our GenAI key only allows 20 calls a minute for the whole app.

---

### Not Completed

#### US-03-D (rest): Monthly corpus refresh

**Not Completed:**

Our planning doc only scoped the refresh date display for Sprint 1, so the scheduled monthly refresh job moves to Sprint 2. Ingestion already avoids duplicates and logs every run, so what’s left is just scheduling and alerts.

#### US-06-D (rest): Deeper citation checking

**Not Completed:**

Deeper checking and a confidence label move to Sprint 2. We also reworded the “unsupported sentence gets removed” criteria, since no demo answer actually produces one we could show.

#### US-01-H: Disclaimer and advice check

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-09 | Server-side check that flags advice-like wording | 3.5 hours | Khue |
| T-11 | Unit tests for flagged phrases and the banner | 1 hour | Khue |

**Completed Late:**

We dropped criterion 2 because it described code instead of something on screen.

#### US-02-D: Federal effective dates

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-29 | Chunk statutes by section with metadata | 2 hours | Noah |

**Completed with Limits:**

We don’t parse effective dates from the U.S. Code yet, so federal sections say “No effective date stated.” Indiana dates work fine. The “current through” date for each source moves to Sprint 2.

#### US-01-D: Only 100 opinions

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-15 | Ingestion script for Indiana opinions from CourtListener | 5.5 hours | Rachel |

**Completed with Limits:**

CourtListener’s 125-requests-a-day limit capped us at 100 opinions, so a search usually only returns one case. For Sprint 2, we need the bulk data download or more accounts.

#### US-02-C: Conflicting fixes

| # | Description | Estimated Time | Owner |
| --- | --- | --- | --- |
| T-51 | Handle vague input, bad output, and timeouts | 3.5 hours | Shrey |

**Completed with Limits:**

The source page shows the whole statute or opinion, not just the passage that was cited. Criterion 3, showing a new refresh date on reload, was dropped.

---

### How should we improve?

**Keep the API contract updated and talk before touching someone else’s code**

The contract worked great for the first two weeks, but nobody updated it as things changed. The advice check ended up being built against routes that didn’t exist. From now on:

- Any response change updates the contract in the same PR.
- Every PR says what changed, how to see it in the app, and which tests cover it.
- If a team member need to change someone else’s module, give them a quick heads-up first.

**Write acceptance criteria as what shows up on screen, and get them approved early**

Rewording criteria twice in the last 48 hours was stressful and avoidable. In Sprint 2, every criterion will follow “given / when I open / then the page shows” and will be checked with the grader in week 1. We’ll also draft the demo script during planning instead of the night before.

**Account for outside services associated delays and track our hours better**

In week 1, we’ll write down every external service’s rate limit and a backup plan for it, such as cached downloads, a bulk export, or a saved demo answer. We’ll add buffer time to the estimates for that work. We’ll also log hours per task each week, so the next retrospective can compare actual time against the plan.