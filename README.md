# coolify-dockflare-sync

Automatically synchronize Coolify application and service domains to **DockFlare** using the DockFlare REST API v2.

## Overview

When you assign or update a domain (`fqdn`) on an application or service in Coolify, `coolify-dockflare-sync` reconciles that domain into DockFlare as a managed manual ingress rule. DockFlare then handles the Cloudflare Tunnel configuration, DNS records, and optional Access policies without conflicting with DockFlare's own reconciler.

### Key Capabilities

- **Full sync with ownership tracking**: Creates, updates, and deletes rules that `coolify-dockflare-sync` created (tracked in `STATE_FILE`). User-created manual rules in the DockFlare UI and Docker-label rules are left untouched.
- **Applications and Services**: Reads both `/api/v1/applications` and `/api/v1/services` from Coolify.
- **Per-app dynamic target service**: Routes traffic to `TARGET_SERVICE` by default, or overrides per resource via Coolify `custom_labels` (`dockflare.service=<url>`).
- **Rate-limit aware**: Automatically backs off and retries when DockFlare returns HTTP `429` on `POST /api/v2/rules/manual`.
- **Dry-run mode**: Preview intended changes in logs without mutating DockFlare or local state.

## How It Works

Each polling cycle (`POLL_INTERVAL`, default `120` seconds):

1. Fetch applications (`/api/v1/applications`) and services (`/api/v1/services`) from Coolify.
2. Extract bare hostnames from `fqdn` and resolve each resource's target service (`dockflare.service` label or `TARGET_SERVICE`).
3. Fetch current rules from DockFlare (`GET /api/v2/overview`).
4. Reconcile differences:
   - **Create**: Hostname not in DockFlare (and not covered by an active wildcard rule) → `POST /api/v2/rules/manual`.
   - **Update**: Active manual rule on the same `tunnel_id` whose `service` changed → `POST /api/v2/rules/manual`.
   - **Delete** (when `SYNC_DELETE=true`): Rule key tracked in `STATE_FILE` that is no longer present in Coolify → `DELETE /api/v2/rules/manual/<rule_key>`.
   - **Skip**: Hostnames in `EXCLUDE_HOSTNAMES`, hostnames covered by an active wildcard (`*.example.com`), or rules owned by Docker labels / another tunnel.

## Prerequisites

- **Coolify** instance with an API token (read-only access is sufficient).
- **DockFlare** instance with:
  - `MASTER_API_KEY` configured (used as `DOCKFLARE_API_KEY`).
  - Target Cloudflare Tunnel UUID (`DOCKFLARE_TUNNEL_ID`).
  - Cloudflare Zone configured or resolvable in DockFlare.

## Quickstart

1. Create a `docker-compose.yml` stack (or deploy directly in Coolify):

```yaml
services:
  coolify-dockflare-sync:
    image: ghcr.io/galang23/coolify-dockflare-sync:latest
    restart: unless-stopped
    environment:
      COOLIFY_URL: https://coolify.example.com
      COOLIFY_TOKEN: your-coolify-api-token
      DOCKFLARE_URL: https://dockflare.example.com
      DOCKFLARE_API_KEY: your-dockflare-master-api-key
      DOCKFLARE_TUNNEL_ID: your-tunnel-uuid
      TARGET_SERVICE: http://localhost:8180
      DRY_RUN: "true"
      STATE_FILE: /data/state.json
    volumes:
      - sync_data:/data

volumes:
  sync_data:
```

2. Start the container and inspect the logs to verify the planned changes.
3. Set `DRY_RUN: "false"` and redeploy to apply changes.

## Configuration Reference

| Variable | Required | Default | Description |
|---|---|---|---|
| `COOLIFY_URL` | Yes | — | Base URL of your Coolify instance (`http://` or `https://`). |
| `COOLIFY_TOKEN` | Yes | — | Coolify API bearer token. |
| `DOCKFLARE_URL` | Yes | — | Base URL of your DockFlare instance (`http://` or `https://`). |
| `DOCKFLARE_API_KEY` | Yes | — | DockFlare `MASTER_API_KEY` for `/api/v2` authentication. |
| `DOCKFLARE_TUNNEL_ID` | Yes | — | Target Cloudflare Tunnel UUID registered in DockFlare. |
| `TARGET_SERVICE` | No | `http://localhost:8180` | Default origin service URL for synced rules. |
| `TARGET_HTTPS_SERVICE` | No | — | Explicit origin URL for `https://` Coolify domains (overrides `:80` → `:443` auto-mapping). |
| `AUTO_SCHEME_ROUTING` | No | `true` | Automatically route `https://` Coolify domains to `:443` (or `TARGET_HTTPS_SERVICE`) and `http://` domains to `:80` when using standard ports. |
| `SERVER_TARGETS` | No | — | Comma-separated per-server overrides: `server=http_url[|https_url]` (matched by Coolify server name, UUID, or IP). |
| `POLL_INTERVAL` | No | `120` | Seconds between sync cycles (must be `> 0`). |
| `SYNC_DELETE` | No | `true` | Delete tracked rules when their domains are removed from Coolify. |
| `DRY_RUN` | No | `false` | Log planned actions without modifying DockFlare or state. |
| `EXCLUDE_HOSTNAMES` | No | — | Comma-separated hostnames to ignore completely. |
| `DOCKFLARE_ACCESS_GROUP_IDS` | No | — | Comma-separated DockFlare Access Group IDs attached to synced rules. |
| `DOCKFLARE_ZONE_ID` | No | — | Explicit Cloudflare Zone ID passed to DockFlare. |
| `DOCKFLARE_ZONE_NAME` | No | — | Explicit Cloudflare Zone name passed to DockFlare. |
| `STATE_FILE` | No | `/data/state.json` | Path to the JSON file tracking rule keys owned by this service. |

## Documentation

- [Setup and Deployment Guide](docs/setup-and-deploy.md) — Obtain credentials, deploy in Coolify, single-server vs. multi-server setup, Traefik wildcard SSL, and verify with dry-run.
- [Routing and Sync Behavior](docs/routing-and-sync.md) — Full-sync ownership, dynamic `dockflare.service` labels, and rate limiting.
- [Troubleshooting](docs/troubleshooting.md) — Common errors and how to resolve them.

## Development

```sh
PYTHONPATH=src pytest -v
```

## Acknowledgments & Inspiration

- [DockFlare](https://github.com/ChrispyBacon-dev/DockFlare) — Cloudflare Tunnel, DNS, and Access policy manager whose REST API v2 powers the rule synchronization.
- [coolify-cf-tunnel-sync](https://github.com/KSEGIT/coolify-cf-tunnel-sync) — Original inspiration for the Coolify-to-Cloudflare Tunnel polling sync workflow.
- [Coolify](https://coolify.io) — Self-hosted PaaS platform and API.
