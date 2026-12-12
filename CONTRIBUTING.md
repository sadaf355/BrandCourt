# Contributing

## Setup

```bash
cd backend && python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q

cd ../frontend && npm ci && npm run lint && npm test -- --run && npm run build
```

## Rules of the road

- Create a branch, open a pull request into `main`, and wait for the CI jobs to pass.
- Add or update a test with every behaviour change. Never weaken a test to make it pass.
- "No source, no error flag": an error-level finding must cite an approved fact, active rule, policy-pack
  code or workspace term list. See `backend/app/services/source_guard.py`.
- Do not tune rules on the held-out evaluation set (see `docs/HOLDOUT_EVALUATION.md`).
- Never commit `.env` files, databases or uploaded files. `.gitignore` already covers the common cases.
- Keep fictional data fictional: no real brand, person or customer data in fixtures.
