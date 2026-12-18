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
    image: ghcr.io/galang23/coolify-dockflare-sync:latest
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

## 3. Single-Server vs. Multi-Server Setup

Because `coolify-dockflare-sync` pulls every application and service from your Coolify instance and pushes them into one `DOCKFLARE_TUNNEL_ID`, your setup depends on whether everything lives on a single machine or across multiple servers.

### Single-Server Setup

If Coolify, DockFlare, and your apps all run on the same host, setup is straightforward:

- **`DOCKFLARE_URL`**: Point to `http://dockflare:5000` if `coolify-dockflare-sync` and DockFlare share the `coolify` Docker network (enable **Connect to predefined network** in Coolify), or use your host/Tailscale URL (for example, `http://100.x.y.z:5000`).
- **`TARGET_SERVICE`**: Point to Coolify's Traefik proxy on the same machine—usually `http://coolify-proxy:80` when `cloudflared` and `coolify-proxy` share the `coolify` network, or `http://localhost:80` (or `:8180` if you moved Traefik to another port).

Every domain will flow through that one Traefik instance, which routes each request to the right container based on the `Host` header.

### Multi-Server Setup

If you have Coolify managing extra servers (say, **Server A** runs Coolify and DockFlare, while **Server B** runs your apps behind its own `coolify-proxy`), `coolify-dockflare-sync` will still see the domains from **both** servers—but `cloudflared` on Server A can't reach Server B's containers via `localhost` or `coolify-proxy`.

You have two ways to handle this:

#### Option A: One Tunnel on Server A, Forwarding to Server B

This is the simplest approach if you only want to manage a single Cloudflare Tunnel. Traffic enters Server A's tunnel and gets forwarded over your private network (LAN, Tailscale, or WireGuard) to Server B's `coolify-proxy`:

1. Keep `TARGET_SERVICE` pointing to Server A's Traefik proxy (e.g. `http://coolify-proxy:80`).
2. Make sure Server A's `cloudflared` container can reach Server B's `coolify-proxy` HTTP port (like `80` or `8180`) over LAN or Tailscale.
3. Set `SERVER_TARGETS` in `coolify-dockflare-sync` so resources on Server B automatically route to Server B's `coolify-proxy` without needing per-app labels:
   ```env
   TARGET_SERVICE=http://coolify-proxy:80
   SERVER_TARGETS=armple=http://100.x.y.z:8180|https://100.x.y.z:8443
   ```
   *(You can still override any individual app/service via `dockflare.service=http://...` in Coolify's **Custom Docker Labels**.)*

#### Option B: Separate Tunnel on Server B with `dockflare-agent`

If Server B runs `dockflare-agent` with its own `cloudflared` tunnel, let the agent handle Server B's routes using DockFlare's native `dockflare.*` Docker labels on those containers.

Then add Server B's hostnames to `EXCLUDE_HOSTNAMES` in `coolify-dockflare-sync` on Server A so it leaves them alone. (`coolify-dockflare-sync` already skips active Docker-label rules, but excluding them explicitly avoids any overlap if a container is restarted or temporarily down.)

## 4. HTTP vs. HTTPS and Wildcard SSL on Coolify Traefik

By default, Coolify's Traefik proxy uses HTTP-01 (`httpchallenge`) for Let's Encrypt, which cannot issue wildcard certificates (`*.example.com`) and fails if ports `80`/`443` are not publicly reachable behind Cloudflare Tunnel.

Depending on how you want to route traffic between `cloudflared` and Traefik, you have two options:

### Option A: Keep `http://` Between `cloudflared` and Traefik (Simplest)

- Keep `TARGET_SERVICE=http://coolify-proxy:80` (or `http://<server-ip>:8180`).
- Enter your resource domains in Coolify with **`http://`** (for example, `http://app.example.com`).
- Visitors still connect over **`https://`** at Cloudflare's edge, while `cloudflared` → Traefik stays plain HTTP inside your private/Docker network without any redirect loop.

### Option B: Wildcard SSL on Traefik with Cloudflare DNS-01

If you want `https://` domains in Coolify and valid TLS certificates on Traefik itself:

1. Create a Cloudflare API token with **Zone → DNS → Edit** and **Zone → Zone → Read** permissions for your domain.
2. In Coolify, go to **Servers → `<server>` → Proxy → Configuration** and:
   - Add `CF_DNS_API_TOKEN` under `environment:` (without quotes in YAML list syntax, so quotes are not passed literally):
     ```yaml
     environment:
       - CF_DNS_API_TOKEN=your-cloudflare-dns-api-token
     ```
   - Replace the `--certificatesresolvers.letsencrypt.acme.httpchallenge*` flags in `command:` with Cloudflare DNS-01 and wildcard domain defaults:
     ```yaml
     - '--certificatesresolvers.letsencrypt.acme.dnschallenge=true'
     - '--certificatesresolvers.letsencrypt.acme.dnschallenge.provider=cloudflare'
     - '--certificatesresolvers.letsencrypt.acme.dnschallenge.resolvers=1.1.1.1:53,8.8.8.8:53'
     - '--certificatesresolvers.letsencrypt.acme.email=you@example.com'
     - '--entrypoints.https.http.tls.certResolver=letsencrypt'
     - '--entrypoints.https.http.tls.domains[0].main=example.com'
     - '--entrypoints.https.http.tls.domains[0].sans=*.example.com'
     - '--log.level=INFO'
     ```
3. Click **Save**, then **Restart Proxy**.
4. Make sure at least one resource on that server has an **`https://`** domain and **Restart / Redeploy** that resource—Traefik only triggers ACME issuance for `entrypoints.https.http.tls` once a router is attached to the `https` entrypoint, and Coolify only applies updated domain labels when the container restarts.

> **Note for `https://` origins:** If you point `TARGET_SERVICE` (or `dockflare.service`) to `https://coolify-proxy:443`, `cloudflared` connects to the hostname `coolify-proxy` rather than `*.example.com`. Enable **No TLS Verify** (or set an `originServerName`) on the rule in DockFlare so `cloudflared` accepts the certificate, or keep `TARGET_SERVICE=http://coolify-proxy:80` for Tunnel traffic and use `http://` in Coolify's domain field.

## 5. Verify with Dry-Run Mode

1. Deploy the stack with `DRY_RUN: "true"`.
2. Open the container logs and confirm:
   - Coolify and DockFlare connections succeed without HTTP errors.
   - The `Creating <hostname> -> <service>` log lines match the domains you expect.
   - Any hostnames you do not want synced are added to `EXCLUDE_HOSTNAMES`.
3. Change `DRY_RUN` to `"false"` and redeploy.
4. Confirm in the DockFlare web UI that the new manual rules appear and point to the expected tunnel and origin service.
