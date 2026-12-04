# Jurix Code Coverage Report

**Baseline measured:** December 3, 2026  
**Revision:** `13ce4c925362a3632466e32a4e35e6288586c444` on `main`

Jurix GitHub Actions runs Vitest and pytest. This local baseline measures the frontend and backend application source with branch tracking enabled. CI currently has no coverage threshold.

| Component | Application source | Test outcome | Lines | Branches | Statements | Functions |
| --- | --- | --- | --- | --- | --- | --- |
| Frontend | `01_frontend/src/` | 816 passed across 61 files | 82.97% (3,382/4,076) | 80.60% (2,883/3,577) | 80.86% (3,679/4,550) | 85.00% (929/1,093) |
| Backend | `02_backend/app/` | 1,661 passed, 1 skipped | 95.41% (7,822/8,198) | 89.19% (1,543/1,730) | — | — |

The backend run used a fresh PostgreSQL 17 database with pgvector and all Alembic migrations applied. The retrieval benchmark skipped because its expected statute sections were absent from that database. Python executable statements are reported in the Lines column, and function coverage is unavailable from this tool.

The frontend used Node.js 22.21.1 and Vitest with V8 coverage 4.1.11 after a fresh install from the lockfile. The backend used Python 3.13.9, pytest-cov 7.1.0, and coverage.py 7.18.0.

## Verification

- `git pull --ff-only` confirmed `main` was current with `origin/main`.
- Both coverage runs completed with zero failing tests or test errors.
- The Next.js webpack production build, standalone TypeScript check, and frontend lint passed. Turbopack could not bind the local port it needed in this environment.
- Local HTML reports, JSON summaries, and test logs are stored under `coverage/13ce4c9/` in the checkout. Open `frontend/index.html` or `backend/index.html` there for per-file results.

## Collect the baseline

Use a clean checkout of the revision being measured. Start each command block in the repository root and keep the test exit status with the resulting report.

### Frontend

Use Node.js 22, matching CI. Install the coverage provider at the same version as the locked Vitest package. The HTML report includes per-file results and uncovered lines.

```bash
cd 01_frontend
npm ci
VITEST_VERSION=$(node -p "require('./node_modules/vitest/package.json').version")
npm install --no-save "@vitest/coverage-v8@${VITEST_VERSION}"
npm test -- --coverage.enabled --coverage.provider=v8 \
  --coverage.include='src/**/*.{ts,tsx}' \
  --coverage.reporter=text --coverage.reporter=json-summary \
  --coverage.reporter=html --coverage.reportsDirectory=coverage
```

Save `01_frontend/coverage/coverage-summary.json` and `01_frontend/coverage/index.html` with the run. Explicitly including the application source brings eligible files that the tests never import into the denominator.

### Backend

Use Python 3.13 and a fresh PostgreSQL test database with pgvector. Set `DATABASE_URL` to the disposable database before applying migrations. Match the CI embedding-model setup if the model is absent from the local cache. The pytest-cov dependency is added for the run through uv.

```bash
cd 02_backend
uv sync --locked
uv run --locked alembic upgrade head
uv run --locked python -c "from app.ai.embeddings import embed_query; embed_query('warm up')"
uv run --locked --with pytest-cov pytest -q -rs \
  --cov=app --cov-branch --cov-report=term-missing \
  --cov-report=json:coverage.json --cov-report=html:htmlcov
```

Save `02_backend/coverage.json` and `02_backend/htmlcov/index.html` with the run. Use the JSON report's covered and total line counts to calculate line coverage and its covered and total branch counts to calculate branch coverage. The terminal report's overall percentage combines lines and branch destinations when branch measurement is enabled. The backend scope excludes Alembic migrations because they run before instrumentation and live outside `app/`.

## Record and review each run

- Record the commit, run date, tool versions, test outcome, skipped tests, source filters, and links to both raw reports. Label an incomplete run as partial and retain the reason with its results.
- Review uncovered lines and branches in the HTML reports. Tie each proposed test to a specific file and behavior, such as an authorization denial or an error-handling path identified by the report.
- Compare runs using the same tool versions and source scope. Use the measured results above as the comparison baseline.

| File and uncovered lines or branches | Behavior to exercise | Proposed test | Owner or issue |
| --- | --- | --- | --- |
| _Add from the HTML report_ | | | |

## Repository references

- Test workflow and runtime setup. [Jurix gates](https://github.com/ShreyAgarwal71/Jurix/blob/13ce4c925362a3632466e32a4e35e6288586c444/.github/workflows/gates.yml)
- Frontend test command and Vitest dependency. [Frontend package manifest](https://github.com/ShreyAgarwal71/Jurix/blob/13ce4c925362a3632466e32a4e35e6288586c444/01_frontend/package.json)
- Backend test settings and development dependencies. [Backend project configuration](https://github.com/ShreyAgarwal71/Jurix/blob/13ce4c925362a3632466e32a4e35e6288586c444/02_backend/pyproject.toml)
