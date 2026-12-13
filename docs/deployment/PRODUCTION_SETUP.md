# Lytio — Production Setup Guide

## Prerequisites

- Docker & Docker Compose
- Python 3.12+ (with `uv`)
- Node.js 20+ (with `npm`)
- A DeepSeek API key (https://platform.deepseek.com)

---

## 1. Environment Configuration

Copy the example environment file and fill in production values:

```bash
cp .env.example docker/.env
```

**Critical production changes:**

| Variable | Development | Production |
|----------|------------|------------|
| `JWT_SECRET` | development default | `openssl rand -hex 32` (startup fails if empty/default/example) |
| `DEEPSEEK_API_KEY` | `sk-your-api-key` | Your actual API key |
| `APP_ENV` | `development` | `production` |
| `APP_DEBUG` | `true` | `false` |
| `CORS_ORIGINS` | `http://localhost:3000` | `https://your-domain.com` |
| `POSTGRES_PASSWORD` | `excelpilot` | Strong random password |
| `DATABASE_URL` | postgresql+asyncpg://... | Match production DB credentials |

**Never commit `docker/.env` or `backend/.env` to version control.** They are gitignored.

---

## 2. Database

Start PostgreSQL via Docker Compose:

```bash
cd docker
docker compose up -d
```

Verify:

```bash
docker compose ps
# excelpilot-pg should show "Up"
```

The application creates tables automatically on first startup (via SQLAlchemy `create_all`).

---

## 3. Backend

```bash
cd backend
uv sync                          # Install dependencies
uv run uvicorn app.main:app \    # Start server
  --host 0.0.0.0 \
  --port 8000 \
  --workers 1                    # Beta: one API process/replica
```

**Production considerations:**
- Run behind a reverse proxy (nginx, Caddy)
- Set `APP_DEBUG=false` to hide stack traces
- Keep `--workers 1` for Beta. The in-process rate limiter and Outbox worker are
  process-local; do not add API workers or replicas until shared/edge rate
  limiting and an Outbox leader/lock design have been verified.
- `gunicorn` + multiple `uvicorn` workers is only for a later deployment design
  that addresses both limits.

**Beta rate limiting:** the built-in limiter uses process-local counters. It is
not a distributed limiter and does not share counts across workers or replicas.
For public Beta, run one API process or configure and verify an edge/shared
limiter.

**Cloudflare Origin Authentication:** production business requests require a
secret injected by the `lytio-api-proxy` Cloudflare Worker from its
`ORIGIN_AUTH_SECRET` binding. The Worker overwrites
`X-Lytio-Origin-Auth` on every request. The backend reads
`EDGE_ORIGIN_AUTH_SECRETS` and validates the fixed header
`X-Lytio-Origin-Auth` with `secrets.compare_digest()`. Only after that succeeds
does it accept `CF-Connecting-IP` for rate-limit identity. Missing or invalid
origin authentication fails closed with HTTP 403. `X-Forwarded-For` and
`X-Real-IP` are never used for client identity.

1. Generate a 256-bit secret locally; do not commit or print it.
2. Set `EDGE_ORIGIN_AUTH_SECRETS` on the production `lytio` service only.
3. Set `PUBLIC_API_HOSTS=api.lytio.co,lytio-production.up.railway.app`.
4. Set the same secret in the Cloudflare Worker `ORIGIN_AUTH_SECRET` binding.
   The Worker rewrites the request URL to
   `https://lytio-production.up.railway.app`, so the backend receives the
   Railway origin as `Host`; therefore `api.lytio.co` is not the only allowed
   Host in `PUBLIC_API_HOSTS`.
5. Exempt only `OPTIONS` CORS preflight, `GET /health`, and
   `GET /api/config/ai-policy`.
6. Do not configure the secret on `practical-happiness`.
7. Rotate by adding the new backend secret, deploying so both are accepted,
   changing Cloudflare to the new secret, verifying, then removing the old
   backend secret.

The Railway default domain remains available for rollback, but non-exempt
business requests sent directly to it fail closed because the Cloudflare
Worker-injected secret is absent. Requests through the Worker use the Railway
Host and must therefore satisfy the dual-host allowlist above.

---

## 4. Frontend

```bash
cd frontend
npm install
npm run build      # Production build
npm start          # Start on port 3000
```

Set `NEXT_PUBLIC_API_BASE_URL` in `frontend/.env.local` to your backend URL.

The API starts one in-process Outbox worker for action-created Growth events.
It is bounded, uses PostgreSQL row locking, retries with capped exponential
backoff, and exposes aggregate status only through
`GET /api/admin/outbox/status`. Run one API process/replica unless a separate
leader/lock design is added later.

**Production considerations:**
- Deploy to Vercel, or serve via nginx as static + SSR
- Set `NEXT_PUBLIC_API_BASE_URL=https://api.your-domain.com`

---

## 5. Health Check

After startup, verify:

```bash
# Backend health
curl http://localhost:8000/health
# → {"status":"ok","api":"ok","database":"ok","version":"0.1.0"}

# Frontend
curl http://localhost:3000
# → HTTP 200 with landing page HTML
```

If database is unavailable, the health endpoint returns `"status":"degraded"` with `"database":"error"`.

---

## 6. Environment Variables Reference

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `DATABASE_URL` | Yes | — | PostgreSQL connection string (asyncpg) |
| `DEEPSEEK_API_KEY` | Yes | — | DeepSeek API key |
| `DEEPSEEK_BASE_URL` | No | `https://api.deepseek.com` | API base URL |
| `DEEPSEEK_MODEL` | No | `deepseek-v4-pro` | Model name |
| `AI_ENABLED` | No | `false` | Global AI kill switch; malformed values fail closed |
| `AI_USER_REQUEST_LIMIT` | Required to enable AI | `10` | Authenticated-user request cap per window |
| `AI_USER_REQUEST_WINDOW_SECONDS` | Required to enable AI | `3600` | User request window |
| `AI_USER_TOKEN_LIMIT` | Required to enable AI | `120000` | Authenticated-user reserved-token cap per window |
| `AI_USER_CONCURRENT_LIMIT` | Required to enable AI | `2` | Shared concurrent provider reservations per user |
| `AI_GLOBAL_REQUEST_LIMIT` | Required to enable AI | `500` | Global request cap per window |
| `AI_GLOBAL_REQUEST_WINDOW_SECONDS` | Required to enable AI | `3600` | Global request window |
| `AI_GLOBAL_TOKEN_LIMIT` | Required to enable AI | `2000000` | Global reserved-token cap per window |
| `AI_GLOBAL_BUDGET_USD` | Optional | unset | Global estimated-cost cap in USD |
| `AI_MODEL_PRICES_USD_PER_1M_TOKENS` | Required with global budget | `{}` | JSON model price map, USD per 1M tokens |
| `JWT_SECRET` | Yes in production | development default | Strong random secret; production startup fails if empty/default/example |
| `JWT_ALGORITHM` | No | `HS256` | JWT algorithm |
| `JWT_EXPIRE_MINUTES` | No | `10080` (7 days) | Token expiration |
| `CORS_ORIGINS` | No | `http://localhost:3000` | Comma-separated allowed origins |
| `EDGE_ORIGIN_AUTH_SECRETS` | Yes in production | — | Active and optional previous Cloudflare origin secrets, comma-separated |
| `PUBLIC_API_HOSTS` | Yes in production | `api.lytio.co` | Comma-separated Hosts allowed for non-exempt business requests; production uses `api.lytio.co,lytio-production.up.railway.app` |
| `APP_ENV` | No | `development` | `development` or `production` |
| `APP_DEBUG` | No | `true` | Show detailed errors (dev only) |

---

## 7. File Storage

Uploaded files are stored in `backend/storage/uploads/{user_id}/`. This directory is created automatically. In production, ensure:

- Sufficient disk space for expected upload volume
- Regular cleanup of orphaned files (project deletion handles this automatically)
- Backups of the storage directory

---

## 8. Monitoring

Structured JSON logs are written to stdout. Each log entry contains:

```json
{"ts": "2026-07-30T...", "level": "INFO", "event": "login", "user_id": 1, "project_id": null}
```

Events logged: `startup`, `shutdown`, `login`, `upload`, `analysis_completed`, `project_deleted`, `error`.

No business data, file contents, or PII is logged.
