# lytio-api-proxy Production Change Plan

## Local Change

- Added `cloudflare/lytio-api-proxy/worker.js`.
- The Worker reads `ORIGIN_AUTH_SECRET` from the Cloudflare runtime environment.
- It uses `headers.set(...)` on every forwarded request, so a client-supplied
  `X-Lytio-Origin-Auth` is overwritten.
- The Worker source contains no secret.

## Required Secret

Set only `ORIGIN_AUTH_SECRET` on the Worker. Generate a 256-bit value locally
with `python -c "import secrets; print(secrets.token_hex(32))"`. Do not commit
or record the value.

## Backend Sync

Set the same value in Railway `lytio` service variable
`EDGE_ORIGIN_AUTH_SECRETS`. During rotation, include the previous secret after
the current secret, separated by a comma. The public host remains
`PUBLIC_API_HOSTS=api.lytio.co`.

## Deployment Sequence

1. Obtain separate production authorization.
2. Add the new value as the second backend secret while retaining the previous
   value, then deploy Railway.
3. Configure the Cloudflare Worker secret and deploy the Worker.
4. Verify protected `api.lytio.co` traffic, CORS preflight, auth/upload/feedback,
   `/health`, and direct Railway default-domain rejection.
5. Remove the old backend secret after verification.

## Rollback

1. Change the Cloudflare route back to the retained production Worker backup.
2. Restore the previous `EDGE_ORIGIN_AUTH_SECRETS` value and redeploy Railway.
3. If Cloudflare must be bypassed temporarily, restore the previous backend
   deployment rather than removing backend origin authentication.
