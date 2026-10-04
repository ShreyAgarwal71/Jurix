# Jurix

Legal research for people without legal training. Design docs live in `03_documents/`.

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

## Backend layout

```
02_backend/app/
  main.py        FastAPI app; register new routers here
  core/          settings and database session
  models/        SQLAlchemy models (import each one in models/__init__.py)
  routers/       one file per feature area
  services/      business logic
  ingestion/     case_law/ and statutes/ ingestion scripts
  ai/            AiClient interface (the only place that talks to the model provider)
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

`--titles` is the sample mode: use it if you don't want the whole corpus. The full runs take about an hour for the U.S. Code and about 25 minutes for Indiana:

```bash
uv run python -m app.ingestion.statutes.ingest --source uscode
uv run python -m app.ingestion.statutes.ingest --source indiana
```

Both are safe to re-run: rows that already exist are updated in place, never duplicated. Each run is recorded in `law.corpus_runs`, with `records_added` = the number of chunks written. Downloads are cached under `02_backend/data/` (git-ignored), so a second run does not download them again. `--help` lists every option.

- While uscode.house.gov is under maintenance, download from the Wayback Machine copy instead: add `--base-url https://web.archive.org/web/20260828id_/https://uscode.house.gov/download/ --release-point 119-102not101`.
- Indiana needs no API key, but its server only sends the zip to a client with a descriptive User-Agent, which the code sends.
- `--as-of YYYY-MM-DD` picks which dated versions of Indiana sections count as current law (default: today's date in Indiana).
- `effective_date` is NULL when the source states no date. Never read a NULL as "in force today".

## Onboarding and frontend

The landing page is `/`, current research terms are `/terms`, and intake is `/research`.
See [Onboarding setup and verification](03_documents/06%20Onboarding%20Setup%20and%20Verification.md)
for Clerk configuration, environment variables, tests, and the manual walkthrough.
Use Node 22.12 or newer for the frontend and test tools.
