# coolify-dockflare-sync

Sinkronisasi otomatis domain aplikasi dan service Coolify ke **DockFlare** melalui DockFlare REST API v2 (`/api/v2/rules/manual`).

## Cara kerja

Setiap siklus polling:
1. Mengambil daftar `applications` (`/api/v1/applications`) dan `services` (`/api/v1/services`) dari Coolify.
2. Mengekstrak domain (`fqdn`) dan target service (dari label `dockflare.service=...` di `custom_labels` Coolify, atau fallback ke `TARGET_SERVICE`).
3. Mengambil daftar rule aktif dari DockFlare (`GET /api/v2/overview`).
4. Melakukan full sync untuk rule yang dikelola oleh service ini (dilacak di `STATE_FILE`):
   - **Create**: membuat rule manual baru (`POST /api/v2/rules/manual`).
   - **Update**: memperbarui target service jika berubah pada rule manual yang sama.
   - **Delete** (jika `SYNC_DELETE=true`): menghapus rule yang sebelumnya dibuat oleh service ini jika domainnya sudah tidak ada di Coolify (`DELETE /api/v2/rules/manual/<rule_key>`). Rule Docker atau rule manual buatan user di UI DockFlare tidak akan disentuh.
   - Otomatis menangani rate limit DockFlare (`429`, 5 req/60s pada `POST /api/v2/rules/manual`).

## Quickstart (Docker Compose)

```yaml
services:
  coolify-dockflare-sync:
    build: .
    environment:
      COOLIFY_URL: https://coolify.example.com
      COOLIFY_TOKEN: your-coolify-api-token
      DOCKFLARE_URL: https://dockflare.example.com
      DOCKFLARE_API_KEY: your-dockflare-master-api-key
      DOCKFLARE_TUNNEL_ID: your-tunnel-uuid
      TARGET_SERVICE: http://localhost:8180
    volumes:
      - sync_data:/data
    restart: unless-stopped

volumes:
  sync_data:
```

## Environment Variables

| Var | Wajib | Default | Keterangan |
|---|---|---|---|
| `COOLIFY_URL` | ya | — | URL instance Coolify |
| `COOLIFY_TOKEN` | ya | — | Coolify API token (read access cukup) |
| `DOCKFLARE_URL` | ya | — | URL instance DockFlare |
| `DOCKFLARE_API_KEY` | ya | — | `MASTER_API_KEY` DockFlare |
| `DOCKFLARE_TUNNEL_ID` | ya | — | UUID Cloudflare Tunnel di DockFlare |
| `TARGET_SERVICE` | tidak | `http://localhost:8180` | Target service default jika tidak ada label `dockflare.service=...` |
| `POLL_INTERVAL` | tidak | `120` | Interval polling (detik) |
| `SYNC_DELETE` | tidak | `true` | Hapus rule milik sync ini jika dihapus dari Coolify |
| `DRY_RUN` | tidak | `false` | Mode simulasi tanpa menulis ke DockFlare / state |
| `EXCLUDE_HOSTNAMES` | tidak | — | Daftar hostname dipisah koma yang diabaikan |
| `DOCKFLARE_ACCESS_GROUP_IDS` | tidak | — | Daftar Access Group ID dipisah koma |
| `DOCKFLARE_ZONE_ID` | tidak | — | Override Cloudflare Zone ID |
| `DOCKFLARE_ZONE_NAME` | tidak | — | Override nama zone Cloudflare |
| `STATE_FILE` | tidak | `/data/state.json` | File state untuk melacak rule milik sync ini |

## Target Service Dinamis per App/Service

Di Coolify, tambahkan custom label berikut pada app atau service jika ingin mengarahkan domain ke target service selain `TARGET_SERVICE`:

```text
dockflare.service=http://my-container:3000
```

## Menjalankan Test

```sh
PYTHONPATH=src pytest -v
```
