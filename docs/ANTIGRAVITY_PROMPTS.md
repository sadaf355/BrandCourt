# Prompts for Antigravity (or any coding agent)

Paste these **one at a time, in order**. Do not start the next prompt until the current one reports "done when" is met.
Each prompt is self-contained. Between prompts, commit the work (`git add -A && git commit`) so you can roll back.

The agent can only do what its environment allows. Where a prompt needs you to log in to Neon, Render or Vercel, the agent
should stop and tell you exactly what to do. Never give it payment details.

---

## Prompt 0: orientation (read-only)

```
You are working on the BrandCourt repository (this folder). Do NOT change any files yet.

1. Read AGENTS.md, README.md, docs/PHASE_0_1_2_CHANGES.md, docs/PHASE_3_4_CHANGES.md and docs/FREE_DEPLOY.md.
2. Summarise in 15 lines: what the project does, the backend and frontend structure, how tests are run, and how it will be deployed.
3. List the tools you can use here (shell, browser, network access) and which of these are missing: Python 3.12, Node 20+, Docker,
   a PostgreSQL 16 with pgvector, Tesseract, Ollama.
4. Tell me which of the following prompts you will not be able to complete fully in this environment, and why.
Report only. No edits.
```
**Done when:** you have the summary and know what the agent cannot do.

---

## Prompt 1: backend tests, run and fix

```
Goal: make the backend test suite pass without weakening any test.

Setup: cd backend; create a virtualenv; pip install -r requirements-dev.txt.
Run: pytest -q -x --maxfail=5, then the full pytest -q.

Context you need: much of the code in this repo was written WITHOUT being run. Expect some failures. Likely places:
- Tests that expected verdict "unsupported" for a claim with no cited fact or policy hit. It is now "needs_human_review" on purpose
  (backend/app/services/source_guard.py). Update such expectations and explain why. Never remove the guard.
- tests/test_migrations_clean.py: head revision is now 0009_team_api_webhooks.
- New tests: test_source_guard.py, test_phase2_services.py, test_cookie_auth_and_headers.py, test_team_and_integrations.py, test_demo_guard.py.
  They were written against the fixtures in tests/conftest.py (api_client, auth_headers, workspace_users, test_database). If a failure is
  a wrong assumption in the new test (for example a response field name), fix the test. If it reveals a real bug in the app code, fix the app.
- Settings validation in app/core/config.py (new cookie, email, embedding and storage rules) and tests that build Settings(...).
- Import errors or circular imports from the new modules: app/api/team.py, app/api/integrations.py, app/api/demo_guard.py,
  app/services/webhooks.py, app/services/email.py, app/services/content_factory.py.

Rules: follow AGENTS.md. For each failure, state the root cause, the fix, and whether it was a test bug or an app bug.
Skip only tests that truly need an unavailable system program (Tesseract, local Postgres) and say which.

Done when: pytest -q passes (skips only for missing system programs). Report: command, pass/fail/skip counts, a table of every fix
(file, cause, test bug or app bug), and anything you were unsure about.
```

---

## Prompt 2: PostgreSQL migration check with pgvector

```
Goal: prove the Alembic migrations (0001 to 0009) work on a clean PostgreSQL 16 with pgvector, which is what Neon runs.

Use Docker if available: docker run --rm -e POSTGRES_PASSWORD=pw -p 5433:5432 pgvector/pgvector:pg16.
Then from backend/: set DATABASE_URL=postgresql+asyncpg://postgres:pw@localhost:5433/postgres and run alembic upgrade head.
Next run the PostgreSQL-only tests (tests/test_migrations_clean.py contains them; find how they pick up the database URL).
Also check: alembic downgrade base, then upgrade head again.

Also test the URL handling for Neon-style connection strings. Neon gives strings like
postgresql://user:pass@ep-xxx.region.aws.neon.tech/dbname?sslmode=require&channel_binding=require
Check app/core/config.py (and wherever the URL is normalised) turns this into something asyncpg accepts, including ssl, and that
the sslmode and channel_binding query parameters do not crash asyncpg. Write a unit test with a fake Neon URL and fix the code if needed.

Rules: follow AGENTS.md. If Docker is unavailable, say so, do the URL test only, and give me the exact commands to run the rest.
Done when: migrations apply, downgrade and re-upgrade cleanly, PostgreSQL tests pass, and the Neon URL test passes.
Report the commands and results.
```

