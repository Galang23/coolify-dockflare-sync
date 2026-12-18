from pathlib import Path

from coolify_dockflare_sync.config import Config
from coolify_dockflare_sync.state import load_managed_keys, save_managed_keys
from coolify_dockflare_sync.sync import run_sync_once


class FakeCoolify:
    def __init__(self, routes: dict[str, str]) -> None:
        self._routes = routes

    def get_desired_routes(self, default_service: str, **kwargs) -> dict[str, str]:
        return dict(self._routes)


class FakeDockFlare:
    def __init__(self, rules: dict[str, dict]) -> None:
        self.rules = rules
        self.upserted: list[dict] = []
        self.deleted: list[str] = []

    def get_rules(self) -> dict[str, dict]:
        return self.rules

    def upsert_manual_rule(self, **kwargs) -> dict:
        self.upserted.append(kwargs)
        return {"status": "ok"}

    def delete_manual_rule(self, rule_key: str) -> bool:
        self.deleted.append(rule_key)
        return True


def _make_config(state_file: Path, *, dry_run: bool = False, sync_delete: bool = True) -> Config:
    return Config(
        coolify_url="https://coolify.example.com",
        coolify_token="ctok",
        dockflare_url="https://df.example.com",
        dockflare_api_key="dkey",
        dockflare_tunnel_id="tun-1",
        target_service="http://localhost:8180",
        sync_delete=sync_delete,
        dry_run=dry_run,
        exclude_hostnames=frozenset({"excluded.example.com"}),
        state_file=str(state_file),
    )


def test_full_sync_create_update_delete_and_skip(tmp_path: Path):
    state_file = tmp_path / "state.json"
    save_managed_keys(state_file, {"stale.example.com", "update.example.com"})

    coolify = FakeCoolify(
        {
            "new.example.com": "http://localhost:8180",
            "update.example.com": "http://10.0.0.2:3000",
            "docker.example.com": "http://localhost:8180",
            "sub.wild.example.com": "http://localhost:8180",
            "excluded.example.com": "http://localhost:8180",
        }
    )
    dockflare = FakeDockFlare(
        {
            "update.example.com": {
                "hostname": "update.example.com",
                "service": "http://localhost:8180",
                "source": "manual",
                "status": "active",
                "tunnel_id": "tun-1",
            },
            "docker.example.com": {
                "hostname": "docker.example.com",
                "service": "http://container:80",
                "source": "docker",
                "status": "active",
                "tunnel_id": "tun-1",
            },
            "*.wild.example.com": {
                "hostname": "*.wild.example.com",
                "service": "http://localhost:8180",
                "source": "manual",
                "status": "active",
                "tunnel_id": "tun-1",
            },
            "human-manual.example.com": {
                "hostname": "human-manual.example.com",
                "service": "http://localhost:9090",
                "source": "manual",
                "status": "active",
                "tunnel_id": "tun-1",
            },
            "stale.example.com": {
                "hostname": "stale.example.com",
                "service": "http://localhost:8180",
                "source": "manual",
                "status": "active",
                "tunnel_id": "tun-1",
            },
        }
    )

    result = run_sync_once(_make_config(state_file), coolify, dockflare)

    assert result.created == ("new.example.com",)
    assert result.updated == ("update.example.com",)
    assert result.deleted == ("stale.example.com",)
    assert set(result.skipped) == {"docker.example.com", "sub.wild.example.com"}
    assert dockflare.deleted == ["stale.example.com"]
    assert "human-manual.example.com" not in dockflare.deleted
    assert load_managed_keys(state_file) == {"new.example.com", "update.example.com"}


def test_dry_run_makes_no_mutations(tmp_path: Path):
    state_file = tmp_path / "state.json"
    save_managed_keys(state_file, {"stale.example.com"})

    coolify = FakeCoolify({"new.example.com": "http://localhost:8180"})
    dockflare = FakeDockFlare({})

    result = run_sync_once(_make_config(state_file, dry_run=True), coolify, dockflare)

    assert result.created == ("new.example.com",)
    assert result.deleted == ("stale.example.com",)
    assert dockflare.upserted == []
    assert dockflare.deleted == []
    assert load_managed_keys(state_file) == {"stale.example.com"}
