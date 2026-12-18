"""Local state tracking for rules managed by coolify-dockflare-sync."""

from __future__ import annotations

import json
from pathlib import Path


def load_managed_keys(path: str | Path) -> set[str]:
    """Load the set of DockFlare rule_keys owned by this sync service."""
    state_path = Path(path)
    if not state_path.exists():
        return set()
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    keys = data.get("managed_rule_keys", [])
    if not isinstance(keys, list):
        return set()
    return {str(k) for k in keys if str(k).strip()}


def save_managed_keys(path: str | Path, keys: set[str]) -> None:
    """Persist the set of DockFlare rule_keys owned by this sync service."""
    state_path = Path(path)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"managed_rule_keys": sorted(keys)}
    tmp_path = state_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(state_path)