---

## Prompt 3: frontend lint, types, unit tests, build

```
Goal: the frontend installs, lints, type-checks, tests and builds cleanly.

cd frontend; npm ci; npm run lint; npm test -- --run; npm run build (this also type-checks).

Context: these files were written without a real TypeScript or ESLint run, so expect type and lint errors:
src/lib/api.ts (in-memory token, cookie refresh, restoreSession), src/lib/teamApi.ts, src/lib/hotkeys.ts, src/App.tsx,
src/pages/PublicAuthPages.tsx, src/pages/LegalPages.tsx, src/pages/AuthPage.tsx, src/pages/DashboardPage.tsx,
src/components/common/StatusBanners.tsx, src/features/settings/components/MemberManagementPage.tsx,
src/features/settings/components/ApiAccessPage.tsx, src/features/onboarding/OnboardingChecklist.tsx,
src/features/reviews/components/CommentsPanel.tsx, src/features/reviews/components/ImportDocumentCard.tsx,
src/features/reviews/components/NewReviewPage.tsx, src/features/approvals/components/ReviewerQueuePage.tsx,
src/components/layout/AppShell.tsx.
Pay attention to: unused imports, react-hooks lint rules, missing types (for example the Role type and Comment fields), and the
Tailwind-style utility classes that some older components use (check they still render).

Also write Vitest unit tests for the new logic that can be tested without a browser:
- src/lib/api.ts: access token kept in memory; 401 triggers one refresh then retries once; refresh is shared when several calls fail together;
  no refresh attempt without the session hint; setToken(null) clears the hint.
- src/lib/hotkeys.ts: J/K move focus, ignored inside inputs.

Rules: follow AGENTS.md; do not disable lint rules globally or add // @ts-ignore unless unavoidable (then explain).
Done when: lint has 0 errors, all Vitest tests pass, npm run build succeeds. Report counts and every fix.
```

---

## Prompt 4: end-to-end tests in a real browser

```
Goal: Playwright suite passes, including the new specs.

cd frontend; npx playwright install --with-deps chromium; look at playwright.config.ts to see how it starts the backend and frontend
(it uses a fresh database); run npx playwright test.

New specs to include: e2e/phase3-public-pages.spec.ts. e2e/visual.spec.ts is skipped unless VISUAL=1 (leave it skipped for now).
Existing specs (accessibility, blocked-approval, glowserum-flow, keyboard-nav, stranger journey, theme toggle) must still pass.
In development builds the access token is also kept in localStorage so the suite can sign in; production builds keep it in memory only.

Then add Playwright tests for:
1. Demo login as admin, open Team, and confirm that sending an invitation shows the "shared demo" message instead of succeeding.
2. Demo login, reload the page, confirm you are still signed in (session restored from the cookie) in a production-style build:
   run `npm run build` and serve it with `npx vite preview`, with the API on localhost. Note any cookie problem across ports.
3. Reviewer queue: press J and K and confirm focus moves between rows.

Rules: follow AGENTS.md. For flaky tests find the cause (do not just add sleeps).
Done when: all specs pass twice in a row. Report pass counts, fixes, and screenshots of any failure you could not fix.
```

---

## Prompt 5: run the whole stack locally and smoke test it

