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
│   ├── migrations/              # Alembic revisions 0001 through 0012_supplier_catalog_po
│   ├── tests/                   # Pytest suite (21 test files, 112 tests)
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
- **Development placeholders**: `/users`, `/notifications`, `/settings`, and `/profile` render `DevelopmentPage` placeholders in the frontend.

## Backend setup (Windows PowerShell)

Requirements: Python 3.12+ and PostgreSQL (verified with PostgreSQL 17).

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

## Frontend setup (Windows PowerShell)

Requirements: Node.js 20+.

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

## Deployment

- `render.yaml` deploys the FastAPI service from `backend/` with `BIZMIND_ENVIRONMENT=production`, requiring:
  - `DATABASE_URL` using `postgresql+psycopg://...`
  - `BIZMIND_JWT_SECRET` with at least 32 characters
  - `BIZMIND_CORS_ORIGINS` as a JSON array of HTTPS origins only (e.g. `["https://app.example.com"]`)
- `frontend/vercel.json` configures SPA fallback routing on Vercel; set `VITE_API_BASE_URL` to your deployed HTTPS API base URL (e.g. `https://api.example.com/api/v1`).
- Store all production secrets in your hosting provider's environment settings and configure TLS termination and automated PostgreSQL backups (`pg_dump` or managed snapshots).
