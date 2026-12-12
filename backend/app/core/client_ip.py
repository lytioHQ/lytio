"""Authenticated client-IP lookup for the edge-authenticated request path."""

from __future__ import annotations

import ipaddress

from fastapi import Request


def get_edge_authenticated_client_ip(request: Request) -> str:
    """Return the Edge Origin Middleware-authenticated client IP.

    Forwarding headers are never read here. The middleware stores a canonical,
    validated IP only after origin authentication succeeds. If a caller is not
    authenticated, the direct ASGI peer is the only fallback and no forwarding
    header can change the rate-limit identity.
    """
    state = getattr(request.state, "_state", {}) or {}
    if not state.get("edge_origin_authenticated"):
        return request.client.host if request.client else "unknown"

    authenticated_ip = state.get("edge_authenticated_client_ip")
    try:
        return str(ipaddress.ip_address(authenticated_ip))
    except (TypeError, ValueError):
        return request.client.host if request.client else "unknown"