```
Goal: verify the full app locally the way it will run in production.

1. Start backend and frontend with docker compose (see docker-compose.yml and README), or without Docker: run uvicorn in backend/ and
   npm run dev in frontend/.
2. Run: cd backend && python -m scripts.smoke_test http://localhost:8000/api and fix real failures. Some checks assert production
   settings (refresh token not in the JSON body). For a local run, set EXPOSE_REFRESH_TOKEN_IN_BODY=false in the environment, then rerun.
3. Open the app in a browser and walk through this checklist, noting anything broken, ugly or confusing:
   a. Landing page loads; the 3D shield works; no console errors.
   b. Login > Demo > pick each role (admin, creator, reviewer, manager). The shared-demo banner is visible.
   c. As creator: new review with the text "GlowSerum is India's #1 serum and cures acne in 7 days!", run the check, open findings,
      see evidence, accept a suggested fix, re-check.
   d. Import a small .txt file from the new review page.
   e. As reviewer: open the queue, use J/K, override a finding with a reason.
   f. As manager: approval is blocked while a blocking finding is open; approve after it is resolved; download the PDF report.
   g. As admin: Team and API & Data pages show; inviting and creating keys is blocked in the demo with a clear message.
   h. Register a brand-new workspace (not the demo): confirm the onboarding checklist shows, invite a teammate (copy the link, open it
      in a private window, accept it), create an API key, call POST /api/v1/check with it, add a webhook to http://localhost:9999 and
      check the delivery log, run Forgot password (the link is logged by the console email provider).
4. Fix bugs you find, add a test for each, keep fixes small.

Rules: follow AGENTS.md. Done when: smoke test passes and the checklist is complete. Report a table of findings (what, severity, fixed or not).
```

---

## Prompt 6: security and headers check

```
Goal: verify the security behaviours work in a real browser, not just in tests.

1. Build the frontend and serve it from the nginx container defined in frontend/Dockerfile and frontend/nginx.conf (it sets a
   Content-Security-Policy). Open the landing page, login page and a demo session. Check the browser console for CSP violations
   (fonts, the 3D scene, images, API calls to http://localhost:8000). Fix by adjusting the CSP in nginx.conf AND vercel.json
   consistently, as narrowly as possible. Do not use 'unsafe-eval'.
2. Verify the cookie behaviour: after login, the refresh token cookie is HttpOnly and not readable via document.cookie; the access token
   is not in localStorage in a production build; reloading keeps you signed in; Sign out clears the cookie (server logout) and a copy
   of the old cookie can no longer refresh.
3. Verify CSRF: a cross-site form post to /api/auth/refresh without the X-BrandCourt-CSRF header is rejected.
4. Verify rate limits: set IP_WRITE_LIMIT_PER_MINUTE=20 and IP_AUTH_LIMIT_PER_MINUTE=5, hit login 10 times, confirm HTTP 429 with Retry-After.
5. Verify webhooks cannot reach private addresses: try to create webhooks for http://169.254.169.254, https://10.0.0.1, https://localhost
   in a non-demo workspace in production mode (APP_ENV=production) and confirm they are rejected.
6. Run pip-audit -r backend/requirements.txt and npm audit --audit-level=high in frontend. List findings; fix only safe upgrades
   and tell me about the rest.

Rules: follow AGENTS.md. Done when: no CSP violations, items 2 to 5 behave as described, audits reviewed. Report evidence for each item.
```

---

## Prompt 7: free-tier fitness (memory and speed)

```
Goal: check the app will fit on Render's free tier (small RAM, sleeping service).

1. Run the backend in Docker with a memory limit of 512 MB: docker run -m 512m ... (use the backend/Dockerfile image and the
   production-like env from render.free.yaml, with a local PostgreSQL). Run backend/scripts/smoke_test.py, then submit 10 text reviews
   and 5 image reviews (use the sample images under data/ or generate PNGs with a poster-like layout) and watch memory (docker stats).
2. If the container is OOM-killed or memory exceeds about 400 MB, find the cause (for example OpenCV or Tesseract imports at module level,
   the in-process worker, many open sessions) and reduce it: lazy-load heavy libraries, cap image dimensions, serialise image jobs.
   Do not remove features. If image analysis cannot fit, add a setting (IMAGE_CHECKS_ENABLED) that turns image checks into
   "needs human review" with a clear message, default on, and document it.
3. Measure cold start: time from container start to /api/health returning 200 with RUN_MIGRATIONS_ON_START=true on an empty database.
   If above 60 seconds, find out why (migrations, demo seeding) and make demo seeding start in the background so health is up first.
4. Confirm the demo auto-reset: set DEMO_RESET_INTERVAL_HOURS=0.01, edit the demo (add a rule), wait, and confirm the edit disappears
   and the demo still works for the next login.

Rules: follow AGENTS.md. Report: peak memory for text and image reviews, cold-start time, what you changed, and the new tests.
Done when: the app runs within 512 MB for the sample load, or the fallback is in place and documented.
```

