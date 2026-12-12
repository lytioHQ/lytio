# Phase 3C Integration Report

Date: 2026-10-10
Branch: `codex/lytio-growth-feedback-v1`
Worktree: `.worktrees/lytio-growth-feedback-v1`
Baseline: `6b818416186796f96c3c48f34f0c45bb7ff3ca7f`

## Integrated Changes

- Phase 3C-A: `backend/tests/test_m2145_schema_intelligence.py`
  - Adds `_backend_cwd()` with `try/finally` restoration.
  - Uses it around the two backend-owned fixture calls.
  - Source: `.worktrees/glm-3c-a-bugfix`.
- Phase 3C-B and B.1: `backend/app/services/metric_engine.py`
  - Adds centralized text-number parsing.
  - Preserves finite native and text numbers.
  - Rejects non-finite native and text numbers with existing unavailable semantics.
  - Applies the same parser to total sales, monthly growth, customer concentration and product ranking.
  - Source: `.worktrees/glm-3c-b-metric-text-numbers`.
- Copied B/B.1 focused tests without modification:
  - `backend/tests/test_metric_engine_text_numbers.py`
  - `backend/tests/run_metric_engine_text_numbers.py`
  - SHA-256 values match the B/B.1 worktree copies:
    - Test: `7489B240CABC2FD350CAD6347D057D6418FBE031DFE317DB276D02F653A44DB5`
    - Runner: `01BCA202A9F4977F5ABFA2B04474E427BC831A5121D3B0B6DA74BF0AC4531FDD`

Phase 3A and Phase 3B changes were not integrated. Model evaluation reports were not included.

## Verification Evidence

| Gate | Command / Method | Result |
| --- | --- | --- |
| Focused text-number tests | `backend/.venv python -X utf8 backend/tests/run_metric_engine_text_numbers.py` | PASS, 7/7 |
| M2.14.4 | `backend/.venv python -X utf8 backend/tests/run_m2144_phase1.py` | PASS, 7/7 |
| M2.14.5 from root | `backend/.venv python -X utf8 backend/tests/run_m2145_schema_intelligence.py` | PASS, 12/12 |
| M2.14.5 from backend | from `backend`: `backend/.venv python -X utf8 tests/run_m2145_schema_intelligence.py` | PASS, 12/12 |
| Full regression | `backend/.venv python -X utf8 tests/regression/run_regression.py` | PASS, 9/9 gates |
| Demo check | `npm.cmd run demo:check` in main frontend, identical frontend at this point | PASS, fixture `291c91f`, 18 i18n keys |
| TypeScript | `npx.cmd tsc --noEmit` in main frontend, identical frontend at this point | PASS |
| Python syntax | `ast.parse` on all four changed/new Python files | PASS |
| Real workbook | Loaded main-repo fixture through new worktree backend code | PASS, `total_sales=13997.5` |
| Production build | Worktree lacks `node_modules`; main frontend build was not part of approved backend integration gate | NOT RUN |
| pytest | Not installed | NOT RUN |
| Ruff | Not installed | NOT RUN |

The workbook fixture is tracked at `backend/storage/uploads/9998/C2_amount_as_text.xlsx`. The first workbook probe using user `9997` failed with the expected missing-file error and was corrected to `9998`. A subsequent `compute_metrics` probe also revealed that schema mapping is required before metrics; the final traceable probe ran schema detection and returned the exact expected value.

## Diff Audit

At the integration commit boundary, the intended production/test files are:

- `backend/app/services/metric_engine.py`
- `backend/tests/test_m2145_schema_intelligence.py`
- `backend/tests/test_metric_engine_text_numbers.py`
- `backend/tests/run_metric_engine_text_numbers.py`

The two Markdown audit reports are documentation and are tracked separately. No API, auth, database migration, AI prompt or frontend business code is changed by this integration.

## Rollback

Before commit: restore the four integration files to the baseline. After commit: revert the integration commit on this local branch. The source Phase 3C worktrees and all untracked files remain untouched.

## Model Evidence

Model attribution is `REQUEST_CONFIG_CONFIRMED` for `glm-5.3-flash`. There is no server-side execution evidence. This report does not claim that GLM outperforms DeepSeek.
