# Phases 3 and 4: what changed and what did not

As in the phase 0 to 2 pass, **none of this was executed**: the build environment had no network and no installed
packages, so pytest, ESLint, Vitest, Playwright and a real TypeScript build did not run. Python files were compiled and a
TypeScript syntax check found no syntax errors (it cannot check types without `node_modules`). Run the suite first.

```bash
cd backend && pip install -r requirements-dev.txt && pytest -q
cd ../frontend && npm ci && npm run lint && npm test -- --run && npm run build && npx playwright test
```

A new migration, `0009_team_api_webhooks`, adds five tables. Apply it with `alembic upgrade head`. The migration tests were
updated to expect it as the head revision.

## Phase 3: real-world features

| Item | Status | Where |
|---|---|---|
| Invitations (create, list, revoke, accept) with email | Done | `api/team.py`, `PublicAuthPages.tsx`, `MemberManagementPage.tsx` |
| Password reset by email, sessions revoked after reset | Done | `api/team.py` |
| Member deactivate and reactivate, last admin protected | Done | `api/team.py` |
| Comment resolving and reopening | Done | `api/team.py`, `CommentsPanel.tsx` |
| @mentions (the teammate's email prefix) create in-app notifications | Done | `notify_mentions` in `api/team.py` |
| Public check API with API keys | Done | `api/integrations.py` |
| Signed, retrying webhooks with an SSRF guard | Done | `services/webhooks.py`, worker loop |
| Import PDF, Word and text documents as review items | Done (text only) | `api/integrations.py`, `ImportDocumentCard.tsx` |
| Workspace data export (JSON) | Done | `api/team.py` |
| Privacy notice and terms pages | Starter text, needs a lawyer | `LegalPages.tsx` |
| Multi-brand workspaces and client approval portal | Not done | Needs a schema redesign |
| Slide decks, video captions, landing-page URLs | Not done | |
| Google Docs, Word, Chrome and Figma plugins | Not done | The check API is the base for them |
| Post-publish monitoring | Not done | |
| Finance, health and education rule packs | Not done | Needs a domain expert to write and review the rules |
| Team and channel analytics | Not done | `users.team` exists but nothing fills or reports it |
| Billing, plans, SSO | Not done | Needs payment and identity provider accounts |
| Workspace deletion and retention settings | Not done | Deleting across every table needs its own careful design |

Notes: a mention only works with the email prefix (`@priya` for `priya@company.com`). Webhook events are derived from the audit
log by the worker, so webhooks need the worker running. API-key calls run as the admin who created the key.

## Phase 4: UI

| Item | Status | Where |
|---|---|---|
| Shared tokens (spacing, elevation, focus ring, motion) and a stylesheet for the new components | Done | `styles/phase4.css` |
| Onboarding checklist on the dashboard (admins, five steps, dismissible) | Done | `features/onboarding/` |
| Keyboard shortcuts in the reviewer queue (J, K, R, Enter) | Done | `lib/hotkeys.ts` |
| Approval gate stays visible while scrolling long findings lists | Done (CSS) | `phase4.css` |
| Skeleton styles, visible focus rings, reduced-motion support | Done | `phase4.css` |
| Team, API and data pages, import card, public auth and legal pages | Done | see Phase 3 |
| Visual regression spec | Written, needs first-run baselines | `e2e/visual.spec.ts` (run with `VISUAL=1`) |
| Split the 6,210-line `styles.css` into modules or Tailwind | Not done | Too risky without being able to see the result |
| New brand identity, typography and palette | Not done | Needs a design decision, not a code change |
| Findings screen redesign (inline highlights, evidence side panel, diff) | Not done | The current screen is 836 lines; redesigning it blind would risk the main flow |
| Dashboard brand-health score and heat-map, queue bulk actions and saved views | Not done | |
| Landing page rework and Lighthouse pass on the 3D scene | Not done | |
| Mobile layout beyond horizontal table scrolling | Not done | |

I could not see any screen render, so the visual work is deliberately conservative: it adds and refines rather than
rearranges the existing screens. Treat the real redesign as a design task: pick a direction, then change `styles.css`
with screenshots in front of you and `e2e/visual.spec.ts` as the safety net.

## Where to look if something breaks

1. Migration tests: they expect head `0009_team_api_webhooks`.
2. A test that counts routes or tables: new routers `team` and `integrations` and five new tables.
3. `test_cookie_auth_and_headers.py` and `test_team_and_integrations.py` were written against the existing fixtures
   (`api_client`, `auth_headers`, `workspace_users`, `test_database`) without running them.
4. The Content-Security-Policy in `vercel.json` can block a new external origin. Check the browser console.
