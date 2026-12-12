"""Explicit production schema startup checks.

Production schema ownership belongs to migrations/migrate.py. This module only
verifies that the required ORM tables and columns exist; it never mutates
schema and never runs migrations from application startup.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base


def schema_auto_create_enabled(app_env: str | None) -> bool:
    """Allow create_all only outside production; an empty env is not production."""
    return (app_env or "").strip().lower() != "production"


def _required_schema() -> dict[str, set[str]]:
    return {
        table.name: {column.name for column in table.columns}
        for table in Base.metadata.sorted_tables
    }


async def verify_database_schema(db: AsyncSession) -> None:
    required = _required_schema()
    result = await db.execute(
        text("select table_name, column_name from information_schema.columns where table_schema = 'public'")
    )
    existing: dict[str, set[str]] = {}
    for table_name, column_name in result.all():
        existing.setdefault(str(table_name), set()).add(str(column_name))

    missing = []
    for table_name, columns in required.items():
        if table_name not in existing:
            missing.append(f"table {table_name}")
            continue
        missing_columns = sorted(columns - existing[table_name])
        if missing_columns:
            missing.append(f"table {table_name} columns {', '.join(missing_columns)}")

    if missing:
        raise RuntimeError(
            "Database schema is incomplete: " + "; ".join(missing)
            + ". Run migrations/migrate.py against this environment before starting production."
        )
