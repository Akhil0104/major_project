# BizMind

BizMind is an AI-powered restaurant intelligence and operations platform built with a React + TypeScript + Vite frontend (`frontend`) and a FastAPI + SQLAlchemy + PostgreSQL backend (`backend`).

## Project structure

```text
BizMind/
├── frontend/
│   ├── src/
│   │   ├── api/                 # Axios client, TypeScript types, and domain API wrappers
│   │   ├── assets/              # Static frontend assets
│   │   ├── components/          # Shared UI primitives (buttons, modals, tables, filters)
│   │   ├── features/            # Feature modules (auth, workspace, orders, sales, menu,
│   │   │                        # inventory, procurement, waste, expenses, analytics,
│   │   │                        # demand, intelligence, copilot, reports, development)
│   │   ├── App.tsx              # Route-level React.lazy + Suspense routing
│   │   └── main.tsx
│   ├── .env.example
│   ├── package.json
│   ├── vercel.json
│   └── vite.config.ts           # Proxies /api to http://127.0.0.1:8000
├── backend/
│   ├── app/
│   │   ├── agents/              # LangGraph Copilot (StateGraph) & deterministic evidence
│   │   ├── api/                 # FastAPI routers mounted under /api/v1
│   │   ├── core/                # Pydantic Settings (config.py)
│   │   ├── db/                  # SQLAlchemy 2.0 base, session, and 27 ORM models
│   │   ├── schemas/             # Pydantic request/response schemas
│   │   ├── services/            # Deterministic business, analytics, forecast, and AI services
│   │   └── main.py              # FastAPI application entrypoint
│   ├── migrations/              # Alembic revisions 0001 through 0013_auth_otp_two_factor
│   ├── tests/                   # Pytest suite (25 test modules)
│   ├── .env.example
│   ├── alembic.ini
│   └── pyproject.toml
├── .github/workflows/backend.yml
├── .env.example                 # Root reference template (never commit real .env files)
├── .gitignore
├── render.yaml
└── README.md
```

## Implemented functionality

### Completed core modules (PostgreSQL-backed)
- **Authentication & Multi-Tenant Workspaces**: Email/password registration and JWT login, multi-restaurant memberships (`owner`, `manager`, `analyst`), branch CRUD & activation, and tenant-isolated composite foreign keys across all 27 PostgreSQL tables (Alembic head `0012_supplier_catalog_po`).
- **Menu, Recipes & Profitability**: Menu categories, menu items, ingredients, recipe yields and ingredient lines, and Menu Engineering quadrant profitability using current ingredient costs.
- **Orders & Sales Integrity**: Order lifecycle (`draft` → `completed` / `cancelled`) with server-side menu pricing, row-level locking (`with_for_update()`), atomic `SaleLine` creation on completion, cancellation reasons, and audit logs.
- **Excel & CSV Data Import**:
  - Supports `.xlsx` (multi-sheet selection, column type inference, interactive column mapping, downloadable `.xlsx` templates) and `.csv` up to **5 MB** / **5,000 rows** (legacy CSV sales endpoint enforces **1 MB** / **5,000 rows**).
  - Supports importing `sales`, `inventory`, `expenses`, `purchases` (draft POs), and `customers`, with row-level validation and SHA-256 `ImportBatch` duplicate protection.
- **Branch-Level Inventory & Procurement**: Per-branch ingredient stock balances (`BranchIngredientStock`), low-stock/reorder thresholds, physical counts, inter-branch transfers, immutable `InventoryTransaction` ledger, suppliers, supplier-ingredient catalogs (`SKU`, `unit_price`, `MOQ`, `lead_time_days`), multi-line POs (`draft`, `approved`, `rejected`, `submitted`, `partially_received`, `received`, `cancelled`), controlled receiving, procurement spend analytics, and forecast/on-order-aware reorder suggestions.
- **Waste & Expense Management**: Branch-scoped waste recording linked to the inventory ledger, operational expense tracking & voiding, and deterministic net operating calculations.
- **Analytics, Charts & Exports**: Daily/weekly/monthly sales trends, branch comparisons, item/category rankings, structured `line` / `bar` / `donut` charts (`GET /analytics/charts`), CSV report exports, and `.xlsx` AI business report exports with native Excel charts and formula-injection escaping.
- **Demand Forecasting & Preparation Planning**: Coverage-gated `daily_average` and `day_of_week` baselines (`24` distinct sales days in a `28`-day window) with 7-day holdout `MAE`/`RMSE` accuracy, branch-aware ingredient planning, and observation-gated preparation suggestions (`14` daily observations per item).

