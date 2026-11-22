"""Manual, dry-run-first cleanup CLI for Beta retention candidates.

Examples:
  python scripts/retention_cleanup.py --category feedback --older-than-days 180
  python scripts/retention_cleanup.py --category error_reports --older-than-days 90 --execute --confirm-delete

This script never runs automatically and must never be used against a database
before its identity has been verified.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

load_dotenv()

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.core.logging_config import logger
from app.services.retention_cleanup import (
    CATEGORIES,
    cutoff_for_days,
    execute_cleanup,
    normalize_database_url,
    parse_utc_datetime,
    plan_cleanup,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Inspect or delete expired Beta operational data.")
    parser.add_argument(
        "--category",
        action="append",
        choices=sorted(CATEGORIES),
        required=True,
        help="Repeatable cleanup category.",
    )
    parser.add_argument("--older-than-days", type=int, required=True)
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument("--now", help="Optional ISO-8601 override for tests/rehearsal.")
    parser.add_argument("--execute", action="store_true", help="Enable deletion mode; default is dry-run.")
    parser.add_argument("--confirm-delete", action="store_true", help="Second confirmation required with --execute.")
    return parser


async def run(args: argparse.Namespace) -> int:
    if args.execute and not args.confirm_delete:
        print("DELETION_BLOCKED --execute requires --confirm-delete")
        return 2
    now = parse_utc_datetime(args.now) if args.now else parse_utc_datetime(
        __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
    )
    cutoff = cutoff_for_days(now, args.older_than_days)
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL is not set.")
        return 2
    try:
        database_url = normalize_database_url(database_url)
    except ValueError:
        print("DATABASE_URL must use postgresql:// or postgresql+asyncpg://")
        return 2

    engine = create_async_engine(database_url, echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    mode = "DELETE" if args.execute else "DRY_RUN"
    try:
        async with session_factory() as db:
            for category in args.category:
                plan = await plan_cleanup(db, category, cutoff)
                print(
                    f"RETENTION_DRY_RUN category={category} cutoff={cutoff.isoformat()} "
                    f"candidates={plan.candidate_count} protected={plan.protected_count} "
                    f"deletable={plan.deletable_count}"
                )
                logger.info(
                    "retention_cleanup_plan",
                    extra={
                        "event": "retention_cleanup_plan",
                        "category": category,
                        "cutoff": cutoff.isoformat(),
                        "candidate_count": plan.candidate_count,
                        "protected_count": plan.protected_count,
                        "deletable_count": plan.deletable_count,
                    },
                )
                if not args.execute:
                    continue
                result = await execute_cleanup(
                    db,
                    category,
                    cutoff,
                    batch_size=args.batch_size,
                )
                print(
                    f"RETENTION_DELETE_DONE category={category} deleted={result['deleted_count']} "
                    f"protected={result['protected_count']}"
                )
                logger.info(
                    "retention_cleanup_delete",
                    extra={
                        "event": "retention_cleanup_delete",
                        "category": category,
                        "deleted_count": result["deleted_count"],
                        "protected_count": result["protected_count"],
                        "batch_size": args.batch_size,
                    },
                )
        if mode == "DRY_RUN":
            print("RETENTION_DRY_RUN_COMPLETE no_data_changed=true")
        else:
            print("RETENTION_DELETE_COMPLETE no_content_logged=true")
        return 0
    finally:
        await engine.dispose()


def main() -> int:
    return asyncio.run(run(build_parser().parse_args()))


if __name__ == "__main__":
    sys.exit(main())
