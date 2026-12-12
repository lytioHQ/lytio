# Lytio Growth & Feedback v1.0 Baseline Audit

Date: 2026-10-10
Audit branch: `codex/lytio-growth-feedback-v1`
Baseline: `6b818416186796f96c3c48f34f0c45bb7ff3ca7f`

## Source Of Truth

The original task book was not present in the repository. The authoritative task text used for this phase is the user-provided attachment:

`C:/Users/徐捷/.codex/attachments/1807bbbe-3c1b-4d67-9ed7-24c0c53b1783/已粘贴的文本.txt`

The audit preserves the task book's scope rather than replacing it with a reduced internal plan.

## Workspace And Protected Sites

At audit time, the main repository was on `main` at the expected baseline. Its tracked worktree was clean; the existing large set of untracked reports, dumps, screenshots and debug files remains protected. The following experimental sites remain on the same baseline:

- `.worktrees/glm-3a-db-debug` / `codex/model-eval-glm-3a`
- `.worktrees/glm-3b-analysis-fallback` / `codex/model-eval-glm-3b`
- `.worktrees/glm-3c-a-bugfix` / `codex/model-eval-glm-3c-a-bugfix`
- `.worktrees/glm-3c-b-metric-text-numbers` / `codex/model-eval-glm-3c-b-metric-text-numbers`

The integration worktree is `.worktrees/lytio-growth-feedback-v1` on `codex/lytio-growth-feedback-v1`. It starts from the protected baseline and does not reuse or overwrite an existing worktree.

## Product Inventory

### User Journey

- Public pages live under `frontend/src/app`, including landing, demo, pricing, login and register routes.
- Authenticated project flows live under `frontend/src/app/(dashboard)`, with upload, project report, verification, executive, focused insight and related pages.
- Authentication stores its frontend token in `localStorage` as `excelpilot_token` and sends it through the existing `apiFetch` utility.

### Feedback

- The current user-facing widget is `frontend/src/components/FeedbackWidget.tsx`.
- The current admin view is `frontend/src/app/admin/feedback/page.tsx`.
- Data is local only, keyed by `lytio.feedback.v1` in browser storage.
- i18n keys for the existing widget already cover `zh`, `en`, `ja` and `de`.
- There is no backend feedback model, API, persistence or server-side admin authorization today.

### Analytics, Monitoring And Flags

- No product analytics provider, event schema, event sink or release-record module exists.
- No feature-flag or error-monitoring provider code exists. Source search found only unrelated demo-check text.
- No PostHog, Sentry or equivalent dependency is installed.

### Backend Architecture

- FastAPI uses async SQLAlchemy and asyncpg.
- Existing models include users, projects, analysis runs and jobs, action items, business memory and audit logs.
- Authentication dependencies are in `backend/app/api/deps.py` and `backend/app/services/auth_service.py`.
- Migrations live in `backend/migrations/001..006.sql` and are applied by `backend/migrate.py`.
- Existing backend tests are pytest-free runners under `backend/tests/run_*.py`, using real implementations, fakes or SQL compilation as appropriate. No live database is required by the baseline gates.

### Frontend Conventions

- User-visible strings must be present for `zh`, `en`, `ja`, and `de` in `frontend/src/lib/i18n.ts`.
- `npm run demo:check` validates referenced demo keys and protects i18n fallback behavior.
- Existing Tailwind and component patterns should be reused rather than introducing a parallel UI system.

## Reusable Infrastructure

- Existing auth and `apiFetch` should be reused for API calls.
- Existing FastAPI models, async repositories and migration conventions should be extended rather than duplicated.
- Existing pytest-free test runners should be extended with focused runners.
- The existing feedback UI can be retained for user continuity while its persistence is upgraded behind the same interaction.
- Existing i18n and demo checks should gate all new user-visible copy.

## Implementation Plan

The task-book order remains:

1. Integrate Phase 3C-A and B/B.1, then create a rollback commit.
2. Add source attribution and real core events with safe parsing, deduplication and failure degradation.
3. Persist feedback and implement an authorized admin inbox.
4. Add transparent analytics aggregates using explicit unavailable semantics.
5. Add privacy-safe error monitoring with an off-by-default adapter and sensitive-data filtering.
6. Add minimal feature flags with safe defaults and server-side authorization unaffected by flags.
7. Add release records and a traceable feedback-fix-release-verification chain.
8. Run closed-loop validation and the full regression suite.

Each product stage must use a failing real-implementation test before production code, followed by focused and full gates and a local rollback commit.

## Database And Migration Risk

New tables will be introduced only through reviewed SQL migrations and model/test changes. No production database, production data or production migration is touched in this task. Local migration verification must use isolated local resources. Existing user data is never reset, backfilled or deleted.

## External Services

No third-party analytics or monitoring service is enabled by this task. The implementation should first establish first-party persistence and event semantics. Any future external adapter must be off by default, configurable, privacy-filtered and explicitly approved. This avoids unapproved paid services and unapproved transmission of user content.

## Known Constraints

- The worktree does not have `node_modules`; frontend gates can be run in the main repository only when its frontend is identical to the integration branch.
- pytest and Ruff are not installed in the current environment; AST checks and pytest-free runners are the available Python syntax/test gates.
- The backend venv belongs to the main repository and is reused read-only for tests in the integration worktree.
- Server-side admin authorization does not currently exist. Feedback admin APIs must not be made public until that authorization path is implemented and tested.
- Current model attribution remains `REQUEST_CONFIG_CONFIRMED` for `glm-5.3-flash`; no server-side execution evidence is available, and no DeepSeek coding-model comparison is being claimed.
