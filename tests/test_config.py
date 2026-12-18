import pytest

from coolify_dockflare_sync.config import ConfigError, load_config


def _base_env() -> dict[str, str]:
    return {
        "COOLIFY_URL": "https://coolify.example.com/",
        "COOLIFY_TOKEN": "coolify-tok",
        "DOCKFLARE_URL": "https://dockflare.example.com/",
        "DOCKFLARE_API_KEY": "df-key",
        "DOCKFLARE_TUNNEL_ID": "tun-123",
    }


def test_load_config_defaults():
    cfg = load_config(_base_env())
    assert cfg.coolify_url == "https://coolify.example.com"
    assert cfg.dockflare_url == "https://dockflare.example.com"
    assert cfg.target_service == "http://localhost:8180"
    assert cfg.poll_interval == 120
    assert cfg.sync_delete is True
    assert cfg.dry_run is False


def test_load_config_missing_required():
    env = _base_env()
    del env["DOCKFLARE_API_KEY"]
    with pytest.raises(ConfigError, match="DOCKFLARE_API_KEY"):
        load_config(env)


def test_load_config_invalid_bool():
    env = _base_env()
    env["DRY_RUN"] = "ture"
    with pytest.raises(ConfigError, match="DRY_RUN"):
        load_config(env)


def test_load_config_optional_lists():
    env = _base_env()
    env["EXCLUDE_HOSTNAMES"] = "skip.example.com, Admin.Example.com "
    env["DOCKFLARE_ACCESS_GROUP_IDS"] = "grp-1, grp-2"
    cfg = load_config(env)
    assert cfg.exclude_hostnames == frozenset({"skip.example.com", "admin.example.com"})
    assert cfg.access_group_ids == ("grp-1", "grp-2")
