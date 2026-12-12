import secrets as python_secrets
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.edge_origin import (
    EDGE_ORIGIN_AUTH_HEADER,
    EdgeOriginAuthMiddleware,
    normalize_host,
    parse_edge_origin_secrets,
    parse_public_hosts,
)


def _valid_secret() -> str:
    return python_secrets.token_hex(32)


def _middleware(**kwargs) -> EdgeOriginAuthMiddleware:
    defaults = {
        "secrets": (_valid_secret(),),
        "allowed_hosts": ("testserver",),
    }
    defaults.update(kwargs)
    return EdgeOriginAuthMiddleware(None, **defaults)


def _app(route_calls: list[str]) -> FastAPI:
    app = FastAPI()

    @app.get("/protected")
    async def protected():
        route_calls.append("protected")
        return JSONResponse({"ok": True})

    @app.get("/health")
    async def health():
        route_calls.append("health")
        return JSONResponse({"status": "ok"})

    @app.get("/api/config/ai-policy")
    async def policy():
        route_calls.append("policy")
        return JSONResponse({"ok": True})

    @app.options("/protected")
    async def preflight():
        route_calls.append("preflight")
        return JSONResponse({"ok": True})

    return app


def test_parse_edge_origin_secrets_accepts_active_and_previous_secrets():
    current = _valid_secret()
    previous = _valid_secret()
    assert parse_edge_origin_secrets(f"{current},{previous}") == (current, previous)


def test_parse_edge_origin_secrets_rejects_empty_short_and_duplicate_config():
    valid = _valid_secret()
    assert parse_edge_origin_secrets("") == ()
    assert parse_edge_origin_secrets("   ") == ()
    for value in ["short", f"{valid},{valid}"]:
        try:
            parse_edge_origin_secrets(value)
        except ValueError:
            continue
        raise AssertionError("invalid secret config accepted")


def test_parse_public_hosts_normalizes_and_rejects_invalid_config():
    assert parse_public_hosts("API.Lytio.co, testserver") == ("api.lytio.co", "testserver")
    try:
        parse_public_hosts("api.lytio.co,api.lytio.co")
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate host config accepted")


def test_normalize_host_removes_port_and_rejects_invalid_forms():
    assert normalize_host("API.Lytio.co") == "api.lytio.co"
    assert normalize_host("api.lytio.co:443") == "api.lytio.co"
    for value in ["", "  ", "api.lytio.co/path", "api.lytio.co:not-a-port", "user@api.lytio.co"]:
        try:
            normalize_host(value)
        except ValueError:
            continue
        raise AssertionError("invalid host accepted")


def _client(middleware: EdgeOriginAuthMiddleware) -> TestClient:
    app = FastAPI()

    @app.get("/protected")
    async def protected():
        return JSONResponse({"ok": True})

    @app.get("/health")
    async def health():
        return JSONResponse({"status": "ok"})

    @app.get("/api/config/ai-policy")
    async def policy():
        return JSONResponse({"ok": True})

    @app.options("/protected")
    async def preflight():
        return JSONResponse({"ok": True})

    middleware.app = app
    return TestClient(middleware)


def test_correct_secret_and_cf_ip_reach_protected_route():
    middleware = _middleware(secrets=(_valid_secret(),), allowed_hosts=("testserver",))
    client = _client(middleware)
    headers = {
        EDGE_ORIGIN_AUTH_HEADER: middleware.secrets[0],
        "CF-Connecting-IP": "203.0.113.10",
    }
    assert client.get("/protected", headers=headers).status_code == 200


def test_missing_or_incorrect_secret_is_rejected_without_route_call():
    middleware = _middleware(secrets=(_valid_secret(),), allowed_hosts=("testserver",))
    client = _client(middleware)
    valid_cf = {"CF-Connecting-IP": "203.0.113.10"}
    for headers in [{}, {EDGE_ORIGIN_AUTH_HEADER: "not-the-secret", **valid_cf}]:
        response = client.get("/protected", headers=headers)
        assert response.status_code == 403
        assert response.json() == {"detail": "Origin authentication required"}