### AI architecture (actual implementation)
- **LangGraph Copilot** (`backend/app/agents/copilot.py`): A single compiled `StateGraph` (`retrieve_sales_evidence` → `generate_grounded_answer`) that queries verified PostgreSQL service outputs across 9 domains (`sales`, `orders`, `inventory`, `waste`, `expenses`, `menu`, `forecast`, `procurement`, `intelligence`) and passes them to an OpenAI-compatible `/chat/completions` endpoint (`temperature=0`).
- **Deterministic Intelligence & Fallback**: `build_intelligence_radar` and `build_recommendations` (`backend/app/services/intelligence.py`) compute rule-based operational signals (including branch-scoped forecast readiness and overdue POs). `POST /copilot/insights` and `POST /analytics/ai-report` work deterministically from PostgreSQL even when no external LLM model is reachable.
- **Not implemented**: There are no separate communicating autonomous sub-agents, no vector/embedding RAG store, and no PDF report export.
- **Administration & Readiness Pages**: `/profile`, `/settings` (owner restaurant configuration + `/api/v1/ready` readiness check), `/users` (authenticated membership & backend role definitions), and `/notifications` (Intelligence Radar operational alerts). Team directory/invitation and personal notification inbox endpoints remain unimplemented on the backend.

## Backend setup (Windows PowerShell)

