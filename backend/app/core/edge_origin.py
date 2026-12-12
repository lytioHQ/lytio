"""Cloudflare-origin authentication for production business requests.

Railway's public edge overwrites forwarding headers, but private-network callers
do not pass through that cleanup and Railway does not publish a stable socket
peer CIDR. This middleware therefore trusts a secret injected by Cloudflare,
not a TCP-peer range, before accepting Cloudflare's client IP.
"""

from __future__ import annotations

import ipaddress
import os
import re
import secrets
from urllib.parse import urlsplit

from fastapi.responses import JSONResponse

from app.core.logging_config import logger


EDGE_ORIGIN_AUTH_HEADER = "x-lytio-origin-auth"
_SECRET_RE = re.compile(r"^[A-Za-z0-9_-]{43,}$")
_HOST_RE = re.compile(r"^[a-z0-9.-]+$")


def parse_edge_origin_secrets(raw: str | None = None) -> tuple[str, ...]:
    value = os.getenv("EDGE_ORIGIN_AUTH_SECRETS", "") if raw is None else raw
    if value is None or not value.strip():
        return ()

    parsed: list[str] = []
    for item in value.split(","):
        secret = item.strip()
        if not secret:
            raise ValueError("EDGE_ORIGIN_AUTH_SECRETS contains an empty secret")
        if not _SECRET_RE.fullmatch(secret):
            raise ValueError("EDGE_ORIGIN_AUTH_SECRETS contains an invalid secret format")
        if secret in parsed:
            raise ValueError("EDGE_ORIGIN_AUTH_SECRETS contains a duplicate secret")
        parsed.append(secret)
    return tuple(parsed)


def normalize_host(value: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError("Invalid Host header")
    if any(ord(char) < 33 or ord(char) > 126 for char in value):
        raise ValueError("Invalid Host header")
    if "@" in value or "/" in value or "\\" in value or "?" in value or "#" in value:
        raise ValueError("Invalid Host header")

    parsed = urlsplit(f"http://{value}")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Invalid Host header")
    if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        raise ValueError("Invalid Host header")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Invalid Host header port") from exc
    if port not in (None, 443):
        raise ValueError("Only the HTTPS port is allowed")

    hostname = (parsed.hostname or "").lower().rstrip(".")
    if not hostname or not _HOST_RE.fullmatch(hostname):
        raise ValueError("Invalid Host header")
    return hostname


def parse_public_hosts(raw: str | None = None) -> tuple[str, ...]:
    value = os.getenv("PUBLIC_API_HOSTS", "api.lytio.co") if raw is None else raw
    if value is None or not value.strip():
        raise ValueError("PUBLIC_API_HOSTS must not be empty")

    hosts: list[str] = []
    for item in value.split(","):
        host = normalize_host(item.strip())
        if host in hosts:
            raise ValueError("PUBLIC_API_HOSTS contains a duplicate host")
        hosts.append(host)
    if not hosts:
        raise ValueError("PUBLIC_API_HOSTS must contain at least one host")
    return tuple(hosts)


class EdgeOriginAuthMiddleware:
    """Fail-closed origin authentication for non-exempt business requests."""

    def __init__(
        self,
        app,
        *,
        secrets: tuple[str, ...] | None = None,
        allowed_hosts: tuple[str, ...] | None = None,
    ) -> None:
        self.app = app
        self.secrets = parse_edge_origin_secrets() if secrets is None else tuple(secrets)
        self.allowed_hosts = parse_public_hosts() if allowed_hosts is None else tuple(allowed_hosts)

    def _header_values(self, scope, name: str) -> list[str]:
        target = name.encode("latin-1").lower()
        return [
            value.decode("latin-1")
            for header_name, value in scope.get("headers", [])
            if header_name.lower() == target
        ]

    def _is_cors_preflight(self, scope) -> bool:
        if scope.get("type") != "http" or scope.get("method") != "OPTIONS":
            return False
        origin = self._header_values(scope, "origin")
        request_method = self._header_values(scope, "access-control-request-method")
        return len(origin) == 1 and bool(origin[0]) and len(request_method) == 1 and bool(request_method[0])

    def _is_exempt(self, scope) -> bool:
        if self._is_cors_preflight(scope):
            return True
        method = scope.get("method")
        path = scope.get("path")
        return (method, path) in {
            ("GET", "/health"),
            ("GET", "/api/config/ai-policy"),
        }

    def _validate_host(self, scope) -> str:
        values = self._header_values(scope, "host")
        if len(values) != 1:
            raise ValueError("missing_or_duplicate_host")
        host = normalize_host(values[0])
        if host not in self.allowed_hosts:
            raise ValueError("host_not_allowed")
        return host

    def _validate_secret(self, scope) -> None:
        values = self._header_values(scope, EDGE_ORIGIN_AUTH_HEADER)
        if len(values) != 1:
            raise ValueError("missing_or_duplicate_origin_auth")
        supplied = values[0]
        if supplied != supplied.strip() or not supplied:
            raise ValueError("invalid_origin_auth_format")
        if not any(
            secrets.compare_digest(supplied.encode("utf-8"), candidate.encode("utf-8"))
            for candidate in self.secrets
        ):
            raise ValueError("invalid_origin_auth")

    def _validate_client_ip(self, scope) -> str:
        values = self._header_values(scope, "cf-connecting-ip")
        if len(values) != 1:
            raise ValueError("missing_or_duplicate_client_ip")
        value = values[0]
        if value != value.strip() or "," in value:
            raise ValueError("invalid_client_ip_format")
        try:
            client_ip = ipaddress.ip_address(value)
        except ValueError as exc:
            raise ValueError("invalid_client_ip") from exc
        return str(client_ip)

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http" or self._is_exempt(scope):
            await self.app(scope, receive, send)
            return

        try:
            self._validate_host(scope)
            self._validate_secret(scope)
            client_ip = self._validate_client_ip(scope)
        except ValueError:
            logger.warning(
                "edge_origin_auth_rejected",
                extra={"event": "edge_origin_auth", "reason": "rejected"},
            )
            response = JSONResponse(
                status_code=403,
                content={"detail": "Origin authentication required"},
            )
            await response(scope, receive, send)
            return

        state = scope.setdefault("state", {})
        state["edge_origin_authenticated"] = True
        state["edge_authenticated_client_ip"] = client_ip
        await self.app(scope, receive, send)
