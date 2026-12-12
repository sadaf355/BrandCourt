# BrandCourt: case study

*One page for a portfolio. Replace anything in [brackets] with numbers you have actually measured, and delete this line.*

## The problem
Small brands publish posts fast. A wrong number, an expired offer, a "cures acne" claim or a missing "#ad" can cost money and trust.
Existing checkers either miss real problems or flag everything and give no proof, so people stop trusting them.

## The idea
Check a post **before** it goes live and show the proof behind every flag: the exact rule or approved fact, its version and its
validity dates. Suggest a small fix. Send only the risky items to a human. Never let the tool approve on its own.

## What I built (AI and backend lead)
- A three-layer pipeline: deterministic rules, an evidence layer ("claim court") and an advisory tone layer.
- The rule "no source, no error flag", enforced in code and tested.
- Numbers, units and dates compared in code before any model is involved; a model must quote the stored fact and the server verifies the quote.
- A database-backed job queue (leases, heartbeats, retries) that survives restarts on free hosting.
- Guideline Health (conflicting and vague rules), a Precedent Ledger and fix verification.
- Roles, an append-only audit log, a server-side approval gate, JSON and PDF reports, and a small public API with signed webhooks.

## Results
- Tests: [N backend tests, N frontend tests, N browser tests] passing in CI on [commit].
- Accessibility: [0] axe-core violations on [22] routes in light and dark themes.
- Held-out accuracy on [N] posts nobody tuned on: precision [X], recall [Y]. The 52-post tuning set is reported separately as a regression check.
- Latency: median [X] s for a text review on the deployed demo.

## What I would do differently / limits
- Hindi, Marathi and Hinglish support is rule patterns, not a trained model, and masking is weak there.
- Model-assisted paths were measured on a laptop, not on the free live demo.
- The live demo is a shared fictional workspace with admin actions that affect other visitors turned off.

## What I learned
[Two or three honest sentences: one technical lesson, one about testing or evaluation, one about working in a team of three.]
