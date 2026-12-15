# RetailMind AI · Genxcoders

**Predict smarter. Stock smarter. Sell better.**

RetailMind AI is a retail inventory intelligence and demand forecasting project developed by the Genxcoders hackathon team. It brings stock monitoring, replenishment decisions, store ordering and warehouse fulfilment into a single application.

[![Frontend](https://img.shields.io/badge/Frontend-React%20%2B%20TypeScript-blue)](frontend/)
[![Backend](https://img.shields.io/badge/Backend-FastAPI-009688)](backend/)
[![Database](https://img.shields.io/badge/Database-Supabase-3ECF8E)](supabase/)

> **Project status:** hackathon prototype under development. Features below describe the existing source code, not a certification of production readiness. This is a standalone repository originating from [tharunn08/Genxcoders](https://github.com/tharunn08/Genxcoders). Original team contributions are credited through the original repository and Git history. Original project software is available under the MIT License with team approval; third-party materials and retail data are excluded.

## What it does

| Capability | Purpose |
| --- | --- |
| Inventory intelligence | Monitor stock, days of cover, stockout risk and overstock |
| Demand forecasting | Estimate demand and explain forecast factors and limitations |
| Replenishment | Calculate reorder points, safety stock and suggested quantities |
| Store ordering | Browse the catalogue and track purchase requests |
| Warehouse workflow | Track acceptance, picking, packing, shipping and delivery |
| Data import and export | Map spreadsheet columns, validate rows and export Excel reports |
| Administration | Manage roles, stores, suppliers, branding and audit records |

Forecasts based on aggregated rather than SKU-level sales are estimates. Validate results before using them for actual purchasing decisions.

## Architecture

```mermaid
flowchart LR
  U[Retail users] --> F[React / Vite frontend]
  F --> A[FastAPI backend]
  F --> S[Supabase Auth]
  A --> S
  A --> D[(Postgres)]
  A --> B[Supabase Storage]
  A --> E[Optional SMTP]
```

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS and Recharts.
- **Backend:** Python 3.12, FastAPI, pandas, NumPy and openpyxl.
- **Database and identity:** Supabase, PostgreSQL, authentication and row-level security.
- **Deployment configuration:** Netlify and Render configuration files are included; live deployment availability is not guaranteed.

## Local development

Use a separate development database and synthetic data only. Do not connect a contributor environment to a live retail store or upload customer, employee, supplier or confidential business information.

### 1. Prerequisites

Install Git, Python 3.12, a Node.js LTS version compatible with Vite 6, npm and a development Supabase project.

```bash
git clone https://github.com/Tharun5652/Genxcoders.git
cd Genxcoders
```

### 2. Database

In your own development Supabase project's SQL editor, review and apply the SQL migrations in [supabase/migrations](supabase/migrations/) in numerical order (0001 through 0006). Follow [SUPABASE_SETUP.md](SUPABASE_SETUP.md) for authentication and storage configuration. Do not apply migrations to an existing production database without review and backups.

### 3. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Windows PowerShell: activate with `.\.venv\Scripts\Activate.ps1` and copy with `Copy-Item .env.example .env`.

Configure your own development Supabase URL, anon key, service-role key and compatible JWT settings in the local `backend/.env`. Never share the service-role key or JWT secret. Start the server:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Health: http://127.0.0.1:8000/health
- API documentation: http://127.0.0.1:8000/docs

### 4. Frontend

In another terminal, from the repository root:

```bash
cd frontend
npm ci
cp .env.example .env
npm run dev
```

On Windows use `Copy-Item .env.example .env` instead of `cp`. Set the local `VITE_API_URL=http://127.0.0.1:8000/api` and your development project's public Supabase URL and anon key in `frontend/.env` before starting Vite. Restart Vite after changing environment values.

Open http://localhost:5173. For local administrator setup, review [SUPER_ADMIN_SETUP.md](SUPER_ADMIN_SETUP.md). Never publish administrator credentials or create publicly shared privileged accounts.

## Verification

[![Repository checks](https://github.com/Tharun5652/Genxcoders/actions/workflows/checks.yml/badge.svg)](https://github.com/Tharun5652/Genxcoders/actions/workflows/checks.yml)

GitHub Actions runs isolated inventory regression tests and the frontend build on pushes and pull requests. Check the workflow results for actual status.

```bash
# From frontend/
npm run build

# From backend/ with the virtual environment active
python -m unittest discover -s tests -v
python -m compileall -q app scripts tests
```

These are build and syntax checks, not a substitute for integration tests. See [CONTRIBUTING.md](CONTRIBUTING.md) for manual verification. No automated test results are claimed here.

## Documentation

| Guide | Topic |
| --- | --- |
| [SETUP_WINDOWS.md](SETUP_WINDOWS.md) | Windows setup and troubleshooting |
| [SUPABASE_SETUP.md](SUPABASE_SETUP.md) | Database, authentication and storage |
| [SUPER_ADMIN_SETUP.md](SUPER_ADMIN_SETUP.md) | Administrator bootstrap |
| [IMPORT_EXPORT_GUIDE.md](IMPORT_EXPORT_GUIDE.md) | Spreadsheet workflows |
| [EMAIL_SETUP.md](EMAIL_SETUP.md) | Optional notifications |
| [ROOT_CAUSE.md](ROOT_CAUSE.md) | Previous login troubleshooting |
| [PERFORMANCE_IMPROVEMENTS.md](PERFORMANCE_IMPROVEMENTS.md) | Previous performance work |
| [ROADMAP.md](ROADMAP.md) | Proposed maintenance priorities |
| [SECURITY.md](SECURITY.md) | Credential and data-handling guidance |

Older guides may refer to earlier migration versions or real data. Use the current migration directory and the safety guidance here instead.

## Data and security

The existing `data/` directory is described by its source manifest as containing records derived from real retail files. Do not download, redistribute or import those files without explicit permission from their data owner. Maintainers should review publication rights and replace real records with synthetic fixtures before encouraging public adoption.

Earlier project documentation also records a possible exposure of Supabase credentials in a prior ZIP. If not already done, rotate the affected credentials through the project owner, update authorized deployments and review access logs. No rotation or full secret audit is implied by these documentation changes.

## Contributing and license

Please read [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). Maintenance priorities are in [ROADMAP.md](ROADMAP.md). Original project software and associated documentation are licensed under the [MIT License](LICENSE). Retail datasets and third-party materials are excluded; see the [licensing scope and data notice](data/LICENSE-NOTICE.md). Third-party dependencies retain their own licenses.

Built by the Genxcoders team. See the [upstream repository](https://github.com/tharunn08/Genxcoders) and [commit history](https://github.com/Tharun5652/Genxcoders/commits/main/) for attribution.
