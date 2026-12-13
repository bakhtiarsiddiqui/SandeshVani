# SandeshVani — Local Development Guide (macOS / Apple Silicon)

This guide documents how to set up, configure, run, and test the complete SandeshVani platform locally on macOS (Apple Silicon M1/M2/M3).

---

## 1. System Architecture & Components

```
                    ┌─────────────────────────┐
                    │   React 19 + Vite UI   │
                    │  http://127.0.0.1:5173  │
                    └───────────┬─────────────┘
                                │ HTTP / REST (CORS)
                                ▼
                    ┌─────────────────────────┐
                    │  FastAPI Backend Server │
                    │  http://127.0.0.1:8000  │
                    │   OpenAPI /docs         │
                    └───────┬──────────┬──────┘
                            │          │
             ┌──────────────┘          └──────────────┐
             ▼                                        ▼
┌─────────────────────────┐              ┌─────────────────────────┐
│ PostgreSQL 15 Database │              │  AI Campaign Assistant  │
│  Port 5432, revision 0019│             │  (Ollama/Groq/Gemini/   │
│  Organization-mode release│            │   In-Memory FakeProvider│
└─────────────────────────┘              └─────────────────────────┘
```

- **Frontend**: React 19, JavaScript, Vite, Tailwind CSS, DaisyUI.
- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2.0 (asyncio + asyncpg), Alembic, Pydantic v2.
- **Database**: PostgreSQL 15 running locally on port 5432 with 3-tier role security (`sandeshvani_owner`, `sandeshvani_migrator`, `sandeshvani_app`).
- **AI Subsystem**: Integrated LangGraph & provider pipeline supporting Ollama, Groq, Gemini, and test FakeProvider.

---

## 2. Prerequisites

- **macOS Architecture**: Apple Silicon (`arm64`)
- **Python**: 3.12+ (tested with Python 3.12.5)
- **Node.js**: v18+ (tested with Node v26.0.0, npm 11.12.1 via Homebrew)
- **PostgreSQL**: PostgreSQL 15 (`/opt/homebrew/opt/postgresql@15/bin/`)
- **Git**: 2.39+

---

## 3. Environment Configuration

### Backend: `backend/.env`
Create `backend/.env` based on `backend/.env.example`:

```ini
APP_NAME=SandeshVani
ENVIRONMENT=local
LOG_LEVEL=DEBUG
ALLOWED_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173","http://localhost:3000"]

# Database Connection (Application Runtime)
POSTGRES_USER=sandeshvani_app
POSTGRES_PASSWORD=<your-local-db-password>
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
POSTGRES_DB=sandeshvani

# Migration Database Connection (Alembic DDL Execution)
MIGRATION_DATABASE_URL=postgresql+asyncpg://sandeshvani_migrator:<your-migration-password>@127.0.0.1:5432/sandeshvani
MIGRATION_DATABASE_ROLE=sandeshvani_owner

# Authentication & Security
CSRF_SECRET=<generate-random-secret>
COOKIE_SECURE=false
COOKIE_SAMESITE=lax
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7

# Email / Mail Sink
ENABLE_LOCAL_MAIL_SINK=true
DEV_MAIL_SMTP_HOST=127.0.0.1
DEV_MAIL_SMTP_PORT=1025

# AI Campaign Assistant Subsystem
OLLAMA_ENABLED=false
AI_SERVICE_API_KEY=
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2
```

> **Note on JWT Keys in Local Mode:** When `JWT_PRIVATE_KEY` and `JWT_PUBLIC_KEY` are left blank in the `local` environment, the backend automatically generates an ephemeral RS256 key pair at startup for seamless local development.

### Frontend: `frontend/.env.local`
Create `frontend/.env.local`:

```ini
VITE_API_URL=http://127.0.0.1:8000/api/v1
```

---

## 4. Database Setup & Migrations

### 1. Start PostgreSQL Service
```bash
brew services start postgresql@15
# Or manually:
/opt/homebrew/opt/postgresql@15/bin/pg_ctl -D /opt/homebrew/var/postgresql@15 start
```

