# Lytio Beta Data Retention and Controlled Cleanup

Status: `PENDING_POLICY_APPROVAL`
Scope: Online Beta operational data only. This document does not authorize deletion from production.

## 1. Data Inventory

| Data | Main personal fields | Created timestamp | Current admin access |
| --- | --- | --- | --- |
| Feedback | optional `user_id`, optional `user_email`; user-provided description/page/labels | `created_at` | Admin list/update API; no delete API |
| Error reports | optional `user_id`, hashed user agent; no stack trace | `created_at` | No admin UI/API currently |
| Internal growth events | optional verified `user_id`, optional `project_id`, sanitized URL dimensions | `occurred_at`, `created_at` | Admin analytics aggregate |
| Release records | no direct user personal data; `feedback_ids` references feedback | `created_at` | Admin list/create/update API |

## 2. Proposed Retention Periods

These are recommendations for business approval and are **not yet active policy**.

| Data | Proposed retention | Rationale |
| --- | --- | --- |
| User feedback | 180 days after creation, then controlled deletion | Enough time to process Beta feedback and associate it with releases, while limiting stale personal data. |
| Error reports | 90 days after creation, then controlled deletion | Short diagnostic window; repeated fingerprints can be re-created by future errors. |
| Internal growth events | 365 days after `occurred_at`, then controlled deletion | Retains a full year for product cycle analysis without making events the permanent user record. |
| Release records | Keep unless product decides to delete the release record; linked feedback IDs do not authorize feedback deletion | Preserves release traceability. |
| Account deletion request | Delete projects, uploaded files, analysis runs, action items, business memory, feedback and error reports attributable to the user; retain de-identified/aggregate counters if needed | Requires a user-facing request path and audit procedure before launch. |

No automatic deletion is enabled. No existing production or UAT data was deleted.

## 3. Controlled Cleanup Mechanism

Implemented as a manual CLI:

```powershell
# Dry-run only
backend\.venv\Scripts\python.exe backend\scripts\retention_cleanup.py `
  --category feedback `
  --older-than-days 180

# Deletion requires two explicit flags
backend\.venv\Scripts\python.exe backend\scripts\retention_cleanup.py `
  --category feedback `
  --older-than-days 180 `
  --execute `
  --confirm-delete
```

Behavior:

- Dry-run is the default.
- The operator must explicitly set both `--execute` and `--confirm-delete`.
- Categories: `feedback`, `error_reports`, and `growth_events`.
- Deletion uses bounded batches (default 500, maximum 5000).
- Feedback referenced by a release record is protected.
- Output logs counts, category, cutoff, and protection counts; it does not print user content, emails, IDs, workbook data, tokens, or connection strings.
- There is no scheduler. No production or UAT database was touched.

## 4. Implementation Status

| Item | Status |
| --- | --- |
| Retention proposal | `PENDING_POLICY_APPROVAL` |
| Manual controlled cleanup CLI | Implemented |
| Unit tests for dry-run, protection, batching, and safety limits | PASS |
| Isolated PostgreSQL dry-run/delete rehearsal | `BLOCKED` — Docker daemon unavailable |
| Automatic scheduled cleanup | Not implemented, intentionally deferred |
| Production cleanup authorization | Not granted |
