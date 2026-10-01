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