def test_duplicate_or_whitespace_auth_headers_cannot_bypass():
    middleware = _middleware(secrets=(_valid_secret(),), allowed_hosts=("testserver",))
    client = _client(middleware)
    secret = middleware.secrets[0]
    for values in [[secret, secret], [f" {secret} "], [f"{secret}\t"]]:
        headers = [(EDGE_ORIGIN_AUTH_HEADER, value) for value in values]
        headers.append(("CF-Connecting-IP", "203.0.113.10"))
        assert client.get("/protected", headers=headers).status_code == 403


def test_missing_invalid_or_duplicate_cf_connecting_ip_fails_closed():
    middleware = _middleware(secrets=(_valid_secret(),), allowed_hosts=("testserver",))
    client = _client(middleware)
    auth = {EDGE_ORIGIN_AUTH_HEADER: middleware.secrets[0]}
    for value in ["", "not-an-ip", "203.0.113.1, 203.0.113.2", " 203.0.113.1 "]:
        headers = {**auth}
        if value:
            headers["CF-Connecting-IP"] = value
        assert client.get("/protected", headers=headers).status_code == 403
    headers = [
        (EDGE_ORIGIN_AUTH_HEADER, middleware.secrets[0]),
        ("CF-Connecting-IP", "203.0.113.1"),
        ("CF-Connecting-IP", "203.0.113.2"),
    ]
    assert client.get("/protected", headers=headers).status_code == 403


def test_default_railway_host_and_unknown_host_are_rejected():
    middleware = _middleware(secrets=(_valid_secret(),), allowed_hosts=("testserver",))
    client = _client(middleware)
    headers = {
        EDGE_ORIGIN_AUTH_HEADER: middleware.secrets[0],
        "CF-Connecting-IP": "203.0.113.10",
    }
    for host in ["lytio-production.up.railway.app", "unknown.example", "API.Lytio.co:80"]:
        response = client.get("/protected", headers={**headers, "Host": host})
        assert response.status_code == 403


def test_forwarded_host_cannot_override_real_host():
    middleware = _middleware(secrets=(_valid_secret(),), allowed_hosts=("testserver",))
    client = _client(middleware)
    headers = {
        EDGE_ORIGIN_AUTH_HEADER: middleware.secrets[0],
        "CF-Connecting-IP": "203.0.113.10",
        "X-Forwarded-Host": "api.lytio.co",
        "Host": "lytio-production.up.railway.app",
    }
    assert client.get("/protected", headers=headers).status_code == 403


def test_missing_or_duplicate_real_host_fails_closed():
    middleware = _middleware(secrets=(_valid_secret(),), allowed_hosts=("testserver",))
    client = _client(middleware)
    base = [
        (EDGE_ORIGIN_AUTH_HEADER, middleware.secrets[0]),
        ("CF-Connecting-IP", "203.0.113.10"),
    ]
    for host_headers in [[], [("Host", "testserver"), ("Host", "testserver")]]:
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/protected",
            "headers": [tuple(header) for header in base + host_headers],
        }
        try:
            middleware._validate_host(scope)
        except ValueError:
            continue
        raise AssertionError("missing or duplicate Host was accepted")


def test_exact_exemptions_are_limited():
    middleware = _middleware(secrets=(_valid_secret(),), allowed_hosts=("testserver",))
    client = _client(middleware)
    assert client.get("/health").status_code == 200
    assert client.get("/api/config/ai-policy").status_code == 200
    preflight = client.options(
        "/protected",
        headers={"Origin": "https://www.lytio.co", "Access-Control-Request-Method": "GET"},
    )
    assert preflight.status_code == 200

    for method, path in [("POST", "/health"), ("GET", "/api/config/ai-policy/extra"), ("GET", "/health/")]:
        assert client.request(method, path).status_code == 403
    assert client.options("/protected").status_code == 403


def test_production_missing_secrets_fail_closed():
    middleware = _middleware(secrets=(), allowed_hosts=("testserver",))
    client = _client(middleware)
    response = client.get(
        "/protected",
        headers={"CF-Connecting-IP": "203.0.113.10"},
    )
    assert response.status_code == 403
