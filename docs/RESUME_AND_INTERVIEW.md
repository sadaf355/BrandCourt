# Resume bullets and interview preparation

Fill the brackets only with numbers you measured. Delete bullets you cannot defend.

## Resume bullets (pick 3)
- Built **BrandCourt**, a pre-publish brand-governance platform (FastAPI, React/TypeScript, PostgreSQL + pgvector) that flags risky claims with cited evidence and routes only high-risk items to human review.
- Designed a **"no source, no error flag"** pipeline with deterministic number/date comparison and a forced-quote model check, reaching [X]% precision and [Y]% recall on [N] held-out posts.
- Implemented a **database-backed job queue** (leases, heartbeats, retries) so reviews survive restarts on free hosting; [N] automated tests and a green CI pipeline.
- Hardened the app for deployment: HttpOnly-cookie sessions with CSRF protection, Content-Security-Policy, per-IP rate limits, an SSRF-safe webhook sender and a self-resetting public demo.
- Led AI and backend work in a team of three; shipped to Vercel, Render and Neon at zero cost.

## Be honest about AI help
Your report says AI tools helped write code, tests and documents. Say so, then show you own it: you can explain the design, you ran the tests,
you found and fixed bugs. If you cannot explain a part, learn it before the interview or leave it off your resume.

## Explain these in your own words (60 seconds each)
1. **Forced-quote check.** A model may only confirm a claim by returning a fact ID and an exact quote; the server accepts it only if the quote is really inside the stored fact. Why: it stops a model from inventing a reason.
2. **Source guard.** Why an error flag without a citation becomes "needs human review" instead of being shown or dropped, and the trade-off (more review items).
3. **Job queue with leases.** How a worker claims a job, heartbeats while running, and how an expired lease lets another worker retry. Why not just run it in the request.
4. **Cookies and CSRF.** Why the refresh token is HttpOnly, why the access token lives only in memory, why the cookie refresh needs a custom header, and why the Vercel `/api` proxy makes the cookie same-site.
5. **SSRF in webhooks.** Why an outbound URL must resolve to a public address, why redirects are not followed, and why it is checked again at send time.
6. **Evaluation honesty.** Why 52 tuned posts are a regression check, not accuracy, and how the held-out set and rule freeze fix that.

## Questions to expect
- What would break first with 100 real users? (free-tier sleep, in-process worker, in-memory rate limiter, plain-text webhook secrets)
- How do you know it works? (tests, CI, held-out numbers, smoke test)
- What is the weakest part? (Hindi/Hinglish rules and masking; model paths not live)
- Why not just ask an LLM to check the post? (no proof, no repeatability, no audit trail)
