import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("DEEPSEEK_API_KEY", "test-only-import")

from app.api.deps import require_admin
from app.api import deps
from app.main import app
from app.models.user import User
from app.schemas.auth import RegisterRequest


class HTTPError:
    def __init__(self, status_code: int):
        self.status_code = status_code


def user(email: str, *, is_admin: bool = False) -> User:
    result = User(name="User", email=email, hashed_password="x")
    result.is_admin = is_admin
    return result


async def expect_forbidden(candidate: User):
    try:
        await require_admin(candidate)
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 403
    else:
        raise AssertionError("expected admin authorization to fail")


def test_admin_email_allowlist_does_not_grant_runtime_admin():
    asyncio.run(expect_forbidden(user("owner@lytio.co", is_admin=False)))


def test_database_flag_grants_admin():
    admin = user("admin@example.com", is_admin=True)
    assert asyncio.run(require_admin(admin)).id == admin.id


def test_revoked_admin_flag_is_rejected():
    revoked = user("revoked@example.com", is_admin=True)
    revoked.is_admin = False
    asyncio.run(expect_forbidden(revoked))


def test_registration_schema_cannot_request_admin():
    assert "is_admin" not in RegisterRequest.model_fields
    assert "admin" not in RegisterRequest.model_fields


def test_admin_routes_use_server_side_require_admin():
    admin_dependencies = []
    stack = list(app.routes)
    while stack:
        route = stack.pop()
        if hasattr(route, "original_router"):
            stack.extend(route.original_router.routes)
        elif hasattr(route, "routes"):
            stack.extend(route.routes)
        elif hasattr(route, "dependant"):
            dependencies = [call for call in route.dependant.dependencies if call.call is deps.require_admin]
            if dependencies:
                admin_dependencies.append(route.path)
    assert "/api/admin/feedback" in admin_dependencies
    assert "/api/admin/feedback/{feedback_id}" in admin_dependencies
    assert "/api/admin/analytics/summary" in admin_dependencies
    assert "/api/admin/releases" in admin_dependencies
    assert "/api/admin/releases/{release_id}" in admin_dependencies
