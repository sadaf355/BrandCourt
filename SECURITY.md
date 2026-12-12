# Security policy

BrandCourt is a decision-support tool for brand governance. Its findings are not legal advice.

## Reporting a vulnerability

Please do not open a public issue for a security problem. Email the team lead (see the contact in
`docs/ROUND_3_REPORT.md`) with:

- what you found and where,
- steps to reproduce,
- the impact you expect.

We aim to acknowledge reports within 3 working days.

## What is in scope

The API, the web app, the deployment configuration and the documented data flows.

## Built-in protections

- Argon2 password hashing, short-lived access tokens, rotating refresh tokens with reuse detection.
- The refresh token is an HttpOnly cookie. Cookie-based refresh and logout require a custom CSRF header.
- Role checks on every route and workspace isolation on every query.
- Personal data and secret terms are masked before any model call; if masking fails, no model call is made.
- Uploads are checked by content and size, and images are re-encoded.
- Production mode refuses to start with a weak secret, a non-Postgres database, local file storage or a localhost origin.
- Content-Security-Policy and standard security headers on the web app and API; API docs are off in production.

## Supported versions

Only the latest commit on `main` receives fixes.
