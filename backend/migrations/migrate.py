"""M2.11 Phase B migration runner.

Applies idempotent ``backend/migrations/*.sql`` files to Postgres in filename
order. This runner is deliberately separate from ``init_db()`` so schema
changes never execute automatically on deploy.

Safety gate: production migrations must only run after a verified database
backup/snapshot. Set ``DB_BACKUP_CONFIRMED=true`` only after that backup exists.
"""

import asyncio
import hashlib
import os
import pathlib
import sys

MIGRATIONS_DIR = pathlib.Path(__file__).resolve().parent
MIGRATION_LOCK_KEY = 781236511


def _split_statements(sql: str) -> list[str]:
    """Split a migration file into executable statements.

    ``--`` line comments are stripped first so a semicolon inside a comment
    (e.g. ``-- one aggregate; no backfill``) can never split a statement.
    """
    lines = [line.split("--", 1)[0] for line in sql.splitlines()]
    cleaned = "\n".join(lines)
    return [part.strip() for part in cleaned.split(";") if part.strip()]


def _normalize_database_url(url: str) -> str:
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql://", 1)
    if url.startswith("postgresql://"):
        return url
    raise ValueError("DATABASE_URL must be a postgres:// or postgresql:// connection string")


async def _run() -> int:
    url = os.getenv("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set.")
        return 2

    confirmed = os.getenv("DB_BACKUP_CONFIRMED", "").strip().lower() in {"1", "true", "yes"}
    if not confirmed:
        print("BACKUP REQUIRED BEFORE MIGRATION")
        print("Refusing to run migrations without a verified production DB backup/snapshot.")
        print("Set DB_BACKUP_CONFIRMED=true only after that backup has been confirmed.")
        return 3

    import asyncpg

    conn = await asyncpg.connect(_normalize_database_url(url))
    try:
        await conn.execute("select pg_advisory_lock($1)", MIGRATION_LOCK_KEY)
        await conn.execute(
            """
            create table if not exists schema_migrations (
                filename text primary key,
                checksum text not null,
                status text not null,
                error text,
                applied_at timestamptz not null default now()
            )
            """
        )
        for sql_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
            sql = sql_file.read_text(encoding="utf-8")
            checksum = hashlib.sha256(sql.encode("utf-8")).hexdigest()
            state = await conn.fetchrow(
                "select status, checksum, error from schema_migrations where filename=$1",
                sql_file.name,
            )
            if state is not None and state["status"] == "completed":
                if state["checksum"] != checksum:
                    print(f"MIGRATION_CHECKSUM_CHANGED {sql_file.name}")
                    return 4
                print(f"skipped {sql_file.name} (already completed)")
                continue
            if state is not None and state["status"] == "failed":
                print(
                    f"MIGRATION_FAILED_PREVIOUSLY {sql_file.name} "
                    f"error={state['error']!r}; inspect the database, restore from backup, "
                    "or clear the failed record after review."
                )
                return 5
            try:
                async with conn.transaction():
                    statements = _split_statements(sql)
                    for statement in statements:
                        await conn.execute(statement)
                    await conn.execute(
                        """
                        insert into schema_migrations(filename, checksum, status, error)
                        values ($1, $2, 'completed', null)
                        on conflict (filename) do update
                        set checksum=excluded.checksum, status=excluded.status,
                            error=excluded.error, applied_at=now()
                        """,
                        sql_file.name,
                        checksum,
                    )
                print(f"applied {sql_file.name} ({len(statements)})")
            except Exception as exc:
                await conn.execute(
                    """
                    insert into schema_migrations(filename, checksum, status, error)
                    values ($1, $2, 'failed', $3)
                    on conflict (filename) do update
                    set checksum=excluded.checksum, status=excluded.status,
                        error=excluded.error, applied_at=now()
                    """,
                    sql_file.name,
                    checksum,
                    f"{type(exc).__name__}: {exc}",
                )
                print(f"MIGRATION_FAILED {sql_file.name}: {type(exc).__name__}: {exc}")
                return 5
    finally:
        await conn.execute("select pg_advisory_unlock($1)", MIGRATION_LOCK_KEY)
        await conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_run()))
