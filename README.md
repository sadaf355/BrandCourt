# BrandCourt

[![CI](https://github.com/sadaf355/BrandCourt/actions/workflows/ci.yml/badge.svg)](https://github.com/sadaf355/BrandCourt/actions)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React 19](https://img.shields.io/badge/Frontend-React%2019-61DAFB.svg?logo=react&logoColor=black)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6.svg?logo=typescript&logoColor=white)](https://www.typescriptlang.org)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB.svg?logo=python&logoColor=white)](https://www.python.org)

**Evidence-led brand content governance and pre-publication approval gateway.**

BrandCourt checks marketing copy and creatives before publication. It flags risky claims, cites the exact brand rule, policy-pack code, or dated clinical fact behind each flag, suggests verified rewrites, and enforces a server-side approval gate so managers cannot sign off while blocking issues remain unresolved.

---

## Architecture

```mermaid
flowchart LR
  U[Creator] --> W[React App on Vercel]
  W -->|/api proxy, SameSite cookies| A[FastAPI on Render]
  A --> D[(Neon Postgres + pgvector)]
  A --> Q[Lease-Locked Job Queue]
  Q --> L1[Layer 1: Deterministic Rules]
  Q --> L2[Layer 2: Claim Court\nCode-First Fact & Unit Checks]
  Q --> L3[Layer 3: Advisory Tone]
  L1 & L2 & L3 --> G[Source Guard: No Source, No Error Flag]
  G --> F[Findings with Evidence & Fix]
  F --> R[Reviewer & Manager Approval Gate]
```

### Key Design Decisions
- **No source, no error flag** (`backend/app/services/source_guard.py`): Any error-level verdict (`unsupported`, `contradicted`, `outdated`) without a cited fact, active rule, policy-pack code, or term list becomes `needs_human_review` (still blocks approval, never a silent pass).
- **Code-first claim comparison** (`backend/app/services/claim_policy.py`): Numbers, units, and validity dates are compared deterministically (`28 days` matches `4 weeks`; `7 days` contradicts `4 weeks`) before any model is consulted.
- **Server-enforced approval gate**: Creators submit drafts; Reviewers inspect evidence and resolve/override; Managers approve and lock revisions. `POST /api/content/{id}/workflow` returns `409` if any blocking finding is unresolved.
- **Durable in-process job queue**: Database leases, heartbeats, and retries survive restarts on free-tier hosting.
- **Demo workspace safety**: One-click **Demo** login on `/login` signs into the fictional *GlowSerum* workspace; admin actions that affect other visitors or external URLs are blocked server-side (`backend/app/api/demo_guard.py`).

---

## Quick Start (Local)

### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
JOB_WORKER_ENABLED=true uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173`, click **Login**, and press **Demo** to explore with pre-seeded *GlowSerum* drafts and role switching (`Creator`, `Reviewer`, `Manager`, `Admin`).

### Docker Compose
```bash
docker compose up --build
```
Starts PostgreSQL 16 + pgvector, the FastAPI API + worker (`:8000`), fact-expiry scheduler, and the Nginx-served React frontend (`:8080`).

---

## Testing & Verification

| Suite | Command | Verified Result |
|---|---|---|
| **Backend unit & integration** | `cd backend && pytest -q` | `230 passed, 10 skipped` |
| **Frontend lint** | `cd frontend && npm run lint` | `0 errors` (2 hook-export warnings) |
| **Frontend unit tests** | `cd frontend && npm test -- --run` | `7 files, 25 passed` |
| **Frontend production build** | `cd frontend && npm run build` | `tsc -b && vite build` succeeded |
| **Playwright E2E + Axe a11y** | `cd frontend && npx playwright test` | `43 passed` (2 consecutive runs, 0 Axe violations) |
| **Live API smoke test** | `cd backend && python -m scripts.smoke_test http://127.0.0.1:8000/api` | `17 passed, 0 failed` |

---

## Documentation

- [Architecture](docs/ARCHITECTURE.md) — Three-layer pipeline, source guard, job queue, RBAC, and security model.
- [API & Integrations](docs/API.md) — Core endpoints, `POST /api/v1/check` API key flow, and HMAC-SHA256 webhook verification.
- [Deployment Guide](docs/DEPLOYMENT.md) — Zero-cost setup on Neon + Render free + Vercel, environment variables, and troubleshooting.
- [Evaluation & Limits](docs/EVALUATION.md) — 52-post regression check, source-grounding metrics, and known limits.
- [Security Policy](SECURITY.md) — Vulnerability reporting and security architecture.