---

## Prompt 8: Neon, Render and Vercel deployment (you must log in)

```
Goal: deploy for free: Neon (database), Render free (API), Vercel (frontend), following docs/FREE_DEPLOY.md exactly.

You cannot create accounts or paste secrets for me. For each step below, STOP and tell me exactly what to click or paste, wait until I
say it is done, then continue with the verification yourself.

Step 1 Neon: ask me to create a project (Postgres 16) and give you the DIRECT (non-pooled) connection string through a secure channel.
   Do not write it into any file in the repo. Keep it only in the Render dashboard.
Step 2 Render: ask me to create a Blueprint from this repo using render.free.yaml, and to set DATABASE_URL, CORS_ORIGINS and
   APP_PUBLIC_URL (my Vercel URL, which I will choose first). When deploy finishes, check the logs for migration success and
   "Demo workspace is staged". Call GET https://<service>.onrender.com/api/health and /api/health/ready.
Step 3 Vercel: ask me to import the repo with VITE_API_BASE_URL=/api and VITE_USE_MOCK=false. Then edit vercel.json so the first
   rewrite points to my real Render URL, commit and push, and wait for the deploy.
Step 4: run python -m scripts.smoke_test https://<my-site>.vercel.app/api . Fix every failure at the root cause.
Step 5: open the site in a private window and re-run the checklist from the local-run prompt (landing, demo login for each role,
   a risky post end to end, reload keeps you signed in, sign out). Check the browser console for CSP errors.
Step 6: help me add an UptimeRobot (or similar) monitor for https://<my-site>.vercel.app/api/health every 5 minutes, and test:
   wait 20 minutes with no traffic, then open the site and confirm the "server is waking up" notice appears and the app recovers.
Step 7: write the final live URL into README.md (Portfolio snapshot > Try it) and docs/FREE_DEPLOY.md (a "Last verified" date and result).

Rules: follow AGENTS.md. Done when: the smoke test passes against the Vercel URL and the cold-start recovery works. Report the URLs, timings and any problems.
```

---

## Prompt 9: evidence (held-out evaluation)

```
Goal: replace "built" claims with measured numbers. Read docs/HOLDOUT_EVALUATION.md first.

I will provide data/holdout/holdout.jsonl: 100+ posts written by someone who has NOT seen the rules and labelled by someone else.
If that file is missing, STOP and ask me for it. Do not invent posts or labels.

1. Write backend/scripts/import_holdout.py that creates each holdout post in a dedicated evaluation workspace through the API
   (title must match the file's title field, as scripts/evaluate_api.py expects) and prints the IDs.
2. Run python -m scripts.freeze_rules freeze and commit data/holdout/FREEZE.json BEFORE scoring. After that do not edit any rule file.
3. Run scripts.evaluate_api with --variant code_rules_only and --gold data/holdout/holdout.jsonl, then scripts.score_eval.
   Run scripts.freeze_rules verify. If a model is available (Ollama with llama3.2:3b and nomic-embed-text, or a hosted OpenAI-compatible
   endpoint configured through the EMBEDDING_* and model settings), also run retrieval_and_nli and full_pipeline.
4. Also run the 52-post set again and report the two source measures (strict and grounded) and the Needs-human-review count and share.
5. Run backend/scripts/ocr_check.py on 10 to 20 real posters if I provide them (with data/ocr_samples/expected.json).
6. Update docs/EVALUATION.md with: the exact commands, dataset size and hash, precision/recall/F1 per label and per language, the
   Needs-human-review share, latency, and a plain "limits" paragraph. Include bad numbers. Replace the old "12 of 19" statement.
7. Fill the bracketed numbers in docs/CASE_STUDY.md and docs/RESUME_AND_INTERVIEW.md ONLY from these measured results.

Rules: follow AGENTS.md. Done when: docs contain measured numbers with commands, and the freeze verifies. Report the headline numbers and surprises.
```

