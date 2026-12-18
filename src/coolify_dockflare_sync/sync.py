"""Core reconciliation logic between Coolify and DockFlare."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from coolify_dockflare_sync.config import Config
from coolify_dockflare_sync.coolify import CoolifyClient
from coolify_dockflare_sync.dockflare import DockFlareClient
from coolify_dockflare_sync.state import load_managed_keys, save_managed_keys

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SyncResult:
    """Summary of one sync pass."""

    created: tuple[str, ...]
    updated: tuple[str, ...]
    deleted: tuple[str, ...]
    skipped: tuple[str, ...]


def is_covered_by_wildcard(hostname: str, existing_hostnames: set[str]) -> bool:
    """Return True if a wildcard rule like *.example.com covers hostname."""
    if "." not in hostname:
        return False
    _, parent = hostname.split(".", 1)
    return f"*.{parent}" in existing_hostnames


def run_sync_once(
    config: Config,
    coolify: CoolifyClient,
    dockflare: DockFlareClient,
) -> SyncResult:
    """Run one full-sync cycle from Coolify to DockFlare."""
    desired_routes = coolify.get_desired_routes(
        config.target_service,
        https_service=config.target_https_service,
        server_targets=config.server_targets,
        auto_scheme=config.auto_scheme_routing,
    )
    desired_routes = {
        host: svc
        for host, svc in desired_routes.items()
        if host not in config.exclude_hostnames
    }

    existing_rules: dict[str, dict[str, Any]] = dockflare.get_rules()
    tracked_keys = load_managed_keys(config.state_file)
    new_tracked_keys = set(tracked_keys)

    existing_hostnames = {
        str(rule.get("hostname", "")).lower()
        for rule in existing_rules.values()
        if isinstance(rule, dict) and rule.get("status") == "active"
    }

    created: list[str] = []
    updated: list[str] = []
    deleted: list[str] = []
    skipped: list[str] = []

    for hostname, target_service in sorted(desired_routes.items()):
        existing = existing_rules.get(hostname)
        if existing and existing.get("status") == "active":
            existing_source = existing.get("source")
            existing_tunnel = existing.get("tunnel_id")
            if existing_source != "manual" or (
                existing_tunnel and existing_tunnel != config.dockflare_tunnel_id
            ):
                logger.info(
                    "Skipping %s: owned by source=%s tunnel=%s",
                    hostname,
                    existing_source,
                    existing_tunnel,
                )
                skipped.append(hostname)
                continue

            if existing.get("service") == target_service:
                new_tracked_keys.add(hostname)
                skipped.append(hostname)
                continue

            logger.info(
                "Updating %s -> %s (was %s)",
                hostname,
                target_service,
                existing.get("service"),
            )
            if not config.dry_run:
                dockflare.upsert_manual_rule(
                    hostname=hostname,
                    service=target_service,
                    tunnel_id=config.dockflare_tunnel_id,
                    zone_id=config.zone_id,
                    zone_name=config.zone_name,
                    access_group_ids=config.access_group_ids,
                )
                new_tracked_keys.add(hostname)
            updated.append(hostname)
            continue

        if is_covered_by_wildcard(hostname, existing_hostnames):
            logger.info("Skipping %s: covered by wildcard rule", hostname)
            skipped.append(hostname)
            continue

        logger.info("Creating %s -> %s", hostname, target_service)
        if not config.dry_run:
            dockflare.upsert_manual_rule(
                hostname=hostname,
                service=target_service,
                tunnel_id=config.dockflare_tunnel_id,
                zone_id=config.zone_id,
                zone_name=config.zone_name,
                access_group_ids=config.access_group_ids,
            )
            new_tracked_keys.add(hostname)
        created.append(hostname)

    if config.sync_delete:
        stale_keys = sorted(
            key
            for key in tracked_keys
            if key not in desired_routes and key not in config.exclude_hostnames
        )
        for rule_key in stale_keys:
            existing = existing_rules.get(rule_key)
            if existing and existing.get("source") != "manual":
                new_tracked_keys.discard(rule_key)
                continue
            logger.info("Deleting stale rule %s", rule_key)
            if not config.dry_run:
                dockflare.delete_manual_rule(rule_key)
                new_tracked_keys.discard(rule_key)
            deleted.append(rule_key)

    if not config.dry_run and new_tracked_keys != tracked_keys:
        save_managed_keys(config.state_file, new_tracked_keys)

    return SyncResult(
        created=tuple(created),
        updated=tuple(updated),
        deleted=tuple(deleted),
        skipped=tuple(skipped),
    )
