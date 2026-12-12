import os
import secrets as python_secrets
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

if not os.getenv("DATABASE_URL"):
    raise RuntimeError("DATABASE_URL must point at the isolated PostgreSQL 18 test database")

os.environ["APP_ENV"] = "production"
os.environ.setdefault("JWT_SECRET", "edge-origin-integration-secret")
os.environ.setdefault("DEEPSEEK_API_KEY", "test-only-import")
os.environ["EDGE_ORIGIN_AUTH_SECRETS"] = python_secrets.token_hex(32)
os.environ["PUBLIC_API_HOSTS"] = "testserver"

from app.main import app
from app.core.edge_origin import EDGE_ORIGIN_AUTH_HEADER


def _edge_headers() -> dict[str, str]:
    return {
        EDGE_ORIGIN_AUTH_HEADER: os.environ["EDGE_ORIGIN_AUTH_SECRETS"],
        "CF-Connecting-IP": "203.0.113.10",
    }


def test_production_middleware_blocks_unauthenticated_business_routes():
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/config/ai-policy").status_code == 200
        unauthenticated = client.get("/api/config/features")
        assert unauthenticated.status_code == 403
        assert unauthenticated.json() == {"detail": "Origin authentication required"}


def test_production_middleware_accepts_authenticated_business_routes():
    with TestClient(app) as client:
        response = client.get("/api/config/features", headers=_edge_headers())
        assert response.status_code == 200
        assert "flags" in response.json()


def test_production_middleware_rejects_railway_default_host():
    with TestClient(app) as client:
        response = client.get(
            "/api/config/features",
            headers={**_edge_headers(), "Host": "lytio-production.up.railway.app"},
        )
        assert response.status_code == 403
