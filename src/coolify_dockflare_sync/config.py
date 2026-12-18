"""Load and validate configuration from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

DEFAULT_TARGET_SERVICE = "http://localhost:8180"
DEFAULT_POLL_INTERVAL = 120
DEFAULT_STATE_FILE = "/data/state.json"

_TRUE_VALUES = {"1", "true", "yes", "on"}
_FALSE_VALUES = {"0", "false", "no", "off"}


class ConfigError(Exception):
    """Raised when a required env var is missing or invalid."""


@dataclass(frozen=True)
class Config:
    """Validated runtime configuration."""

    coolify_url: str
    coolify_token: str
    dockflare_url: str
    dockflare_api_key: str
    dockflare_tunnel_id: str
    target_service: str = DEFAULT_TARGET_SERVICE
    poll_interval: int = DEFAULT_POLL_INTERVAL
    sync_delete: bool = True
    dry_run: bool = False
    exclude_hostnames: frozenset[str] = frozenset()
    access_group_ids: tuple[str, ...] = ()
    zone_id: str | None = None
    zone_name: str | None = None
    state_file: str = DEFAULT_STATE_FILE


def _get_bool(env: Mapping[str, str], name: str, default: bool = False) -> bool:
    """Parse a boolean env var strictly."""
    raw = env.get(name)
    if raw is None or raw.strip() == "":
        return default
    value = raw.strip().lower()
    if value in _TRUE_VALUES:
        return True
    if value in _FALSE_VALUES:
        return False
    raise ConfigError(
        f"{name} must be a boolean (1/0, true/false, yes/no, on/off), "
        f"got: {raw!r}"
    )


def _get_int(env: Mapping[str, str], name: str, default: int) -> int:
    """Parse a positive integer env var."""
    raw = env.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        raise ConfigError(f"{name} must be a number, got: {raw!r}") from None
    if value <= 0:
        raise ConfigError(f"{name} must be greater than 0, got: {value}")
    return value


def _split_list(raw: str | None, *, lower: bool = True) -> tuple[str, ...]:
    """Split a comma-separated list into clean non-empty items."""
    if not raw:
        return ()
    items = [item.strip() for item in raw.split(",") if item.strip()]
    if lower:
        items = [item.lower() for item in items]
    return tuple(items)


def _validate_http_url(value: str, name: str) -> str:
    cleaned = value.strip().rstrip("/")
    if not cleaned.startswith(("http://", "https://")):
        raise ConfigError(
            f"{name} must start with http:// or https://, got: {cleaned!r}"
        )
    return cleaned


def load_config(env: Mapping[str, str] | None = None) -> Config:
    """Build Config from environment variables."""
    if env is None:
        env = os.environ

    required = [
        "COOLIFY_URL",
        "COOLIFY_TOKEN",
        "DOCKFLARE_URL",
        "DOCKFLARE_API_KEY",
        "DOCKFLARE_TUNNEL_ID",
    ]
    missing = [name for name in required if not env.get(name, "").strip()]
    if missing:
        raise ConfigError(
            "Missing required environment variables: " + ", ".join(missing)
        )

    coolify_url = _validate_http_url(env["COOLIFY_URL"], "COOLIFY_URL")
    dockflare_url = _validate_http_url(env["DOCKFLARE_URL"], "DOCKFLARE_URL")

    return Config(
        coolify_url=coolify_url,
        coolify_token=env["COOLIFY_TOKEN"].strip(),
        dockflare_url=dockflare_url,
        dockflare_api_key=env["DOCKFLARE_API_KEY"].strip(),
        dockflare_tunnel_id=env["DOCKFLARE_TUNNEL_ID"].strip(),
        target_service=env.get("TARGET_SERVICE", "").strip()
        or DEFAULT_TARGET_SERVICE,
        poll_interval=_get_int(env, "POLL_INTERVAL", DEFAULT_POLL_INTERVAL),
        sync_delete=_get_bool(env, "SYNC_DELETE", default=True),
        dry_run=_get_bool(env, "DRY_RUN", default=False),
        exclude_hostnames=frozenset(_split_list(env.get("EXCLUDE_HOSTNAMES"))),
        access_group_ids=_split_list(
            env.get("DOCKFLARE_ACCESS_GROUP_IDS"), lower=False
        ),
        zone_id=env.get("DOCKFLARE_ZONE_ID", "").strip() or None,
        zone_name=env.get("DOCKFLARE_ZONE_NAME", "").strip() or None,
        state_file=env.get("STATE_FILE", "").strip() or DEFAULT_STATE_FILE,
    )
