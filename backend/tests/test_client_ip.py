import sys
from pathlib import Path

from fastapi import Request

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.client_ip import get_edge_authenticated_client_ip


def _request(
    client_ip: str | None = "198.51.100.10",
    headers: dict[str, str] | None = None,
    *,
    authenticated: bool = False,
    state_ip: str | None = None,
) -> Request:
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/growth/events",
        "headers": [(key.lower().encode(), value.encode()) for key, value in (headers or {}).items()],
        "query_string": b"",
        "client": (client_ip, 12345) if client_ip else None,
        "server": ("lytio.test", 80),
    }
    if authenticated:
        scope["state"] = {
            "edge_origin_authenticated": True,
            "edge_authenticated_client_ip": state_ip,
        }
    return Request(scope)


def test_authenticated_ipv4_state_is_used():
    request = _request(
        "10.0.0.2",
        {"CF-Connecting-IP": "203.0.113.4"},
        authenticated=True,
        state_ip="203.0.113.4",
    )
    assert get_edge_authenticated_client_ip(request) == "203.0.113.4"


def test_authenticated_ipv6_state_is_used():
    request = _request(
        "2001:db8:100::2",
        {"CF-Connecting-IP": "2001:db8:200::7"},
        authenticated=True,
        state_ip="2001:db8:200::7",
    )
    assert get_edge_authenticated_client_ip(request) == "2001:db8:200::7"


def test_unauthenticated_requests_ignore_every_forwarded_header():
    request = _request(
        "198.51.100.10",
        {
            "CF-Connecting-IP": "203.0.113.1",
            "X-Forwarded-For": "203.0.113.2",
            "X-Real-IP": "203.0.113.3",
        },
    )
    assert get_edge_authenticated_client_ip(request) == "198.51.100.10"


def test_authenticated_state_missing_cf_ip_falls_back_to_authenticated_peer():
    request = _request(
        "10.0.0.2",
        {},
        authenticated=True,
        state_ip=None,
    )
    assert get_edge_authenticated_client_ip(request) == "10.0.0.2"


def test_invalid_authenticated_state_ip_falls_back_to_authenticated_peer():
    request = _request(
        "10.0.0.2",
        {"CF-Connecting-IP": "not-an-ip"},
        authenticated=True,
        state_ip="not-an-ip",
    )
    assert get_edge_authenticated_client_ip(request) == "10.0.0.2"


def test_missing_asgi_client_uses_safe_unknown_identity():
    request = _request(None, authenticated=True, state_ip="203.0.113.4")
    assert get_edge_authenticated_client_ip(request) == "203.0.113.4"
