"""Client for the DockFlare REST API v2."""

from __future__ import annotations

import time
from typing import Any, Callable
from urllib.parse import quote

import httpx


class DockFlareError(Exception):
    """Raised when the DockFlare API returns an unexpected error."""


class DockFlareClient:
    """Client for DockFlare /api/v2 endpoints."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout: float = 30.0,
        max_rate_limit_retries: int = 3,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            timeout=timeout,
        )
        self._max_rate_limit_retries = max_rate_limit_retries
        self._sleep = sleep_fn

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "DockFlareClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def get_rules(self) -> dict[str, dict[str, Any]]:
        """Fetch all managed rules from GET /api/v2/overview."""
        response = self._client.get("/api/v2/overview")
        if response.status_code != 200:
            raise DockFlareError(
                f"DockFlare /api/v2/overview returned HTTP {response.status_code}: "
                f"{response.text[:200]}"
            )
        data = response.json()
        if not isinstance(data, dict) or not isinstance(data.get("rules"), dict):
            raise DockFlareError("DockFlare /api/v2/overview missing 'rules' object")
        return data["rules"]

    def upsert_manual_rule(
        self,
        *,
        hostname: str,
        service: str,
        tunnel_id: str,
        zone_id: str | None = None,
        zone_name: str | None = None,
        access_group_ids: tuple[str, ...] = (),
    ) -> dict[str, Any]:
        """Create or update a manual rule via POST /api/v2/rules/manual."""
        payload: dict[str, Any] = {
            "hostname": hostname,
            "service": service,
            "tunnel_id": tunnel_id,
        }
        if zone_id:
            payload["zone_id"] = zone_id
        if zone_name:
            payload["zone_name"] = zone_name
        if access_group_ids:
            payload["access_group_ids"] = list(access_group_ids)

        for attempt in range(self._max_rate_limit_retries + 1):
            response = self._client.post("/api/v2/rules/manual", json=payload)
            if response.status_code == 429 and attempt < self._max_rate_limit_retries:
                retry_after = response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after and retry_after.isdigit() else 15.0
                self._sleep(delay)
                continue
            if response.status_code not in (200, 201):
                raise DockFlareError(
                    f"DockFlare POST /api/v2/rules/manual for {hostname} returned "
                    f"HTTP {response.status_code}: {response.text[:200]}"
                )
            data = response.json()
            return data if isinstance(data, dict) else {}

        raise DockFlareError(f"Rate limited by DockFlare while syncing {hostname}")

    def delete_manual_rule(self, rule_key: str) -> bool:
        """Delete a manual rule via DELETE /api/v2/rules/manual/<rule_key>.

        Returns True if deleted, False if already absent (404).
        """
        encoded = quote(rule_key, safe="/")
        response = self._client.delete(f"/api/v2/rules/manual/{encoded}")
        if response.status_code == 404:
            return False
        if response.status_code not in (200, 204):
            raise DockFlareError(
                f"DockFlare DELETE /api/v2/rules/manual/{rule_key} returned "
                f"HTTP {response.status_code}: {response.text[:200]}"
            )
        return True
