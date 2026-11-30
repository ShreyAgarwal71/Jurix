# Jurix

Legal research for people without legal training. Design docs live in `03_documents/`.

## Access the Website
Connect to PAL or eduroam or the Purdue VPN

[https://jurix.cs.purdue.edu](https://jurix.cs.purdue.edu)

## Local setup

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/), [uv](https://docs.astral.sh/uv/), and Node. You do not need Python or Postgres installed; uv and Docker provide them.

```bash
docker compose up -d                 # Postgres 17 + pgvector on localhost:5432
cd 02_backend
uv sync                              # installs Python 3.13 and all dependencies
uv run alembic upgrade head          # creates the schemas and tables
uv run uvicorn app.main:app --reload # API on http://localhost:8000
```

Open http://localhost:8000/health. It should return `{"status":"ok","database":"ok","pgvector":"..."}`. API docs are at http://localhost:8000/docs.

If you already run Postgres on port 5432, copy `.env.example` to `.env` and change the port in both variables.

## Document extraction worker

File uploads require Docker Desktop (or a Linux Docker engine) and the extraction image. From `02_backend`, build it before using uploads:

```bash
docker build -f Dockerfile.document-worker -t jurix-document-worker:dev .
```

Rebuild after changing `app/services/document_worker.py`, `app/services/document_extraction.py`, or the worker Dockerfile. The image copies only the worker and extraction helpers; it does not receive the backend environment file or database credentials. Pasted text does not use the worker.

`POST /documents` accepts JSON (`text` and optional `title`) or multipart form data (`file` and optional `title`). Files may be PDF, DOCX, or UTF-8 TXT, up to 20,000,000 bytes; pasted text may contain up to 100,000 Unicode code points. The total request body is limited to 21,000,000 bytes, including form overhead. The endpoint requires sign-in and current terms acceptance.

Each upload creates a separate non-root, read-only extraction container with no network, a 512 MiB memory limit and no additional swap. Extraction has a 15-second execution timeout, plus separate setup/cleanup timeouts; worker JSON output is capped at 40,000,000 bytes. The runner attempts forced container removal on success and failure and logs cleanup failures without document content. Missing Docker/image availability returns `document_worker_unavailable`; there is no unrestricted local fallback. The backend process needs access to the Docker CLI and engine.

If Docker is interrupted during processing, check for leftover `jurix-extract-` containers with `docker ps -a --filter name=jurix-extract-`. Only remove a container once it is known to be abandoned; another request may still be processing it.

## Stored document clauses and older documents

PDF extraction retains per-line font size, boldness, page coordinates, and code-point offsets using pdfplumber (`pdf_geometry_v1`). The worker constructs canonical text and metadata together; the backend stores geometry privately in `documents.extraction_layout`. It recognizes section headings using typography and separation, retains parent headings in `heading_path`, and marks paragraph-based reading-block continuations with the same `section_position` and `is_continuation: true`. Repeated page furniture is ignored for heading detection but preserved in text. Ambiguous structure falls back to unlabeled paragraph blocks. These are heuristic reading blocks, not guaranteed legal clauses or a canonical count for arbitrary PDFs; complex columns, tables, unusual typography and scanned text still require review. Source geometry is relative to the canonical extracted text and PDF page, not byte offsets into the uploaded file. Existing stored documents and clause IDs are not automatically changed. Apply migrations, rebuild the worker image, and restart the backend; re-upload a PDF as a new document to evaluate the new pipeline. An older worker returning PDF text without geometry is rejected as unavailable instead of silently bypassing the new path.

After pulling clause storage changes, run `uv run alembic upgrade head` from `02_backend`. New uploads and pasted documents save numbered clauses in the same transaction as the document. `GET /documents/{document_id}` checks document ownership and returns the saved clauses without reparsing, preserving their IDs. `prepare_explanation_batch` in `app/services/clause_explanation_adapter.py` adapts up to ten stored clauses for the explanation prompt and returns the number-to-ID mapping; the explanation endpoint must use this adapter when implemented.

Local Docker databases are separate unless teammates explicitly configure the same database server. Git does not transfer uploaded documents. Each database may therefore have different older documents without clauses. Preview the configured database first:

```bash
uv run python -m app.services.backfill_clauses --dry-run
```

The default is also preview-only. To create the missing clauses explicitly:

```bash
uv run python -m app.services.backfill_clauses --apply
```

Optional `--document-id <id>` restricts the run to one document (repeat for several); `--batch-size 100` controls how many document IDs are loaded per batch, within 1–1000. This is an operator command across the configured database, not a user-facing endpoint. Verify the database configuration before applying it. It makes no AI or Docker extraction calls, prints aggregate counts without document contents or credentials, and leaves original document text unchanged.

Each document is locked and committed atomically. Documents with any saved clauses are skipped; reruns preserve IDs and existing explanations. Partial existing clause sets are intentionally not repaired. Failed documents are rolled back, other documents continue, and the command exits nonzero if any failed; prior successes remain committed. Fix the cause and rerun for documents still missing clauses. A database with no missing clauses is a successful no-op. Concurrent changes may make the initial candidate count differ from the number processed.

## Clause explanations (T-72)

After pulling, run `uv run alembic upgrade head` from `02_backend` (the new table `app.clause_explanations`). `POST /documents/{document_id}/explain` starts explaining a document's clauses: it answers 202 with the job envelope, `Location: /operations/<job_id>` and `Retry-After: 2`, or 200 with the document when every clause is already explained (no model call). The job explains ten clauses per model call under the shared pace, checks each explanation (at most 60 words, no flag of the advice rules; a clause that fails is asked once more alone), stores each batch before the next call, and stops at a batch that still fails, keeping what it stored. `GET /operations/{job_id}` polls the job; `GET /documents/{document_id}` returns each clause's `explanation` (null until it has one) and the document's `explanation_progress`. "Continue explaining" (a new start after a failed job) makes a new job for the missing clauses only.

## Legal-aid directory

From `02_backend`, apply migrations and populate the curated directory in each local database:

```bash
uv run alembic upgrade head
uv run python -m app.services.seed_legal_aid
```

The seed validates and inserts or updates three maintained entries using stable IDs; rerunning it does not create duplicates and does not remove other entries. Public source pages were checked on 2026-11-03 and are linked in each entry's website field. Update and reverify the seed when contact details change. `GET /legal-aid?jurisdiction=US-IN` returns Indiana entries; `US-FED` returns national resources, ordered by name then ID. Sign-in and current terms acceptance are required. National locators help users find providers; listing a resource does not guarantee eligibility, representation, or federal-case coverage. Phone numbers may be null for website-based directories.

## Glossary

From `02_backend`, after `uv run alembic upgrade head`, fill the glossary on every database (the laptop, the host):

```bash
uv run python -m app.services.seed_glossary
```

It prints how many terms it seeded and makes the table `app.glossary_terms` mirror `app/services/glossary_terms.json`: terms added to the file are inserted, changed ones updated and removed ones deleted. Run it again after editing the file. `GET /glossary` is public and returns the terms sorted alphabetically ignoring case. A database that has not been seeded shows no marks and an empty glossary page.

## Backend layout

```
02_backend/app/
  main.py        FastAPI app; register new routers here
  core/          settings and database session
  models/        SQLAlchemy models (import each one in models/__init__.py)
  routers/       one file per feature area
  services/      business logic
  ingestion/     case_law/ and statutes/ ingestion scripts
  ai/            AiClient interface (the only place that talks to the model provider),
                 purdue_genai.py (its Purdue GenAI implementation),
                 and embeddings.py (the shared embedding model, dimension, and chunk limit)
```

User data goes in the `app` Postgres schema and the legal corpus in the `law` schema.

## Everyday commands (run from `02_backend`)

```bash
uv run pytest                                      # tests (needs the database running)
uv run ruff check . && uv run ruff format .        # lint and format
uv run alembic revision --autogenerate -m "..."    # new migration after changing models
uv run alembic upgrade head                        # apply migrations
```

If Alembic reports "multiple heads" after you pull, two people added migrations in parallel. Run `uv run alembic merge heads -m "merge"` and commit the result; do not edit someone else's migration.

## Checks on every change

A GitHub Actions workflow, "Jurix gates" (`.github/workflows/gates.yml`), runs on every pull request and on every push to `main`, as two jobs side by side. "Backend gates" runs `ruff check`, `ruff format --check`, the migrations on a fresh PostgreSQL + pgvector container, and then the whole pytest suite; "Frontend gates" runs `npm ci`, `next build`, tsc, eslint, and vitest. Each gate is its own step, so a red check names the gate that failed.

To run the same checks on your laptop, use these commands in this order, starting from the repository root. The build comes before tsc because tsc reads a type that `next build` writes under `.next/types`.

```bash
cd 02_backend                # backend gates (needs the database running)
uv run ruff check .
uv run ruff format --check .
uv run alembic upgrade head
uv run pytest
cd ../01_frontend            # frontend gates
npm ci
npm run build
npx tsc --noEmit
npm run lint
npm test
```

Once the branch rule for `main` is turned on, `main` takes a change only through a pull request whose two checks are green. The two job names, "Backend gates" and "Frontend gates", are the required checks in that rule, so do not rename them. The first run after a dependency change is slower, because the runner downloads the new packages and saves fresh caches of them and of the embedding model; later runs reuse those caches.

## Evaluation (T-90, T-91)

The evaluation command runs the whole pipeline on a fixed suite and stores the result: the ten retrieval benchmark questions, the eight answer cases of `02_backend/app/eval/cases.json` (each one searched, answered and checked as a user's request is) and the two sample contracts of `02_backend/tests/fixtures/contracts/` (every clause explained). It needs the database migrated and `GENAI_API_KEY` and `GENAI_MODEL` in `.env`. Each answer case is answered in two styles, Detailed and Simple, from one search, so it makes about 160 to 200 model calls and a run takes a few minutes; run it while nobody uses the app, since the API's calls and the command's share the provider's limit of 20 a minute. From `02_backend`:

```bash
uv run python -m app.eval                  # the report goes to data/evaluations/
uv run python -m app.eval --out some/dir   # or to another folder
```

Each run is stored in `app.evaluation_runs` with the commit it ran on, and whether the working tree had uncommitted changes, and writes a dated Markdown report (`evaluation-<date>-<id>.md`) to `02_backend/data/evaluations/`, which git ignores. The command prints the run's id, the report's path and the scores, and exits 0 when every gate passed, 3 when the run completed but a gate failed (fewer than 8 of the 10 questions found, an answer case that failed in either style, a Simple average grade that is not lower than the Detailed one over the cases that passed in both styles, or a contract that failed), and 1 when the run itself failed. The readability grade (Flesch-Kincaid, against the target of grade 8 to 10) is reported, not gated. The tests run the same code on fixtures with a fake model (`tests/test_eval.py`), so CI never calls the model.

Administrators see the stored runs at `/admin/evaluation`: each run's scores, its cases with the answers as evaluated, the comparison with the previous run and the report; `/admin/retrieval-benchmark` shows the last one. The page says how each run's commit relates to the commit the API runs, and the API reads its commit once, when it starts, so restart it after a pull. A run stopped with Ctrl-C is stored as failed, but a run whose process is killed (a closed terminal, `kill -9`) keeps the status `running`, since nothing marks it failed later. Mark such a row failed on your own database, with its id from the page: `docker compose exec db psql -U jurix -d jurix -c "UPDATE app.evaluation_runs SET status = 'failed', completed_at = now() WHERE id = '<run id>'"`.

## The model (Purdue GenAI)

Answer generation and fact extraction call Purdue GenAI through `app/ai/purdue_genai.py`. Each teammate needs a personal key: in [GenAI Studio](https://genai.rcac.purdue.edu) open your avatar, then Settings > Account > API keys. Put it into the `.env` at the repository root as `GENAI_API_KEY` (copy `.env.example` to `.env` if you have none), and set `GENAI_MODEL` to the model `.env.example` names, so that everyone's answers come from the same model. Never commit the key, and never paste it into a chat or into `04_ai prompts`.

```bash
uv run python -m app.ai.purdue_genai "Say hello in one sentence."   # from 02_backend; proves the key and model work
```

The service allows 20 requests a minute per user, so keep test loops small.

## Ingest statutes

The statute ingestion downloads the U.S. Code and the Indiana Code, splits each section into chunks, embeds them, and stores one row per chunk in `law.statute_chunks`. Run it from `02_backend`.

Start with a dry run. It parses and chunks, then prints counts; it embeds nothing and does not touch the database:

```bash
uv run python -m app.ingestion.statutes.ingest --source uscode --titles 1 4 --dry-run
```

Then a sample run, which embeds the chunks and writes them (the database must be running and migrated):

```bash
uv run python -m app.ingestion.statutes.ingest --source uscode --titles 1 4
```

`--titles` is the sample mode: give it title numbers separated by spaces if you don't want the whole corpus. The full runs take about an hour for the U.S. Code and about 50 minutes for Indiana:

```bash
uv run python -m app.ingestion.statutes.ingest --source uscode
uv run python -m app.ingestion.statutes.ingest --source indiana
```

Both are safe to re-run: rows that already exist are updated in place, never duplicated. Each run is recorded in `law.corpus_runs`, with `records_added` = the number of chunks written. Downloads are cached under `02_backend/data/` (git-ignored), so a second run does not download them again. `--help` lists every option.

- While uscode.house.gov is under maintenance, download from the Wayback Machine copy instead: add `--base-url https://web.archive.org/web/20260828id_/https://uscode.house.gov/download/ --release-point 119-102not101`.
- Indiana needs no API key, but its server only sends the zip to a client with a descriptive User-Agent, which the code sends.
- `--as-of YYYY-MM-DD` picks which dated versions of Indiana sections count as current law (default: today's date in Indiana).
- `effective_date` is NULL when the source states no date. Never read a NULL as "in force today".

### Load the statute corpus from a snapshot

Instead of running the full ingestion (about two hours of embedding), you can load a snapshot of the finished corpus. Ask Noah for `jurix-statutes-2026-10-04.sql.gz` (416 MB; too large for git). It holds the full U.S. Code (release point 119-102not101) and the 2026 Indiana Code as ingested on 2026-10-02.

Start the database and apply the migrations first (`docker compose up -d`, then `uv run alembic upgrade head` in `02_backend`). Then, from the repo root:

```bash
docker compose cp path/to/jurix-statutes-2026-10-04.sql.gz db:/tmp/statutes.sql.gz
docker compose exec db sh -c "gunzip -c /tmp/statutes.sql.gz | psql -U jurix -d jurix -v ON_ERROR_STOP=1 -q"
```

The second command takes a minute or two and ends by printing the row counts: 102,396 chunks for `US-FED` and 85,432 for `US-IN`. Run it once; afterwards you can delete the copy with `docker compose exec db rm /tmp/statutes.sql.gz`.

- It only adds or updates rows in `law.statute_chunks` and `law.corpus_runs`. Nothing is deleted and no other table is touched.
- Chunk ids and run ids are assigned by your own database, so they cannot collide with rows you already have, such as case-law chunks.
- It runs in one transaction: if it fails, nothing changes.
- The snapshot was made at migration `statute_jurisdiction_codes`. It also loads at later migrations that leave the columns of `law.statute_chunks` and `law.corpus_runs` unchanged (checked at `statute_chunks_text_search`). After a change to those columns, ask for a new snapshot.

## Refresh the corpus

The refresh brings a stored corpus up to date, source by source: the U.S. Code (only the titles behind the current release point), the Indiana Code (downloaded afresh), then case law (the opinions each court filed since its newest stored one). It deletes the statute sections that left the source. Run it by hand from `02_backend`; a full run that finds a new U.S. Code release point takes about two hours:

```bash
uv run python -m app.ingestion.refresh                                 # every source
uv run python -m app.ingestion.refresh --source uscode --titles 1 4    # a small run
```

- `--source` picks one or more of `uscode`, `indiana` and `case_law` (default: all three, in that order).
- `--titles` re-ingests only these titles (for example `1 4` for the U.S. Code, `32` for Indiana); it needs exactly one statute source.
- `--limit N` stops a statute step after N sections and then removes nothing, for trying the command; for the case-law step it sets the cases asked of each court (20 by default).
- `--base-url` is the U.S. Code's download area, as for the ingestion command.

The command exits 0 when every step succeeded, 1 when a step failed or another refresh is running, and 2 for a usage error. Each step records one run in `law.corpus_runs` with its outcome, the sections (for case law, opinions) it added and removed, what its text is current through, and why it failed. Read them on the two status pages, `/admin/statute-status` and `/admin/case-law-status`, which also show the last successful refresh and the next scheduled one. Only one refresh runs at a time (a second one exits 1 and does nothing: each removes the rows it did not write, so two at once would delete each other's), and no ingestion command should run on the same source meanwhile.

The monthly schedule is a crontab entry (`crontab -e`) that runs `02_backend/refresh_monthly.sh` at 08:00 UTC on the first day of each month:

```
0 8 1 * * /path/to/Jurix/02_backend/refresh_monthly.sh
```

Cron reads the hour in the machine's own time zone. The host's clock is UTC, so the line works there as written; on a machine in another time zone, convert 08:00 UTC to its local hour (03:00 in Indiana in winter, 04:00 in summer). The script runs the refresh with any arguments it is given (`./refresh_monthly.sh --source uscode --titles 1 4` tries it by hand), writes everything the command prints to `02_backend/data/refresh-logs/refresh-<UTC date and time>.log` (git-ignored), and exits with the command's status.

After a refresh that rewrote a whole code, reclaim the space and update the planner's statistics by hand, from the repo root:

```bash
docker compose exec db psql -U jurix -d jurix -c "VACUUM (ANALYZE) law.statute_chunks"
```

## Onboarding and frontend

Fact extraction uses the same Purdue GenAI key and model described above. For the example
`gemma4:26b-a4b` model, `GENAI_STRUCTURED_BACKEND=vllm` (the default) requests schema-based
JSON. If you choose an Ollama-hosted model, set it to `ollama` instead. Restart the backend
after changing `.env`. On `/research`, save a description, review the extracted statements,
and confirm your corrections. Once you confirm, "Search for relevant law →" opens
`/research/results`, which searches with the confirmed facts. Invalid model output gets one
retry, and failures show an error instead of sample facts. Automated extraction tests use a
fake client and spend no provider quota.

Extraction returns `status` (`ready_for_review` or `needs_detail`), `fact_id`/`text` pairs,
and `clarifying_questions`, matching the shared API contract. Apply migrations after pulling:
the server now stores extracted candidates and `facts_revision`. Confirmation accepts only
IDs from the current intake's candidates. Changed confirmed facts increment the revision;
identical repeats keep it. Retrieval integration must compare this revision with its snapshot
before generating a new answer. Existing confirmed lists are preserved by the migration.

Answer generation (US-05-D) is `POST /research/generate` with a `retrieval_id` (`02_backend/app/services/answers.py` says what it does). The answer page, `/research/answer`, answers a retrieval made on `/research/results` (the "Get an answer →" link below its results) and shows the answer with a numbered marker after every sentence linking to its source. The demo fixture's id `ret_demo_01` still works too: after signing in and accepting the terms, open `/research/answer?retrieval_id=ret_demo_01`. Before an answer is stored, the model is asked, as a judge, whether the passages each sentence cites support it (US-06-D); when a sentence cites several passages, the judge is first asked about each one on its own, and a passage that states no part of the sentence is dropped from its citations (T-85), and every kept sentence is checked a second time by a prompt that names any part of it the passages do not state (T-86); the answer carries a validation report of every removed sentence and citation with its reason. A sentence it finds unsupported is left out, and when the judge fails the request ends with 503 `validation_unavailable` instead of an unchecked answer. Every model call (the draft, each judge question, fact extraction and clause explanations) starts through one pacer that admits 20 starts in any rolling 61 seconds and waits otherwise, so a busy minute makes requests slower instead of failing (`02_backend/app/ai/pacing.py`, T-100). A request that would wait more than 120 seconds for its turn is refused with a 503 instead (`model_unavailable`, or `validation_unavailable` while the answer is being checked) whose `Retry-After` header names the seconds until the pace has room; a job, polled at `GET /operations/{job_id}`, waits as long as it takes. A repeat request returns the stored answer, and a retrieval whose research request's facts were confirmed again since is refused with 409 `stale_retrieval` (run the search again). A new answer is written in the style chosen under "Answer style" on `/settings` (Detailed or Simple; `STYLE_LIMITS` in `02_backend/app/services/generation.py` holds each style's limits). The style is stored with the answer, so a stored answer keeps its style when the setting changes. To generate an answer again, delete the row on your own database: `docker compose exec db psql -U jurix -d jurix -c "DELETE FROM app.answers WHERE retrieval_id = 'ret_demo_01'"`. Generation tests use a fake client and spend no provider quota.

T-53 regression: from `02_backend`, run `uv run pytest tests/test_research_flow.py` after
applying migrations. It exercises intake → extraction → edit/confirm → real hybrid retrieval
→ answer generation → support validation → source lookup, plus ownership, stale-revision,
empty-result and validation-failure cases. Identity and external model replies are controlled;
search uses real embeddings and PostgreSQL. Synthetic source rows and application records
are rolled back. It does not test Clerk's hosted UI or claim to measure live model accuracy.
For a manual browser check, run the same flow with a concrete situation, verify the saved scope,
edit a fact before confirming, and open each answer citation to inspect the source.

The landing page is `/`, current research terms are `/terms`, and intake is `/research`.
See [Onboarding setup and verification](03_documents/06%20Onboarding%20Setup%20and%20Verification.md)
for Clerk configuration, environment variables, tests, and the manual walkthrough.
Use Node 22.12 or newer for the frontend and test tools.

Administrators can open `/admin/statute-status` to see what the statute corpus holds: the section and chunk counts of each jurisdiction and source (the U.S. Code release point, the Indiana Code edition), when the last run that wrote chunks finished, and five sample sections. The API behind it is `GET /admin/statute-status`, which answers 403 to anyone whose `role` is not `admin`. Until the app has a way to grant the role, set it on your own local Docker database (never a shared one), from the repo root, after your first sign-in and terms acceptance: `docker compose exec db psql -U jurix -d jurix -c "UPDATE app.users SET role = 'admin' WHERE email = 'you@example.com'"`. Expect `UPDATE 1`; `UPDATE 0` means the row does not exist yet (accept the terms first) or the address is spelled differently. It takes effect on the next request, and `role = 'user'` undoes it.
