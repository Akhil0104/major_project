# BizMind

BizMind is an AI-powered restaurant intelligence and decision-support system. The application is split into an existing React + TypeScript + Vite frontend (`frontend`) and a Python FastAPI backend (`backend`).

## Project structure

```text
BizMind/
├── frontend/
│   └── src/
│       ├── api/                 # Existing HTTP clients and API types
│       ├── assets/              # Static frontend assets
│       ├── features/            # Existing feature-based pages, state, and tests
│       ├── components/          # Shared UI components
│       ├── hooks/               # Shared React hooks
│       ├── layouts/             # Shared page layouts
│       ├── pages/               # Route-level page composition
│       ├── services/            # Cross-feature service logic
│       ├── types/               # Shared frontend types
│       └── utils/               # Shared frontend utilities
├── backend/
│   ├── app/
│   │   ├── agents/              # Agentic AI workflows
│   │   ├── api/                 # FastAPI routers and dependencies
│   │   ├── core/                # Application configuration
│   │   ├── db/                  # Database setup and ORM models
│   │   ├── ml/                  # Machine-learning models and pipelines
│   │   ├── schemas/             # Request and response schemas
│   │   ├── services/            # Business logic
│   │   └── utils/               # Shared backend utilities
│   ├── migrations/              # Alembic database migrations
│   └── tests/                   # Backend tests
├── database/                    # Database reference and supporting assets
├── datasets/                    # Approved sample or development datasets
├── docs/                        # Architecture and project documentation
├── scripts/                     # Local development and maintenance scripts
├── .env.example                 # Safe reference for service environment variables
├── .gitignore                   # Generated files and local secrets excluded from Git
└── README.md
```

The existing frontend remains feature-oriented under `frontend/src/features/`, with shared-code directories available for components and cross-feature concerns. Existing backend database models and connection setup remain together under `backend/app/db/`; Alembic migrations remain under `backend/migrations/`. This organization preserves current imports and behavior rather than duplicating or relocating working code.

The root `.env.example` is a reference template only. Copy the relevant variables into `backend/.env` and `frontend/.env`; never commit populated environment files or real credentials. The more specific service templates are `backend/.env.example` and `frontend/.env.example`.

## Current implementation

The backend currently provides email/password authentication, multi-restaurant memberships, manual and CSV sales entry, date-ranged sales summaries, observed waste tracking, preparation suggestions gated on operational data, a coverage-gated demand baseline, recipe-based menu costing, ingredient planning, and a sales-grounded LangGraph copilot. Dashboard values are derived from persisted records; empty data is shown as empty rather than replaced with sample business metrics.

## Backend setup

Requirements: Python 3.12 or newer and a PostgreSQL database.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Set `DATABASE_URL` to the PostgreSQL connection string and set `BIZMIND_JWT_SECRET` to a generated secret. The copilot remains unavailable until `BIZMIND_LLM_BASE_URL`, `BIZMIND_LLM_MODEL`, and `BIZMIND_LLM_API_KEY` are configured for an OpenAI-compatible chat-completions endpoint. These provider secrets are server-only. For example, generate the JWT secret with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Then apply migrations and start the API:

```powershell
alembic upgrade head
uvicorn app.main:app --reload
```

The health endpoint is `http://127.0.0.1:8000/api/v1/health`. Run backend tests with `pytest` and lint with `ruff check app tests migrations`.

The sales CSV template has the exact header `business_date,item_name,quantity,unit_price`; dates are ISO `YYYY-MM-DD`, with up to 5,000 rows and a 1 MB size limit. Imports are previewed and validated before the all-or-nothing commit.

Demand forecasts use a daily-average baseline and are withheld until at least 24 distinct dates have sales records in the 28-day history window. Displayed observed minimum/maximum values are historical ranges, not confidence intervals. Preparation suggestions require a sufficiently supported sales forecast and at least 14 preparation observations per menu item; they use observed prepared/discarded ratios and are not trained ML predictions or savings estimates. Menu contribution uses current ingredient costs, not historical costs.

## Frontend setup

```powershell
cd frontend
npm install
npm run dev
```

The Vite development server proxies `/api` to the local FastAPI server. Frontend tests run with `npm test -- --run`.

## Deployment

The deployment files target a split deployment: the Render blueprint in `render.yaml` deploys the API from `backend`, and `frontend/vercel.json` enables client-side route fallback for the Vercel frontend. The blueprint does not create a database. Provision PostgreSQL separately and configure `DATABASE_URL`, `BIZMIND_JWT_SECRET`, and `BIZMIND_CORS_ORIGINS` in Render. Use a SQLAlchemy PostgreSQL URL with the psycopg driver, such as `postgresql+psycopg://...`. Set `BIZMIND_CORS_ORIGINS` to a JSON array containing the deployed frontend origin, and set Vercel's `VITE_API_BASE_URL` to the API's base URL. Configure the LLM environment variables only if enabling the copilot.

Generate a unique JWT secret for production and store all secrets in the hosting provider's environment settings; do not commit them. Configure an LLM provider only after reviewing its data handling, since copilot questions and retrieved sales summaries are sent to that provider.
