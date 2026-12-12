# System Architecture

BrandCourt is a pre-publication brand compliance and approval gateway built with **React 19 + TypeScript** (frontend), **FastAPI + async SQLAlchemy** (backend), and **PostgreSQL 16 + pgvector** (SQLite locally/in tests).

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

## Three-Layer Verification Pipeline

1. **Layer 1 (Deterministic Rules)**: Regex, keyword, and threshold checks against confirmed brand rules and starter India policy-pack patterns (`IN-1`..`IN-6`).
2. **Layer 2 (Claim Court)**: Numbers, units, and dates are compared in code first (`backend/app/services/claim_policy.py`), so `28 days` matches `4 weeks` and `7 days` contradicts `4 weeks` without calling an LLM. When model-assisted mode is enabled, the model must quote the stored fact and the server verifies the quote exists.
3. **Layer 3 (Advisory Tone)**: Non-blocking style/tone suggestions (`severity=advisory`).

## Core Governance & Security Guarantees

- **No Source, No Error Flag** (`backend/app/services/source_guard.py`): Any error-level verdict (`unsupported`, `contradicted`, `outdated`) without a cited approved fact, active rule, policy-pack code, or term list is downgraded to `needs_human_review` (still blocks approval, never a silent pass).
- **Durable Job Queue**: Background review jobs use database leases, heartbeats, and retries so restarts do not lose work.
- **RBAC & Approval Gate**: Creators draft and submit; Reviewers inspect evidence, resolve, or override non-India-pack findings; Managers/Admins approve and lock revisions (server returns `409` if any blocking finding is unresolved).
- **Session & Demo Safety**: Refresh tokens live in `HttpOnly` cookies with `X-BrandCourt-CSRF` header checks; access tokens stay in memory in production builds. Shared demo workspaces block destructive admin/external actions (`backend/app/api/demo_guard.py`).
