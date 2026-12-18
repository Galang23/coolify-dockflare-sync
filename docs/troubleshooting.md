# Troubleshooting

Use this guide to diagnose and fix common configuration and runtime issues.

## Configuration Errors on Startup

### `Missing required environment variables: ...`
- **Cause:** One or more of `COOLIFY_URL`, `COOLIFY_TOKEN`, `DOCKFLARE_URL`, `DOCKFLARE_API_KEY`, or `DOCKFLARE_TUNNEL_ID` is empty or unset.
- **Fix:** Check your Docker Compose `environment` block and ensure all five variables are non-empty.

### `<VAR> must start with http:// or https://`
- **Cause:** `COOLIFY_URL` or `DOCKFLARE_URL` is missing its URL scheme.
- **Fix:** Prefix the URL with `https://` or `http://` (for example, `http://dockflare:5000`).

### `<VAR> must be a boolean`
- **Cause:** A typo in `DRY_RUN` or `SYNC_DELETE` (for example, `DRY_RUN=ture`).
- **Fix:** Use `true`/`false`, `1`/`0`, `yes`/`no`, or `on`/`off`.

---

## Coolify API Errors

### `Coolify API returned HTTP 401` or `403`
- **Cause:** `COOLIFY_TOKEN` is invalid, expired, or lacks permission to read applications/services.
- **Fix:** Generate a fresh API token in Coolify and update `COOLIFY_TOKEN`.

---

## DockFlare API Errors

### `DockFlare ... returned HTTP 401: {"message": "unauthorized"}`
- **Cause:** `DOCKFLARE_API_KEY` does not match DockFlare's `MASTER_API_KEY`.
- **Fix:** Verify `MASTER_API_KEY` in your DockFlare configuration and update `DOCKFLARE_API_KEY`.

### `DockFlare ... returned HTTP 503: {"message": "master_api_key_not_configured"}`
- **Cause:** DockFlare does not have `MASTER_API_KEY` configured yet.
- **Fix:** Set `MASTER_API_KEY` in DockFlare (or complete DockFlare's initial setup) and restart DockFlare.

### `DockFlare POST /api/v2/rules/manual ... returned HTTP 404: {"error": "tunnel_not_found"}`
- **Cause:** `DOCKFLARE_TUNNEL_ID` does not match any tunnel in DockFlare's Cloudflare account.
- **Fix:** Copy the exact Tunnel UUID from DockFlare's UI or `GET /api/v2/tunnels/account`.

### `DockFlare POST /api/v2/rules/manual ... returned HTTP 409`
- **Cause:** Either DockFlare could not uniquely resolve the Cloudflare zone for the hostname, or the hostname is already owned by a non-manual rule or another tunnel.
- **Fix:**
  - If zone resolution failed: set `DOCKFLARE_ZONE_ID` or `DOCKFLARE_ZONE_NAME`, or configure the zone in DockFlare.
  - If the hostname is already managed elsewhere: add it to `EXCLUDE_HOSTNAMES`.

### `Rate limited by DockFlare while syncing <hostname>`
- **Cause:** DockFlare's `POST /api/v2/rules/manual` endpoint allows 5 requests per 60 seconds, and retries were exhausted during a large batch update.
- **Fix:** Wait for the next `POLL_INTERVAL` cycle; already-created rules are skipped on the next pass, so remaining domains will be picked up automatically.
