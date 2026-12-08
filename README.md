# Jurix

Legal research for people without legal training. The design documents are in `03_documents/`.

## Use the live site

The site only answers on Purdue's network. Connect to PAL, eduroam or the Purdue VPN, then open [https://jurix.cs.purdue.edu](https://jurix.cs.purdue.edu).

## Local setup

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/), [uv](https://docs.astral.sh/uv/) and Node 22.12 or newer. You don't need Python or Postgres installed, because uv and Docker provide them.

### Database and API

```bash
docker compose up -d                 # Postgres 17 + pgvector on localhost:5432
cd 02_backend
uv sync                              # installs Python 3.13 and all dependencies
uv run alembic upgrade head          # creates the schemas and tables
uv run uvicorn app.main:app --reload # API on http://localhost:8000
```

Open http://localhost:8000/health. It should return `{"status":"ok","database":"ok","pgvector":"..."}`. The API docs are at http://localhost:8000/docs.

### The backend's `.env`

Copy `.env.example` at the repository root to `.env`. Never commit `.env`. The database lines work as they are; the rest you fill in as you need them:

- `POSTGRES_PORT` and `DATABASE_URL`: if you already run Postgres on port 5432, change the port in both (5433, for example).
- `CLERK_JWT_KEY`: the Clerk RSA public key the API uses to check session tokens, copied from the Clerk dashboard. Never put the secret API key here.
- `CLERK_SECRET_KEY`: the Clerk secret API key ("Secret keys" in the dashboard). Only account deletion uses it. Without it, `DELETE /users/me` answers 503 and deletes nothing.
- `GENAI_API_KEY`, `GENAI_MODEL` and `GENAI_STRUCTURED_BACKEND`: the Purdue GenAI settings, described under [The model](#the-model-purdue-genai).
- `COURTLISTENER_API_TOKEN`: only needed for case-law ingestion. Get a free token at https://www.courtlistener.com under Profile > Developer Tools > API Token.
- `WALKTHROUGH_TEST_EMAILS`: for local testing only. Accounts with these emails (separated by commas) see the first-login walkthrough on every visit. The `+clerk_test` address works only on Clerk development instances: sign up with it once, with any password and the code 424242 (no email is sent). Leave it empty on any shared or deployed server.

### Frontend

```bash
cd 01_frontend
cp .env.example .env.local   # then fill in the two Clerk keys from the team Clerk application
npm ci
npm run dev                  # http://localhost:3000
```

`NEXT_PUBLIC_API_URL` in `.env.local` points the frontend at the API, `http://localhost:8000` by default. Never commit real keys.

The landing page is `/`, the current research terms are at `/terms` and the research intake is at `/research`.

## Everyday commands (from `02_backend`)

```bash
uv run pytest                                      # tests (needs the database running)
uv run ruff check . && uv run ruff format .        # lint and format
uv run alembic revision --autogenerate -m "..."    # new migration after changing models
uv run alembic upgrade head                        # apply migrations
```

If Alembic reports "multiple heads" after you pull, two people added migrations in parallel. Run `uv run alembic merge heads -m "merge"` and commit the result. Don't edit someone else's migration.

## Checks on every change

The GitHub Actions workflow "Jurix gates" (`.github/workflows/gates.yml`) runs on every pull request and on every push to `main`. It has two jobs that run side by side. "Backend gates" runs `ruff check` and `ruff format --check`, applies the migrations on a fresh PostgreSQL + pgvector container, then runs the whole pytest suite. "Frontend gates" runs `npm ci`, `next build`, tsc, eslint and vitest. Each gate is its own step, so a red check names the gate that failed.

To run the same checks on your laptop, start from the repository root and run these in order. The build has to come before tsc, because tsc reads a type that `next build` writes under `.next/types`.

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

Once the branch rule for `main` is turned on, `main` takes a change only through a pull request whose two checks are green. "Backend gates" and "Frontend gates" are the required checks in that rule, so don't rename the jobs. The first run after a dependency change is slower: the runner downloads the new packages and caches them along with the embedding model, and later runs reuse those caches.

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

## The model (Purdue GenAI)

Answer generation, fact extraction and clause explanations call Purdue GenAI through `app/ai/purdue_genai.py`. Each teammate needs a personal key: in [GenAI Studio](https://genai.rcac.purdue.edu), open your avatar, then Settings > Account > API keys. Put it in the root `.env` as `GENAI_API_KEY`, and set `GENAI_MODEL` to the model `.env.example` names so everyone's answers come from the same model. Never commit the key, and never paste it into a chat or into `04_ai prompts`.

```bash
uv run python -m app.ai.purdue_genai "Say hello in one sentence."   # from 02_backend; proves the key and model work
```

`GENAI_STRUCTURED_BACKEND=vllm` (the default) asks for schema-based JSON from the example model, `gemma4:26b-a4b`. If you choose an Ollama-hosted model, set it to `ollama` instead. Restart the backend after changing `.env`.

The service allows 20 requests a minute per user, so keep test loops small. Every model call (the draft, each judge question, fact extraction and clause explanations) goes through one pacer that admits 20 starts in any rolling 61 seconds and waits otherwise, so a busy minute makes requests slower instead of failing them (`02_backend/app/ai/pacing.py`, T-100). A request that would wait more than 120 seconds for its turn is refused with a 503 (`model_unavailable`, or `validation_unavailable` while an answer is being checked) whose `Retry-After` header gives the seconds until the pace has room. A job polled at `GET /operations/{job_id}` waits as long as it takes.

## Research: facts, search and answers

On `/research` you save a description, review the statements the model extracts from it, and confirm your corrections. "Search for relevant law →" then opens `/research/results`, which searches with the confirmed facts. Invalid model output gets one retry, and a failure shows an error instead of sample facts.

Extraction returns `status` (`ready_for_review` or `needs_detail`), `fact_id`/`text` pairs and `clarifying_questions`, matching the shared API contract. The server stores the extracted candidates and a `facts_revision`, so apply migrations after pulling. Confirmation accepts only ids from the current intake's candidates. Changing the confirmed facts increments the revision; confirming the same facts again keeps it. The migration preserves existing confirmed lists.

Answer generation (US-05-D) is `POST /research/generate` with a `retrieval_id`; `02_backend/app/services/answers.py` describes what it does. The answer page, `/research/answer`, answers a retrieval made on `/research/results` (the "Get an answer →" link below its results) and puts a numbered marker after every sentence that links to its source. The demo fixture's id `ret_demo_01` still works: after signing in and accepting the terms, open `/research/answer?retrieval_id=ret_demo_01`.

Before an answer is stored, the model is asked, as a judge, whether the passages each sentence cites support it (US-06-D). When a sentence cites several passages, the judge is first asked about each one on its own, and a passage that states no part of the sentence is dropped from its citations (T-85). Every kept sentence is then checked a second time by a prompt that names any part of it the passages don't state (T-86). The answer carries a validation report listing every removed sentence and citation with its reason. A sentence the judge finds unsupported is left out, and when the judge fails, the request ends with 503 `validation_unavailable` instead of returning an unchecked answer.

A repeat request returns the stored answer. A retrieval whose research request had its facts confirmed again since is refused with 409 `stale_retrieval`; run the search again. A new answer is written in the style chosen under "Answer style" on `/settings`, Detailed or Simple (`STYLE_LIMITS` in `02_backend/app/services/generation.py` holds each style's limits). The style is stored with the answer, so a stored answer keeps its style when the setting changes. To generate an answer again, delete its row on your own database: `docker compose exec db psql -U jurix -d jurix -c "DELETE FROM app.answers WHERE retrieval_id = 'ret_demo_01'"`.

Extraction and generation tests use a fake client and spend no provider quota.

The T-53 regression test covers the whole flow. From `02_backend`, after applying migrations, run `uv run pytest tests/test_research_flow.py`. It goes from intake through extraction, editing and confirming the facts, real hybrid retrieval, answer generation and support validation to the source lookup, and it also covers ownership, stale revisions, empty results and validation failures. Identity and the model's replies are controlled; search uses real embeddings and PostgreSQL. Synthetic source rows and application records are rolled back. It doesn't test Clerk's hosted UI or measure live model accuracy. For a manual check in the browser, run the same flow with a concrete situation: check the saved scope, edit a fact before confirming, and open each citation in the answer to read the source.

## Documents

### Extraction worker

File uploads need Docker Desktop (or a Linux Docker engine) and the extraction image. Build it from `02_backend` before using uploads:

```bash
docker build -f Dockerfile.document-worker -t jurix-document-worker:dev .
```

Rebuild it after changing `app/services/document_worker.py`, `app/services/document_extraction.py` or the worker Dockerfile. The image copies only the worker and the extraction helpers; it never receives the backend's environment file or database credentials. Pasted text doesn't use the worker.

`POST /documents` accepts JSON (`text` and an optional `title`) or multipart form data (`file` and an optional `title`). Files may be PDF, DOCX or UTF-8 TXT, up to 20,000,000 bytes. Pasted text may contain up to 100,000 Unicode code points. The whole request body is limited to 21,000,000 bytes, form overhead included. The endpoint requires sign-in and acceptance of the current terms.

Each upload runs in its own extraction container, which is non-root and read-only, with no network, a 512 MiB memory limit and no extra swap. Extraction has a 15-second execution timeout, plus separate setup and cleanup timeouts, and the worker's JSON output is capped at 40,000,000 bytes. The runner tries to force-remove the container whether extraction succeeded or failed, and logs cleanup failures without any document content. If Docker or the image is missing, the API returns `document_worker_unavailable`; there is no unrestricted local fallback. The backend process needs access to the Docker CLI and engine.

If Docker is interrupted during processing, look for leftover `jurix-extract-` containers with `docker ps -a --filter name=jurix-extract-`. Remove one only once you know it's abandoned, since another request may still be using it.

### Stored clauses

PDF extraction uses pdfplumber to keep each line's font size, boldness, page coordinates and code-point offsets (`pdf_geometry_v1`). The worker builds the canonical text and its metadata together, and the backend stores the geometry privately in `documents.extraction_layout`. Section headings are recognized from typography and spacing. Each block keeps its parent headings in `heading_path`, and a reading block that continues across paragraphs keeps the same `section_position` with `is_continuation: true`. Repeated page furniture is ignored when finding headings but kept in the text. When the structure is ambiguous, the text falls back to unlabeled paragraph blocks.

These are heuristic reading blocks. They aren't guaranteed to be legal clauses or a canonical count for every PDF, and complex columns, tables, unusual typography and scanned text still need review. Source geometry is relative to the canonical extracted text and the PDF page, not to byte offsets in the uploaded file. Stored documents and their clause ids are never changed automatically: to try the pipeline on a PDF, apply migrations, rebuild the worker image, restart the backend and upload the PDF again as a new document. An older worker that returns PDF text without geometry is rejected as unavailable rather than silently skipping the new path.

After pulling clause storage changes, run `uv run alembic upgrade head` from `02_backend`. New uploads and pasted documents save numbered clauses in the same transaction as the document. `GET /documents/{document_id}` checks that you own the document and returns the saved clauses without parsing them again, so their ids stay the same. `prepare_explanation_batch` in `app/services/clause_explanation_adapter.py` turns up to ten stored clauses into the explanation prompt and returns the number-to-id mapping, and the explanation job uses it.

### Backfilling clauses for older documents

Each teammate's local Docker database is separate unless you deliberately point at the same server, and git doesn't carry uploaded documents. So each database may hold different older documents that have no clauses. Preview the configured database first:

```bash
uv run python -m app.services.backfill_clauses --dry-run
```

The default is also a preview. To create the missing clauses:

```bash
uv run python -m app.services.backfill_clauses --apply
```

`--document-id <id>` limits the run to one document (repeat it for several), and `--batch-size 100` sets how many document ids are loaded per batch, from 1 to 1000. It is an operator command that works on whichever database is configured, not a user-facing endpoint, so check the database configuration before applying it. It makes no AI or Docker extraction calls, prints aggregate counts without document contents or credentials, and leaves the original document text unchanged.

Each document is locked and committed on its own. Documents that already have any saved clauses are skipped, so reruns keep ids and existing explanations, and partial clause sets are deliberately left as they are. A document that fails is rolled back while the others continue, and the command exits nonzero if any failed, with earlier successes still committed. Fix the cause and run it again for the documents still missing clauses. A database with no missing clauses is a successful no-op. Concurrent changes can make the first candidate count differ from the number processed.

### Clause explanations (T-72)

After pulling, run `uv run alembic upgrade head` from `02_backend` to create `app.clause_explanations`. `POST /documents/{document_id}/explain` starts explaining a document's clauses. It answers 202 with the job envelope, `Location: /operations/<job_id>` and `Retry-After: 2`, or 200 with the document when every clause already has an explanation (no model call).

The job explains ten clauses per model call under the shared pace. It checks each explanation (at most 60 words, and not flagged by the advice rules); a clause that fails is asked once more on its own. It stores each batch before the next call and stops at a batch that still fails, keeping what it has stored. Poll the job with `GET /operations/{job_id}`. `GET /documents/{document_id}` returns each clause's `explanation` (null until it has one) and the document's `explanation_progress`. "Continue explaining", a new start after a failed job, makes a new job for the missing clauses only.

## Legal-aid directory

From `02_backend`, apply migrations and fill the curated directory in each local database:

```bash
uv run alembic upgrade head
uv run python -m app.services.seed_legal_aid
```

The seed validates three maintained entries and inserts or updates them by stable ids. Rerunning it creates no duplicates and removes no other entries. The public source pages were checked on 2026-11-03 and are linked in each entry's website field; update and recheck the seed when contact details change.

`GET /legal-aid?jurisdiction=US-IN` returns the Indiana entries, and `US-FED` returns national resources, ordered by name, then id. It requires sign-in and acceptance of the current terms. National locators help people find providers; listing a resource doesn't guarantee eligibility, representation or coverage of federal cases. Phone numbers may be null for directories that are website-based.

## Glossary

From `02_backend`, after `uv run alembic upgrade head`, fill the glossary on every database (your laptop and the host):

```bash
uv run python -m app.services.seed_glossary
```

It prints how many terms it seeded and makes the table `app.glossary_terms` mirror `app/services/glossary_terms.json`: terms added to the file are inserted, changed ones are updated and removed ones are deleted. Run it again after editing the file. `GET /glossary` is public and returns the terms sorted alphabetically, ignoring case. A database that hasn't been seeded shows no glossary marks and an empty glossary page.

## Legal corpus

### Ingest statutes

The statute ingestion downloads the U.S. Code and the Indiana Code, splits each section into chunks, embeds them and stores one row per chunk in `law.statute_chunks`. Run it from `02_backend`.

Start with a dry run. It parses and chunks, then prints counts; it embeds nothing and doesn't touch the database:

```bash
uv run python -m app.ingestion.statutes.ingest --source uscode --titles 1 4 --dry-run
```

Then a sample run, which embeds the chunks and writes them (the database must be running and migrated):

```bash
uv run python -m app.ingestion.statutes.ingest --source uscode --titles 1 4
```

`--titles` is the sample mode: give it title numbers separated by spaces when you don't want the whole corpus. The full runs take about an hour for the U.S. Code and about 50 minutes for Indiana:

```bash
uv run python -m app.ingestion.statutes.ingest --source uscode
uv run python -m app.ingestion.statutes.ingest --source indiana
```

Both are safe to rerun: rows that already exist are updated in place, never duplicated. Each run is recorded in `law.corpus_runs`, with `records_added` set to the number of chunks written. Downloads are cached under `02_backend/data/` (ignored by git), so a second run doesn't download them again. `--help` lists every option.

- While uscode.house.gov is under maintenance, download from the Wayback Machine copy instead by adding `--base-url https://web.archive.org/web/20260828id_/https://uscode.house.gov/download/ --release-point 119-102not101`.
- Indiana needs no API key, but its server only sends the zip to a client with a descriptive User-Agent, which the code sends.
- `--as-of YYYY-MM-DD` picks which dated versions of Indiana sections count as current law (default: today's date in Indiana).
- `effective_date` is NULL when the source states no date. Never read a NULL as "in force today".

### Load the statute corpus from a snapshot

Instead of running the full ingestion (about two hours of embedding), you can load a snapshot of the finished corpus. Ask Noah for `jurix-statutes-2026-10-04.sql.gz` (416 MB, too large for git). It holds the full U.S. Code (release point 119-102not101) and the 2026 Indiana Code as ingested on 2026-10-02.

Start the database and apply the migrations first (`docker compose up -d`, then `uv run alembic upgrade head` in `02_backend`). Then, from the repository root:

```bash
docker compose cp path/to/jurix-statutes-2026-10-04.sql.gz db:/tmp/statutes.sql.gz
docker compose exec db sh -c "gunzip -c /tmp/statutes.sql.gz | psql -U jurix -d jurix -v ON_ERROR_STOP=1 -q"
```

The second command takes a minute or two and ends by printing the row counts: 102,396 chunks for `US-FED` and 85,432 for `US-IN`. Run it once. Afterwards you can delete the copy with `docker compose exec db rm /tmp/statutes.sql.gz`.

- It only adds or updates rows in `law.statute_chunks` and `law.corpus_runs`. Nothing is deleted and no other table is touched.
- Your own database assigns the chunk ids and run ids, so they can't collide with rows you already have, such as case-law chunks.
- It runs in one transaction, so if it fails, nothing changes.
- The snapshot was made at migration `statute_jurisdiction_codes`. It also loads at later migrations that leave the columns of `law.statute_chunks` and `law.corpus_runs` unchanged (checked at `statute_chunks_text_search`). After a change to those columns, ask for a new snapshot.

### Ingest case law

The case-law ingestion fetches opinions of the Indiana Supreme Court (`ind`) and the Indiana Court of Appeals (`indctapp`) from CourtListener, chunks and embeds them, and stores them in `law.case_law_chunks`. It needs `COURTLISTENER_API_TOKEN` in `.env`. From `02_backend`:

```bash
uv run python -m app.ingestion.case_law.ingest --limit 20 --dry-run   # fetch, parse and chunk only
uv run python -m app.ingestion.case_law.ingest --limit 20             # embed and store
```

`--courts` picks one or both court ids (default: both), `--limit N` caps the cases per court (default: no limit), `--filed-after YYYY-MM-DD` takes only opinions filed after that date, and `--dry-run` skips the embedding and the database. `--help` lists the options.

### Refresh the corpus

The refresh brings a stored corpus up to date one source at a time: the U.S. Code (only the titles behind the current release point), then the Indiana Code (downloaded afresh), then case law (the opinions each court filed since its newest stored one). It deletes the statute sections that left the source. Run it by hand from `02_backend`. A full run that finds a new U.S. Code release point takes about two hours:

```bash
uv run python -m app.ingestion.refresh                                 # every source
uv run python -m app.ingestion.refresh --source uscode --titles 1 4    # a small run
```

- `--source` picks one or more of `uscode`, `indiana` and `case_law` (default: all three, in that order).
- `--titles` re-ingests only these titles (for example `1 4` for the U.S. Code, `32` for Indiana). It needs exactly one statute source.
- `--limit N` stops a statute step after N sections and then removes nothing, which is useful for trying the command. For the case-law step it sets the cases asked of each court (20 by default).
- `--base-url` is the U.S. Code's download area, as for the ingestion command.

The command exits 0 when every step succeeded, 1 when a step failed or another refresh is running, and 2 for a usage error. Each step records one run in `law.corpus_runs` with its outcome, the sections (for case law, opinions) it added and removed, the date its text is current through, and why it failed if it did. Read them on the two status pages, `/admin/statute-status` and `/admin/case-law-status`, which also show the last successful refresh and the next scheduled one.

Only one refresh runs at a time. A second one exits 1 and does nothing, because each refresh removes the rows it didn't write, so two at once would delete each other's rows. Don't run an ingestion command on the same source meanwhile either.

The monthly schedule is a crontab entry (`crontab -e`) that runs `02_backend/refresh_monthly.sh` at 08:00 UTC on the first day of each month:

```
0 8 1 * * /path/to/Jurix/02_backend/refresh_monthly.sh
```

Cron reads the hour in the machine's own time zone. The host's clock is UTC, so the line works there as written. On a machine in another time zone, convert 08:00 UTC to its local hour (03:00 in Indiana in winter, 04:00 in summer). The script runs the refresh with any arguments you give it (`./refresh_monthly.sh --source uscode --titles 1 4` tries it by hand), writes everything the command prints to `02_backend/data/refresh-logs/refresh-<UTC date and time>.log` (ignored by git), and exits with the command's status.

After a refresh that rewrote a whole code, reclaim the space and update the planner's statistics by hand, from the repository root:

```bash
docker compose exec db psql -U jurix -d jurix -c "VACUUM (ANALYZE) law.statute_chunks"
```

## Evaluation (T-90, T-91)

The evaluation command runs the whole pipeline on a fixed suite and stores the result. The suite is the ten retrieval benchmark questions, the eight answer cases in `02_backend/app/eval/cases.json` (each searched, answered and checked the way a user's request is) and two sample contracts from `02_backend/tests/fixtures/contracts/` (`synthetic-lease.txt` and `synthetic-terms-of-service.txt`, every clause explained). It needs the database migrated and `GENAI_API_KEY` and `GENAI_MODEL` in `.env`.

Each answer case is answered in both styles, Detailed and Simple, from one search, so a run makes about 160 to 200 model calls and takes a few minutes. Run it while nobody is using the app, since the API and the command share the provider's limit of 20 calls a minute. From `02_backend`:

```bash
uv run python -m app.eval                  # the report goes to data/evaluations/
uv run python -m app.eval --out some/dir   # or to another folder
```

Each run is stored in `app.evaluation_runs` with the commit it ran on and whether the working tree had uncommitted changes. It also writes a dated Markdown report (`evaluation-<date>-<id>.md`) to `02_backend/data/evaluations/`, which git ignores. The command prints the run's id, the report's path and the scores. It exits 0 when every gate passed and 1 when the run itself failed. It exits 3 when the run completed but a gate failed, which happens when:

- fewer than 8 of the 10 questions were found,
- an answer case failed in either style,
- the Simple average grade isn't lower than the Detailed one over the cases that passed in both styles, or
- a contract failed.

The readability grade (Flesch-Kincaid, against a target of grade 8 to 10) is reported but not gated. The tests run the same code on fixtures with a fake model (`tests/test_eval.py`), so CI never calls the model.

Administrators see the stored runs at `/admin/evaluation`: each run's scores, its cases with the answers as evaluated, the comparison with the previous run, and the report. `/admin/retrieval-benchmark` shows the latest run. The page says how each run's commit relates to the commit the API is running. The API reads its commit once, when it starts, so restart it after a pull.

A run stopped with Ctrl-C is stored as failed. A run whose process is killed (a closed terminal, `kill -9`) keeps the status `running`, since nothing marks it failed later. Mark such a row failed on your own database, using its id from the page: `docker compose exec db psql -U jurix -d jurix -c "UPDATE app.evaluation_runs SET status = 'failed', completed_at = now() WHERE id = '<run id>'"`.

## Admin pages

Administrators can open `/admin/statute-status` to see what the statute corpus holds: the section and chunk counts for each jurisdiction and source (the U.S. Code release point, the Indiana Code edition), when the last run that wrote chunks finished, and five sample sections. The API behind it is `GET /admin/statute-status`, which answers 403 to anyone whose `role` isn't `admin`.

The app has no way to grant the role yet, so set it on your own local Docker database (never a shared one) from the repository root, after your first sign-in and terms acceptance:

```bash
docker compose exec db psql -U jurix -d jurix -c "UPDATE app.users SET role = 'admin' WHERE email = 'you@example.com'"
```

Expect `UPDATE 1`. `UPDATE 0` means the row doesn't exist yet (accept the terms first) or the address is spelled differently. The change takes effect on the next request, and `role = 'user'` undoes it.