### 2. Configure Database & Roles
Connect to PostgreSQL using your macOS username as superuser:
```bash
psql -U $(whoami) -d postgres
```

Execute role and database setup:
```sql
CREATE DATABASE sandeshvani;

CREATE ROLE sandeshvani_owner NOLOGIN;
CREATE ROLE sandeshvani_migrator WITH LOGIN;
\password sandeshvani_migrator
CREATE ROLE sandeshvani_app WITH LOGIN;
\password sandeshvani_app

ALTER DATABASE sandeshvani OWNER TO sandeshvani_owner;
GRANT sandeshvani_owner TO sandeshvani_migrator WITH ADMIN OPTION;

\c sandeshvani
GRANT USAGE, CREATE ON SCHEMA public TO sandeshvani_owner, sandeshvani_migrator;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO sandeshvani_app;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO sandeshvani_app;
ALTER DEFAULT PRIVILEGES FOR ROLE sandeshvani_owner IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO sandeshvani_app;
ALTER DEFAULT PRIVILEGES FOR ROLE sandeshvani_owner IN SCHEMA public GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO sandeshvani_app;
```

### 3. Run Alembic Migrations
```bash
cd backend
.venv/bin/alembic upgrade 0019_audience_demographics
```
For the Milestones 1–3 release, the expected database revision is
`0019_audience_demographics`. Verify it with:

```bash
.venv/bin/alembic current
```

Set `SANDESHVANI_DEMOGRAPHICS=1` in `backend/.env` after verifying revision 0019. Start the API and CSV workers from `backend` so both load this setting. Keep the flag off when using the legacy 0017 schema.

Revision 0019 branches from 0017. Do not target head for organization-only installations. The source includes `0018_individual_user_mode` and the merge revision 0020 for isolated testing. Individual login remains disabled. Apply the personal schema
only after a database backup and a successful isolated-database upgrade test.
It refuses to proceed when legacy AI rows have no owner and refuses a downgrade
while personal-workspace data exists.

---

## 5. Running the Application

### Start Backend Server
```bash
cd backend
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
- API Base: `http://127.0.0.1:8000/api/v1`
- Health Endpoint: `http://127.0.0.1:8000/api/v1/health`
- Interactive Swagger Docs: `http://127.0.0.1:8000/api/v1/docs`

### Start Frontend Server
```bash
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```
- Frontend Web UI: `http://127.0.0.1:5173`

### Stopping Services
```bash
pkill -f "uvicorn app.main:app"
pkill -f "vite"
```

---

## 6. Running Tests & Quality Verification

All test suites can be run locally without external cloud dependencies:

### 1. AI Campaign Assistant Tests (Offline with FakeProvider)
```bash
cd backend
.venv/bin/pytest ai/tests/ -v
# Output: see the current submission verification record for actual results.
```

### 2. Backend Unit & Integration Tests (Offline SQLite in-memory)
```bash
cd backend
.venv/bin/pytest tests/ -v
# Output: see the current submission verification record for actual results.
```

### 3. Ruff Code Quality & Formatting
```bash
cd backend
.venv/bin/ruff check .
.venv/bin/ruff format --check .
# Output: All checks passed, 141 files checked
```

### 4. Python Dependency Integrity
```bash
cd backend
.venv/bin/pip check
# Output: No broken requirements found
```

### 5. Frontend Unit & Component Tests (Vitest)
```bash
cd frontend
npm test -- --run
# Output: see the current submission verification record for actual results.
```

### 6. Frontend Production Build
```bash
cd frontend
npm run build
# Output: Built successfully into dist/
```

---

## 7. AI Campaign Assistant Configuration

The browser uses its authenticated organization session. See [AI configuration and checks](docs/ai/api.md) for service authentication, provider selection and failure handling.

Run these processes in separate terminals from the backend directory. Use the same environment and restricted application role as the API.

```bash
.venv/bin/python -m ai.worker --no-mock-executions
.venv/bin/python -m app.workers.local_outbox
```

