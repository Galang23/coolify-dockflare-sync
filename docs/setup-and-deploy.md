# Setup and Deployment Guide

This guide walks through gathering the required credentials, deploying `coolify-dockflare-sync`, and verifying your first sync safely.

## 1. Gather Required Credentials

### Coolify

1. Open your Coolify dashboard and go to **Keys & Tokens** → **API Tokens**.
2. Create a new token with **read** permissions (`read:sensitive` is not required; read access to applications and services is sufficient).
3. Note your Coolify base URL (`COOLIFY_URL`, e.g. `https://coolify.example.com`) and the generated token (`COOLIFY_TOKEN`).

### DockFlare

1. Note your DockFlare base URL (`DOCKFLARE_URL`, e.g. `https://dockflare.example.com` or an internal Docker network URL such as `http://dockflare:5000`).
2. Locate your DockFlare `MASTER_API_KEY` (configured in DockFlare's environment or `.env` / setup). Set this as `DOCKFLARE_API_KEY`.
3. Locate the target Cloudflare Tunnel UUID in DockFlare's **Overview** or **Tunnels** view and set it as `DOCKFLARE_TUNNEL_ID`.

## 2. Deploy with Docker Compose in Coolify

1. In Coolify, create a new **Docker Compose** resource.
2. Use the configuration from [docker-compose.yml](../docker-compose.yml):

```yaml
services:
  coolify-dockflare-sync:
    image: ghcr.io/<your-github-username>/coolify-dockflare-sync:latest
    restart: unless-stopped
    environment:
      COOLIFY_URL: https://coolify.example.com
      COOLIFY_TOKEN: ${COOLIFY_TOKEN}
      DOCKFLARE_URL: https://dockflare.example.com
      DOCKFLARE_API_KEY: ${DOCKFLARE_API_KEY}
      DOCKFLARE_TUNNEL_ID: ${DOCKFLARE_TUNNEL_ID}
      TARGET_SERVICE: http://localhost:8180
      POLL_INTERVAL: "120"
      SYNC_DELETE: "true"
      DRY_RUN: "true"
      STATE_FILE: /data/state.json
    volumes:
      - sync_data:/data

volumes:
  sync_data:
```

> **Important:** Always mount a persistent volume at `/data` (or wherever `STATE_FILE` points). Without persistent storage, `coolify-dockflare-sync` loses track of which manual rules it created after a container restart and will not delete stale rules automatically.

## 3. Verify with Dry-Run Mode

1. Deploy the stack with `DRY_RUN: "true"`.
2. Open the container logs and confirm:
   - Coolify and DockFlare connections succeed without HTTP errors.
   - The `Creating <hostname> -> <service>` log lines match the domains you expect.
   - Any hostnames you do not want synced are added to `EXCLUDE_HOSTNAMES`.
3. Change `DRY_RUN` to `"false"` and redeploy.
4. Confirm in the DockFlare web UI that the new manual rules appear and point to the expected tunnel and origin service.
