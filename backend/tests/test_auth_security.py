import os
import secrets
import subprocess
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
APP_ENV = "APP_ENV"
JWT_SECRET = "JWT_SECRET"


def _run_python(code: str, env_overrides: dict[str, str | None]):
    env = os.environ.copy()
    env["DEEPSEEK_API_KEY"] = "test-only-import"
    for key, value in env_overrides.items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-c", code],
        cwd=BACKEND_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )


def _assert_production_rejects(secret_env: dict[str, str | None], expected_absent: str | None = None):
    code = "from app.main import app\n"
    result = _run_python(code, {APP_ENV: "production", JWT_SECRET: None, **secret_env})
    assert result.returncode != 0, f"production accepted invalid JWT config: {result.stdout}"
    output = result.stdout + result.stderr
    assert "JWT_SECRET must be set to a strong non-default value in production." in output
    if expected_absent:
        assert expected_absent not in output


def test_production_missing_jwt_secret_fails_closed():
    _assert_production_rejects({})


def test_production_empty_jwt_secret_fails_closed():
    _assert_production_rejects({JWT_SECRET: ""}, expected_absent="")


def test_production_known_development_jwt_secret_fails_closed():
    known_development_secret = "dev-secret-change-in-production"
    _assert_production_rejects(
        {JWT_SECRET: known_development_secret},
        expected_absent=known_development_secret,
    )


def test_production_documented_example_secret_fails_closed():
    example_secret = "change-me-to-a-random-string"
    _assert_production_rejects({JWT_SECRET: example_secret}, expected_absent=example_secret)


def test_production_valid_jwt_secret_roundtrips_without_exposing_token():
    valid_secret = "test-" + secrets.token_urlsafe(48)
    code = """
from app.main import app
from app.services.auth_service import create_access_token, decode_access_token
user_id = decode_access_token(create_access_token(424242))
assert user_id == 424242
print("VALID_JWT_ROUNDTRIP")
"""
    result = _run_python(code, {APP_ENV: "production", JWT_SECRET: valid_secret})
    assert result.returncode == 0, result.stdout + result.stderr
    assert "VALID_JWT_ROUNDTRIP" in result.stdout
    assert valid_secret not in result.stdout + result.stderr


def test_development_explicit_default_is_isolated_and_usable():
    code = """
from app.main import app
from app.services.auth_service import create_access_token, decode_access_token
user_id = decode_access_token(create_access_token(424243))
assert user_id == 424243
print("DEVELOPMENT_JWT_ROUNDTRIP")
"""
    result = _run_python(code, {APP_ENV: "development", JWT_SECRET: None})
    assert result.returncode == 0, result.stdout + result.stderr
    assert "DEVELOPMENT_JWT_ROUNDTRIP" in result.stdout