---

## Prompt 10: portfolio polish

```
Goal: make the repo and live demo impressive to a recruiter in two minutes.

1. Capture screenshots with Playwright (see frontend/e2e/screenshot-capture.spec.ts) against the live demo or local build: landing,
   a risky post with findings and evidence, the suggested fix with the intent-preserved result, the blocked approval, the reviewer
   queue, Guideline Health, the dashboard with the onboarding checklist, dark mode. Save to docs/images/ (compress them; keep each under
   300 KB). Reference 3 to 4 of them in the README under Portfolio snapshot.
2. Record a 60-90 second GIF or MP4 of the main flow (demo login, risky post, evidence, fix, blocked approval). Put it in docs/images/
   and link it at the top of the README. If you cannot record video, give me a shot list and a script instead.
3. Check README.md: every claim must be true today. Remove or soften anything not verified. Make sure the badges work, the live URL
   is filled in, the Mermaid diagram renders, and every link in the docs table resolves.
4. Run Lighthouse (mobile) on the landing page and the login page. If performance is below 70 because of the 3D scene, lazy-load
   it, reduce its geometry, and respect prefers-reduced-motion. Report before/after scores.
5. Run the visual regression spec once to create baselines: VISUAL=1 npx playwright test e2e/visual.spec.ts --update-snapshots,
   then run it again without --update-snapshots to confirm it is stable. Commit the baselines.
6. Add a GitHub repository description and topics (list the exact text for me to paste), and a social preview image (1280x640) in docs/images/.

Rules: follow AGENTS.md. Done when: README reads well top to bottom, assets are committed, Lighthouse numbers are reported.
```

---

## Prompt 11: final audit and release

```
Goal: a last, skeptical pass before I share the link.

1. Secrets: search the working tree and the git history for secrets (API keys, passwords, connection strings, .env files, databases).
   Use gitleaks or trufflehog if available, otherwise git log -p with grep patterns. Report findings. If anything real was committed,
   tell me to rotate it and show how to purge history safely. Do not rewrite history yourself.
2. Repo hygiene: no *.db, uploads, node_modules, __pycache__ or build output tracked. .gitignore complete. LICENSE, SECURITY.md,
   CONTRIBUTING.md present. No TODO/FIXME that points to unfinished user-visible features.
3. Run everything once more from a clean clone in a temp folder: backend pytest, frontend lint, tests, build, Playwright.
   CI on GitHub must be green on the final commit; show the run URL or status.
4. Live checks: run the smoke test against the live URL. Confirm the shared demo cannot be vandalised: as a demo admin try to deactivate
   a member, change a role, create an API key, create a webhook, invite someone; all must be blocked.
5. Documentation truth check: compare README.md, docs/EVALUATION.md, docs/CASE_STUDY.md and docs/RESUME_AND_INTERVIEW.md with reality.
   List every number or claim that is not backed by a command you ran, and fix or remove it.
6. Tag the release: git tag v1.0-portfolio and write release notes (what it is, how to try it, known limits).

Rules: follow AGENTS.md. Done when: the report shows green CI, a passing live smoke test, no secrets, and no unverified claims.
```

---

## After the prompts

Fill the brackets in `docs/CASE_STUDY.md` and `docs/RESUME_AND_INTERVIEW.md` yourself where you want your own wording, and rehearse
the six explanations in `docs/RESUME_AND_INTERVIEW.md`. Be ready to say which parts AI helped with and to explain how each works.