The first process handles AI jobs, schedules and simulated distribution. The second is an explicit local alternative to Celery for queued CSV files and legacy mock executions. Use one outbox publisher per environment. Both processes operate on actual queued work. For demonstrations use a disposable database and a separate private import directory. Keep the API and workers on the same schema setting. On 0017 leave `SANDESHVANI_DUAL_OWNER_SCHEMA` unset. Setting it to 1 maps the additional fields on isolated 0018 databases and does not enable personal workspaces.

For a self-contained run with temporary users, a private upload directory and screenshots, see [browser acceptance](docs/acceptance/README.md). Never use a shared database as a destructive test target.

---

## 8. Optional Services & Limitations

- **Redis & Celery**: Used for broker-backed asynchronous imports. Local development can run the explicit local outbox worker below. Browser AI jobs need the separate AI worker.
- **Mailpit**: In `local` environment with `ENABLE_LOCAL_MAIL_SINK=true`, emails (e.g. registration confirmation) are captured by the in-memory sink (`app.services.email`). To view sent emails in a browser, Mailpit can optionally be run on port 1025/8025.
- **Ollama**: To enable live local LLM text generation, install and start Ollama (`brew install ollama && ollama run llama3.2`).

---

## 9. Troubleshooting Tips

### macOS iCloud Drive `mmap failed: Operation canceled`
If working inside a directory synced by iCloud Drive, macOS may evict local file blocks to save space, causing Git or Python to raise `mmap failed`.
Resolve by forcing local hydration:
```bash
find . -type f -exec brctl download {} +
```

### PostgreSQL Permission Denied on `alembic_version` or Tables
Ensure `sandeshvani_migrator` has been granted `sandeshvani_owner` membership and that `MIGRATION_DATABASE_ROLE=sandeshvani_owner` is set in `backend/.env`. This ensures Alembic executes `SET LOCAL ROLE sandeshvani_owner` during migration runs.

## Gemini and Groq generation

Keep both API keys in the ignored `backend/.env` only. Check free-tier eligibility and available quota for both accounts. The default cloud order is Gemini 3.1 Flash-Lite followed by Groq GPT-OSS 120B. With Ollama disabled, sensitive requests can use cloud providers after the application’s privacy checks. Use the local-only launcher below for offline work.

After changing keys or models restart the API and worker from `backend/` in separate terminals. Use the intended development database and stop any previous local-only API and worker first.

```sh
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```sh
.venv/bin/python -m ai.worker --no-mock-executions
```

In AI Studio select **Check AI providers**. Generate a synthetic draft and translate it. Verify the reported provider, target script, numbers, placeholders, fees and instructions before approval. Provider health alone cannot confirm generation quota or translation accuracy.

## Free local generation on this Mac

From the backend directory use three terminals with the same development database settings. The local launcher disables cloud keys for its child processes and uses an ignored Ollama runtime in `backend/var/ollama`. The model endpoint listens on loopback port 11435. Do not start a duplicate server if it is already running.

1. Run `sh run-local-ai.sh serve`. On a new installation extract the official macOS Ollama CLI archive into `var/ollama` first. Run `sh run-local-ai.sh pull` once while the server is running.
2. Run `sh run-local-ai.sh api` instead of the normal API launch command.
3. Run `sh run-local-ai.sh worker` to process queued work. The shared worker also processes due distribution schedules. Check the database target before starting it.
4. Start the frontend as usual. Sign in, activate an organization, open AI Campaign Assistant and choose **Check AI providers**. Verify Ollama is reachable. Enter verified facts, submit the brief and inspect every variation. Check factual accuracy and language quality before human approval.

To run the browser scenario with local generation and no live application data, start only the model server and use `SV_LOCAL_AI=1 SV_BROWSER=1 .venv/bin/pytest -ra tests/test_browser_organization.py` with the disposable PostgreSQL administrator connection described in the [acceptance guide](docs/acceptance/README.md). This test starts its own API and worker.
