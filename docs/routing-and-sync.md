# Routing and Sync Behavior

This document explains how `coolify-dockflare-sync` resolves target services, tracks rule ownership, and interacts with DockFlare's API constraints.

## Full-Sync Ownership Model

DockFlare stores both Docker-discovered rules (`source: "docker"`) and manual rules (`source: "manual"`). Because DockFlare's `/api/v2/rules/manual` endpoint does not attach custom metadata tags to rules, `coolify-dockflare-sync` maintains a local list of managed rule keys in `STATE_FILE` (default: `/data/state.json`).

This guarantees strict boundaries:

| Rule Type in DockFlare | Create | Update | Delete (`SYNC_DELETE=true`) |
|---|---|---|---|
| New domain from Coolify | Yes | — | — |
| Tracked manual rule (in `STATE_FILE`) | — | Yes (if `service` changed) | Yes (when removed from Coolify) |
| Untracked manual rule (created by user in UI) | Skipped | Skipped unless hostname matches Coolify app on same tunnel | Never deleted |
| Docker-label rule (`source != "manual"`) | Skipped | Never modified | Never deleted |
| Rule on a different `tunnel_id` | Skipped | Never modified | Never deleted |
| Hostname covered by `*.domain.tld` | Skipped | — | — |

To run in **additive-only** mode (never delete rules), set `SYNC_DELETE=false`.

## Dynamic Target Service Resolution

By default, all synced hostnames route to `TARGET_SERVICE` (e.g. `http://localhost:8180` for Coolify's Traefik proxy).

To route a specific Coolify application or service to a different origin, add a custom label in Coolify's **Custom Docker Labels** field:

```text
dockflare.service=http://my-service:3000
```

### Precedence Order

1. **Application `custom_labels`**: `dockflare.service=<url>` on the application itself.
2. **Service `custom_labels`**: `dockflare.service=<url>` on a Coolify Service (inherited by its child applications unless overridden).
3. **Global fallback**: `TARGET_SERVICE` environment variable.

Both plain-text and base64-encoded `custom_labels` values returned by the Coolify API are supported.

## Rate Limiting and Initial Sync

DockFlare enforces a rate limit of **5 requests per 60 seconds** on `POST /api/v2/rules/manual`.

When DockFlare returns HTTP `429`:
- `coolify-dockflare-sync` reads the `Retry-After` header (or defaults to `15` seconds), waits, and retries up to 3 times per rule.
- If you have many Coolify applications on initial startup, the first sync pass may take a few minutes to complete. Subsequent passes only send `POST` requests when a new domain is added or a `service` target changes.
