import asyncio
import hashlib
import os
import pathlib
import subprocess
import sys
import urllib.parse
from pathlib import Path

import asyncpg

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.core.database import Base


def _database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL must point at the isolated PostgreSQL 18 test database")
    return url


def _server_database_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, "/postgres", parsed.query, parsed.fragment))


def _target_name(url: str) -> str:
    return urllib.parse.urlsplit(url).path.lstrip("/")


async def _reset_database(url: str, name: str):
    conn = await asyncpg.connect(_server_database_url(url))
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{name}"')
        await conn.execute(f'CREATE DATABASE "{name}"')
    finally:
        await conn.close()


async def _table_columns(conn):
    rows = await conn.fetch(
        """
        select table_name, column_name
        from information_schema.columns
        where table_schema = 'public'
        """,
    )
    result = {}
    for row in rows:
        result.setdefault(row["table_name"], set()).add(row["column_name"])
    return result


def test_empty_postgresql_18_database_can_run_full_migration_chain():
    url = _database_url()
    database_name = "lytio_phase20c_a_r1_empty"
    asyncio.run(_reset_database(url, database_name))
    parsed = urllib.parse.urlsplit(url)
    target_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, f"/{database_name}", parsed.query, parsed.fragment))
    env = os.environ.copy()
    env["DATABASE_URL"] = target_url
    env["DB_BACKUP_CONFIRMED"] = "true"

    result = subprocess.run(
        [sys.executable, "-X", "utf8", str(BACKEND_ROOT / "migrations" / "migrate.py")],
        cwd=BACKEND_ROOT,
        env=env,
        text=True,
        capture_output=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr

    migration_count = len(list((BACKEND_ROOT / "migrations").glob("*.sql")))

    async def verify():
        conn = await asyncpg.connect(target_url)
        try:
            completed = await conn.fetchval("select count(*) from schema_migrations where status='completed'")
            columns = await _table_columns(conn)
            return completed, columns
        finally:
            await conn.close()

    completed, columns = asyncio.run(verify())
    assert completed == migration_count
    expected = {table.name: {column.name for column in table.columns} for table in Base.metadata.sorted_tables}
    for table_name, expected_columns in expected.items():
        assert table_name in columns, table_name
        assert expected_columns <= columns[table_name], (table_name, expected_columns - columns[table_name])


def test_completed_checksum_change_remains_fail_closed():
    url = _database_url()
    database_name = "lytio_phase20c_a_r1_empty"
    parsed = urllib.parse.urlsplit(url)
    target_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, f"/{database_name}", parsed.query, parsed.fragment))

    async def corrupt_and_run():
        conn = await asyncpg.connect(target_url)
        try:
            filename = "000_baseline_schema.sql"
            if await conn.fetchval("select 1 from schema_migrations where filename=$1", filename) is None:
                filename = "001_analysis_run_verification.sql"
            await conn.execute("update schema_migrations set checksum=$1 where filename=$2", "0" * 64, filename)
        finally:
            await conn.close()
        env = os.environ.copy()
        env["DATABASE_URL"] = target_url
        env["DB_BACKUP_CONFIRMED"] = "true"
        return subprocess.run(
            [sys.executable, "-X", "utf8", str(BACKEND_ROOT / "migrations" / "migrate.py")],
            cwd=BACKEND_ROOT,
            env=env,
            text=True,
            capture_output=True,
            timeout=120,
        )

    async def restore_checksum():
        conn = await asyncpg.connect(target_url)
        try:
            await conn.execute(
                "update schema_migrations set checksum=$1 where filename=$2",
                hashlib.sha256((BACKEND_ROOT / "migrations" / "000_baseline_schema.sql").read_bytes()).hexdigest(),
                "000_baseline_schema.sql",
            )
        finally:
            await conn.close()

    result = asyncio.run(corrupt_and_run())
    assert result.returncode == 4
    assert "MIGRATION_CHECKSUM_CHANGED" in result.stdout
    asyncio.run(restore_checksum())
