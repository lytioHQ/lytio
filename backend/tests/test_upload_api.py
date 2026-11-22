import asyncio
import io
import os
import secrets as python_secrets
import sys
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

if not os.getenv("DATABASE_URL"):
    raise RuntimeError("DATABASE_URL must point at the isolated PostgreSQL 18 test database")

os.environ.setdefault("APP_ENV", "production")
os.environ.setdefault("JWT_SECRET", "upload-api-local-test-secret")
os.environ.setdefault("DEEPSEEK_API_KEY", "test-only-import")
os.environ["UPLOAD_STORAGE_ROOT"] = str(BACKEND_ROOT / "test-uploads-phase9")
os.environ["EDGE_ORIGIN_AUTH_SECRETS"] = python_secrets.token_hex(32)
os.environ["PUBLIC_API_HOSTS"] = "testserver"
Path(os.environ["UPLOAD_STORAGE_ROOT"]).mkdir(parents=True, exist_ok=True)

from app.main import app
from app.core.edge_origin import EDGE_ORIGIN_AUTH_HEADER


def _edge_headers() -> dict[str, str]:
    return {
        EDGE_ORIGIN_AUTH_HEADER: os.environ["EDGE_ORIGIN_AUTH_SECRETS"],
        "CF-Connecting-IP": "203.0.113.10",
    }


def _client():
    return TestClient(app)


def _register(client: TestClient):
    email = f"upload-api-{uuid.uuid4().hex[:12]}@example.com"
    password = "UploadApi-" + uuid.uuid4().hex[:16]
    response = client.post("/api/auth/register", headers=_edge_headers(), json={"name": "Upload API", "email": email, "password": password})
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    return email, {**_edge_headers(), "Authorization": f"Bearer {token}"}


def test_upload_contract_storage_permissions_and_parsing():
    workbook_path = BACKEND_ROOT / "storage" / "uploads" / "9998" / "A_standard_sales.xlsx"
    content = workbook_path.read_bytes()
    with _client() as client:
        _email, headers = _register(client)

        unauthorized = client.post("/api/upload", files={"file": ("sales.xlsx", io.BytesIO(content), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
        assert unauthorized.status_code == 403

        uploaded = client.post(
            "/api/upload",
            headers=headers,
            files={"file": ("sales.xlsx", io.BytesIO(content), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert uploaded.status_code == 200, uploaded.text
        body = uploaded.json()
        assert body["original_filename"] == "sales.xlsx"
        assert body["file_size"] == len(content)
        assert body["status"] == "uploaded"
        saved_filename = body["saved_filename"]

        project = client.post(
            "/api/projects",
            headers=headers,
            json={"title": "Upload API E2E", "industry": "sales", "language": "zh"},
        )
        assert project.status_code == 201, project.text
        project_id = project.json()["id"]
        linked = client.patch(
            f"/api/projects/{project_id}/file",
            headers=headers,
            json={"original_filename": "sales.xlsx", "saved_filename": saved_filename},
        )
        assert linked.status_code in (200, 204), linked.text

        stored_candidates = list(Path(os.environ["UPLOAD_STORAGE_ROOT"]).rglob(saved_filename))
        assert len(stored_candidates) == 1, stored_candidates
        stored = stored_candidates[0]
        assert stored.read_bytes() == content

        extract = client.post("/api/workbook/extract", headers=headers, json={"saved_filename": saved_filename})
        assert extract.status_code == 200, extract.text
        semantic = client.post("/api/workbook/semantic", headers=headers, json={"saved_filename": saved_filename})
        assert semantic.status_code == 200, semantic.text
        unsafe_names = ["../sales.xlsx", "..\\sales.xlsx", "foo/bar.xlsx", "foo%2fbar.xlsx"]
        for filename in unsafe_names:
            response = client.post(
                "/api/upload",
                headers=headers,
                files={"file": (filename, io.BytesIO(b"workbook"), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            )
            assert response.status_code in (400, 403), (filename, response.text)
            assert response.status_code != 500

        unsupported = client.post(
            "/api/upload",
            headers=headers,
            files={"file": ("data.csv", io.BytesIO(b"a,b\n1,2"), "text/csv")},
        )
        assert unsupported.status_code == 400
        assert "Only .xlsx and .xls" in unsupported.json()["detail"]
        _other_email, other_headers = _register(client)
        response = client.post("/api/workbook/extract", headers=other_headers, json={"saved_filename": saved_filename})
        assert response.status_code == 404
