import asyncio
import os
import subprocess
import sys
import urllib.parse
from pathlib import Path

import asyncpg

BACKEND_ROOT = Path(__file__).resolve().parent.parent


def _database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL must point at the isolated PostgreSQL 18 test database")
    return url


def _target_url(name: str):
    parsed = urllib.parse.urlsplit(_database_url())
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, f"/{name}", parsed.query, parsed.fragment))


async def _mark_failed(url: str):
    conn = await asyncpg.connect(url)
    try:
        await conn.execute(
            "update schema_migrations set status='failed', error='controlled test failure' where filename='001_analysis_run_verification.sql'"
        )
    finally:
        await conn.close()


def test_failed_migration_report_does_not_raise_keyerror():
    url = _target_url("lytio_phase20c_a_r1_empty")
    asyncio.run(_mark_failed(url))
    env = os.environ.copy()
    env["DATABASE_URL"] = url
    env["DB_BACKUP_CONFIRMED"] = "true"
    result = subprocess.run(
        [sys.executable, "-X", "utf8", str(BACKEND_ROOT / "migrations" / "migrate.py")],
        cwd=BACKEND_ROOT,
        env=env,
        text=True,
        capture_output=True,
        timeout=120,
    )
    assert result.returncode == 5
    assert "MIGRATION_FAILED_PREVIOUSLY" in result.stdout
    assert "controlled test failure" in result.stdout
    assert "KeyError" not in result.stdout
    assert "KeyError" not in result.stderr
