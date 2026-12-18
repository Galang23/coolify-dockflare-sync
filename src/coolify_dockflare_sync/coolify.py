"""Read-only client for the Coolify v1 API."""

from __future__ import annotations

import base64
import binascii
from typing import Any, Mapping
from urllib.parse import urlsplit

import httpx

from coolify_dockflare_sync.config import ServerTarget


class CoolifyError(Exception):
    """Raised when the Coolify API returns an error or unexpected payload."""


def _parse_fqdn_item(value: str) -> tuple[str, str | None] | None:
    """Extract (hostname, scheme) from a Coolify fqdn entry."""
    raw = value.strip()
    if not raw:
        return None
    explicit_scheme: str | None = None
    if "://" in raw:
        scheme_part = raw.split("://", 1)[0].strip().lower()
        if scheme_part in ("http", "https"):
            explicit_scheme = scheme_part
        target = raw
    else:
        target = "//" + raw
    netloc = urlsplit(target).netloc
    host = netloc.split("@")[-1].split(":")[0]
    host = host.strip().strip(".").lower()
    if not host:
        return None
    return host, explicit_scheme


def parse_fqdn_entries(fqdn: Any) -> list[tuple[str, str | None]]:
    """Extract (hostname, scheme) pairs from a Coolify fqdn string or list."""
    if not fqdn:
        return []
    if isinstance(fqdn, str):
        parts = fqdn.split(",")
    elif isinstance(fqdn, list):
        parts = []
        for item in fqdn:
            parts.extend(str(item).split(","))
    else:
        return []
    entries: list[tuple[str, str | None]] = []
    for part in parts:
        parsed = _parse_fqdn_item(part)
        if parsed is not None:
            entries.append(parsed)
    return entries


def parse_fqdn(fqdn: Any) -> set[str]:
    """Extract bare hostnames from a Coolify fqdn string or list."""
    return {host for host, _ in parse_fqdn_entries(fqdn)}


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


def _extract_server_identifiers(resource: dict[str, Any]) -> tuple[str, ...]:
    """Return lowercased server identifiers (name, uuid, ip) from a Coolify resource."""
    dest = resource.get("destination")
    server = dest.get("server") if isinstance(dest, dict) else None
    if not isinstance(server, dict):
        server = resource.get("server")
    if not isinstance(server, dict):
        return ()
    identifiers: list[str] = []
    for field in ("name", "uuid", "ip"):
        val = server.get(field)
        if isinstance(val, str) and val.strip():
            identifiers.append(val.strip().lower())
    return tuple(identifiers)


def _resolve_server_target(
    resource: dict[str, Any],
    fallback_resource: dict[str, Any] | None,
    default_service: str,
    default_https_service: str | None,
    server_targets: Mapping[str, ServerTarget] | None,
) -> tuple[str, str | None]:
    """Pick (http_service, https_service) for the resource's Coolify server."""
    if server_targets:
        identifiers = _extract_server_identifiers(resource)
        if not identifiers and fallback_resource is not None:
            identifiers = _extract_server_identifiers(fallback_resource)
        for key in identifiers:
            if key in server_targets:
                target = server_targets[key]
                return target.http_service, target.https_service
    return default_service, default_https_service


def _rewrite_service_for_scheme(
    base_service: str,
    https_service: str | None,
    scheme: str | None,
    *,
    auto_scheme: bool,
) -> str:
    """Adapt origin URL to match the Coolify domain scheme (http vs https)."""
    if not auto_scheme or scheme is None:
        return base_service

    parsed = urlsplit(base_service)
    host = parsed.hostname
    if not host:
        return base_service
    host_fmt = f"[{host}]" if ":" in host else host

    if scheme == "https":
        if https_service:
            return https_service
        if parsed.scheme == "https":
            return base_service
        if parsed.scheme == "http" and parsed.port in (None, 80):
            return f"https://{host_fmt}:443{parsed.path}"
        return base_service

    if scheme == "http":
        if parsed.scheme == "https" and parsed.port in (None, 443):
            return f"http://{host_fmt}:80{parsed.path}"
        return base_service

    return base_service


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

    def get_desired_routes(
        self,
        default_service: str,
        *,
        https_service: str | None = None,
        server_targets: Mapping[str, ServerTarget] | None = None,
        auto_scheme: bool = True,
    ) -> dict[str, str]:
        """Return hostname -> target_service mapping across all apps and services."""
        routes: dict[str, str] = {}

        def _add_routes(
            resource: dict[str, Any],
            parent_service: dict[str, Any] | None = None,
            parent_label_target: str = "",
        ) -> None:
            explicit_target = extract_target_service(resource, parent_label_target)
            base_http, base_https = _resolve_server_target(
                resource,
                parent_service,
                default_service,
                https_service,
                server_targets,
            )
            for host, scheme in parse_fqdn_entries(resource.get("fqdn")):
                if explicit_target:
                    routes[host] = explicit_target
                else:
                    routes[host] = _rewrite_service_for_scheme(
                        base_http,
                        base_https,
                        scheme,
                        auto_scheme=auto_scheme,
                    )

        for app in self.get_applications():
            if isinstance(app, dict):
                _add_routes(app)

        for service in self.get_services():
            if not isinstance(service, dict):
                continue
            service_label_target = extract_target_service(service, "")
            svc_apps = service.get("applications", [])
            if not isinstance(svc_apps, list):
                continue
            for svc_app in svc_apps:
                if isinstance(svc_app, dict):
                    _add_routes(svc_app, service, service_label_target)

        return routes