Requirements: Python 3.12+ and PostgreSQL (verified with PostgreSQL 17). Standard `postgres://` and `postgresql://` database URLs are normalized to SQLAlchemy's installed `postgresql+psycopg` driver.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Edit `backend/.env` and set:
- `DATABASE_URL` (e.g. `postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/bizmind_db`)
- `BIZMIND_JWT_SECRET` (generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"`)
- `BIZMIND_ENVIRONMENT=development`

Optional Ollama / Qwen3 setup for `POST /copilot/chat` and LLM-authored AI report summaries:
```powershell
ollama pull qwen3:8b
```
Keep `BIZMIND_LLM_BASE_URL=http://localhost:11434/v1`, `BIZMIND_LLM_MODEL=qwen3:8b`, and `BIZMIND_LLM_API_KEY=ollama` (or your provider key) in `backend/.env`.

Apply migrations and start the API:
```powershell
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Health & readiness endpoints:
- `GET http://127.0.0.1:8000/api/v1/health`
- `GET http://127.0.0.1:8000/api/v1/ready`

Run backend checks:
```powershell
python -m pip check
ruff check app tests migrations
alembic check
pytest
```

To include PostgreSQL migration and row-locking tests locally, set `BIZMIND_TEST_DATABASE_URL` to a disposable PostgreSQL database before running `pytest` (never point it at a production database).

### Opt-in local demo workspace (`Spice & Ember Kitchen`)

`backend/scripts/seed_demo_workspace.py` seeds a deterministic synthetic restaurant (`Spice & Ember Kitchen`) with 2 active branches (`Midtown Flagship` and `Harborfront Express`), 30 days of completed orders & sales lines, Stars/Plowhorses/Puzzles/Dogs menu items with recipes, branch inventory with low-stock scenarios, suppliers, multi-state purchase orders, waste records, and operational expenses.

Prerequisites:
1. Run against a local `localhost`/`127.0.0.1`/SQLite database only (production/staging environments and non-local DB hosts are automatically rejected).
2. Run `alembic upgrade head` first.
3. Configure local demo credentials in PowerShell (minimum 12-character password):

```powershell
cd backend
$env:BIZMIND_DEMO_EMAIL="demo.owner@spiceandember.local"
$env:BIZMIND_DEMO_PASSWORD="ReplaceWithLocalDemoPassword123!"
.\.venv\Scripts\python.exe -m scripts.seed_demo_workspace --confirm-demo-seed
```

The command is idempotent (re-running skips creation if `"Spice & Ember Kitchen"` already exists). To safely reset and recreate **only** `"Spice & Ember Kitchen"` without touching other tenants or users:

```powershell
.\.venv\Scripts\python.exe -m scripts.seed_demo_workspace --confirm-demo-seed --reset-demo
```

## Frontend setup (Windows PowerShell)

Requirements: Node.js 20.19+ or 22.12+.

```powershell
cd frontend
npm install
npm run dev -- --host localhost --port 5173
```

Vite serves the UI at `http://localhost:5173` and proxies `/api` requests to `http://127.0.0.1:8000`.

Run frontend checks:
```powershell
npx tsc --noEmit
npm run lint
npm test -- --run --maxWorkers=1
npm run build
```

## Deployment (Render)

The repository includes a complete [render.yaml](render.yaml) Blueprint that provisions:
1. **`bizmind-db`** — Render Managed PostgreSQL database.
2. **`bizmind-api`** — FastAPI Web Service (`rootDir: backend`).
3. **`bizmind-web`** — React + Vite Static Site (`rootDir: frontend`) with SPA rewrite routing (`/*` → `/index.html`).

### 1. Deploy with Render Blueprint (`render.yaml`)

1. In the Render Dashboard, choose **New + → Blueprint** and connect `https://github.com/Akhil0104/major_project` (`main` branch).
2. Render creates `bizmind-db`, `bizmind-api`, and `bizmind-web`, automatically wiring `DATABASE_URL` from `bizmind-db` and generating `BIZMIND_JWT_SECRET`.
3. Once the services are created and you have their assigned `*.onrender.com` URLs, set the cross-service environment variables:
   - On **`bizmind-web`**: set `VITE_API_BASE_URL` to your backend URL with `/api/v1` (e.g. `https://major-project-oal3.onrender.com/api/v1`), then trigger a manual redeploy of `bizmind-web` so Vite bakes the URL into `dist/`.
   - On **`bizmind-api`**: set `BIZMIND_CORS_ORIGINS` to your frontend origin as a JSON array or comma-separated HTTPS origin (e.g. `["https://bizmind-web.onrender.com"]`).

### 2. Service Settings Reference

#### Backend (`bizmind-api`)
- **Runtime:** Python (`PYTHON_VERSION=3.12.10`)
- **Root Directory:** `backend`
- **Build Command:** `pip install .`
- **Start Command:** `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Health Check Path:** `/api/v1/ready` (verifies database connectivity via `SELECT 1`; `/api/v1/health` is also available for liveness)

#### Frontend (`bizmind-web`)
- **Type:** Static Site (`NODE_VERSION=22.12.0`)
- **Root Directory:** `frontend`
- **Build Command:** `npm ci && npm run build`
- **Publish Directory:** `dist`
- **Rewrite Rule:** `/*` → `/index.html` (for React Router client-side routes)

### 3. Production Environment Variables

| Service | Variable | Required | Notes |
| --- | --- | --- | --- |
| `bizmind-api` | `BIZMIND_ENVIRONMENT` | Yes | Set to `production` |
| `bizmind-api` | `DATABASE_URL` | Yes | Auto-wired from `bizmind-db` (`postgres://` / `postgresql://` is normalized to `postgresql+psycopg://`) |
| `bizmind-api` | `BIZMIND_JWT_SECRET` | Yes | At least 32 characters (auto-generated by `render.yaml`) |
| `bizmind-api` | `BIZMIND_CORS_ORIGINS` | Yes | HTTPS origins only, e.g. `["https://bizmind-web.onrender.com"]` |
| `bizmind-api` | `BIZMIND_API_PREFIX` | No | Defaults to `/api/v1` |
| `bizmind-api` | `BIZMIND_LLM_BASE_URL` | No | Remote OpenAI-compatible HTTPS `/v1` URL (localhost Ollama is ignored in `production`) |
| `bizmind-api` | `BIZMIND_LLM_MODEL` | No | Model name when `BIZMIND_LLM_BASE_URL` is configured |
| `bizmind-api` | `BIZMIND_LLM_API_KEY` | No | Provider API key when `BIZMIND_LLM_BASE_URL` is configured |
| `bizmind-api` | `BIZMIND_SMTP_*` | No | Optional SMTP (`HOST`, `PORT`, `USERNAME`, `PASSWORD`, `FROM`, `USE_TLS`) for email verification, password reset, and 2FA OTP |
| `bizmind-web` | `VITE_API_BASE_URL` | Yes | Deployed backend URL + `/api/v1`, e.g. `https://major-project-oal3.onrender.com/api/v1` |

### 4. Database Migrations & Ollama Behavior on Render

- **Database migrations:** `alembic upgrade head` runs in `bizmind-api`'s `startCommand` before `uvicorn` starts, applying all revisions (`0001` through `0013_auth_otp_two_factor`).
- **Ollama / AI Copilot:** Localhost Ollama (`http://localhost:11434/v1`) is not reachable inside Render containers. In `production`, local LLM hosts are treated as unconfigured so `POST /api/v1/restaurants/{id}/copilot/insights` and `POST /api/v1/restaurants/{id}/analytics/ai-report` immediately use deterministic PostgreSQL-backed fallbacks without timing out, while `POST /api/v1/restaurants/{id}/copilot/chat` requires a remote OpenAI-compatible HTTPS endpoint.
- Store all production secrets in Render's environment settings and enable automated PostgreSQL backups (`pg_dump` or Render managed snapshots).
