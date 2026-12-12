# Instructions for AI coding agents working on BrandCourt

Read `README.md`, `docs/PHASE_0_1_2_CHANGES.md`, `docs/PHASE_3_4_CHANGES.md` and `docs/FREE_DEPLOY.md` first.

## Project in one paragraph
BrandCourt checks marketing posts before publishing. Backend: FastAPI + async SQLAlchemy + Alembic (`backend/`). Frontend:
React 19 + TypeScript + Vite (`frontend/`). Database: SQLite locally and in tests, PostgreSQL 16 + pgvector in production (Neon).
Deployment target: Vercel (frontend, proxies `/api`), Render free (API + in-process worker), Neon free (database). Zero budget.

## Hard rules
1. **Never weaken, skip or delete a test to make it pass.** If a test is wrong because behaviour changed on purpose, update the
   expectation and say why in your report. Intentional changes are listed in `docs/PHASE_0_1_2_CHANGES.md` ("Behaviour changes").
2. **"No source, no error flag"** must keep holding: an error verdict (unsupported, contradicted, outdated) needs a cited source,
   otherwise it becomes `needs_human_review` (`backend/app/services/source_guard.py`). Do not bypass it.
3. Never commit secrets, `.env` files, databases or uploads. Never print real secrets in logs or reports.
4. The shared demo workspace (`settings.is_demo`) must stay safe: admin actions that affect other visitors or reach outside the
   app stay blocked there (`backend/app/api/demo_guard.py`).
5. Do not invent numbers. Any metric you put in docs must come from a command you ran; quote the command.
6. Keep changes small and focused. Run the relevant tests after each change and report what you ran and what failed.
7. Do not create accounts, spend money, or enter payment details. When a step needs the user to log in to Neon, Render or
   Vercel, stop and ask them, and tell them exactly what to click or paste.

## Commands
```bash
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
pytest -q
cd ../frontend && npm ci && npm run lint && npm test -- --run && npm run build
npx playwright install --with-deps chromium && npx playwright test
cd ../backend && python -m scripts.smoke_test http://localhost:8000/api
```

## Style
Match the surrounding code. Backend: type hints, small functions, no new dependencies without a reason. Frontend: TypeScript strict,
accessible markup (labels, roles, keyboard), existing CSS variables from `frontend/src/styles.css` and `frontend/src/styles/phase4.css`.
