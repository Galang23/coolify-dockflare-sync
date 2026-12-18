"""Read-only client for the Coolify v1 API."""

from __future__ import annotations

import base64
import binascii
from typing import Any
from urllib.parse import urlsplit

import httpx


class CoolifyError(Exception):
    """Raised when the Coolify API returns an error or unexpected payload."""


def _to_hostname(value: str) -> str | None:
    """Extract a normalized bare hostname from a URL or host string."""
    value = value.strip()
    if not value:
        return None
    if "://" not in value:
        value = "//" + value
    netloc = urlsplit(value).netloc
    host = netloc.split("@")[-1].split(":")[0]
    host = host.strip().strip(".").lower()
    return host or None


def parse_fqdn(fqdn: Any) -> set[str]:
    """Extract bare hostnames from a Coolify fqdn string or list."""
    if not fqdn:
        return set()
    if isinstance(fqdn, str):
        parts = fqdn.split(",")
    elif isinstance(fqdn, list):
        parts = []
        for item in fqdn:
            parts.extend(str(item).split(","))
    else:
        return set()
    return {host for part in parts if (host := _to_hostname(part))}


def _decode_custom_labels(raw: Any) -> str:
    """Return custom_labels text, decoding base64 if Coolify encoded it."""
    if not isinstance(raw, str):
        return ""
    text = raw.strip()
    if not text:
        return ""
    if "=" in text or "\n" in text:
        return text
    try:
        decoded = base64.b64decode(text, validate=True).decode("utf-8")
        return decoded
    except (binascii.Error, UnicodeDecodeError):
        return text


def extract_target_service(
    resource: dict[str, Any], default_service: str
) -> str:
    """Resolve dynamic target service from Coolify labels or fall back to default."""
    labels_text = _decode_custom_labels(resource.get("custom_labels"))
    for line in labels_text.splitlines():
        stripped = line.strip().lstrip("-").strip().strip("\"'")
        if stripped.startswith("dockflare.service="):
            candidate = stripped.split("=", 1)[1].strip().strip("\"'")
            if candidate:
                return candidate
    return default_service


class CoolifyClient:
    """Read-only client for the Coolify v1 API."""

    def __init__(self, base_url: str, token: str, timeout: float = 30.0) -> None:
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
            },
            timeout=timeout,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "CoolifyClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _get_list(self, path: str, label: str) -> list[dict[str, Any]]:
        response = self._client.get(path)
        if response.status_code != 200:
            raise CoolifyError(
                f"Coolify API returned HTTP {response.status_code}: "
                f"{response.text[:200]}"
            )
        data = response.json()
        if not isinstance(data, list):
            raise CoolifyError(f"Coolify API did not return a list of {label}")
        return data

    def get_applications(self) -> list[dict[str, Any]]:
        """Fetch all applications from Coolify."""
        return self._get_list("/api/v1/applications", "apps")

    def get_services(self) -> list[dict[str, Any]]:
        """Fetch all services from Coolify."""
        return self._get_list("/api/v1/services", "services")

    def get_desired_routes(self, default_service: str) -> dict[str, str]:
        """Return hostname -> target_service mapping across all apps and services."""
        routes: dict[str, str] = {}
        for app in self.get_applications():
            if not isinstance(app, dict):
                continue
            target = extract_target_service(app, default_service)
            for host in parse_fqdn(app.get("fqdn")):
                routes[host] = target

        for service in self.get_services():
            if not isinstance(service, dict):
                continue
            service_target = extract_target_service(service, default_service)
            svc_apps = service.get("applications", [])
            if not isinstance(svc_apps, list):
                continue
            for svc_app in svc_apps:
                if not isinstance(svc_app, dict):
                    continue
                target = extract_target_service(svc_app, service_target)
                for host in parse_fqdn(svc_app.get("fqdn")):
                    routes[host] = target

        return routes
