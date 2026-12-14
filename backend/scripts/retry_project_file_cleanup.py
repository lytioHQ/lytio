"""Dry-run-first retry CLI for durable project file cleanup tasks.

Examples:
  python scripts/retry_project_file_cleanup.py
  python scripts/retry_project_file_cleanup.py --limit 5
  python scripts/retry_project_file_cleanup.py --limit 1 --execute --confirm-delete
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

load_dotenv()

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.services.project_service import (
    list_due_project_file_cleanup_task_ids,
    process_project_file_cleanup_task,
)
from app.services.retention_cleanup import normalize_database_url, parse_utc_datetime


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Inspect or retry durable project file cleanup tasks.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=1,
        help="Maximum tasks to inspect or process (1-1000).",
    )
    parser.add_argument(
        "--now",
        help="Optional ISO-8601 override for tests/rehearsal.",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Enable deletion mode; default is dry-run.",
    )
    parser.add_argument(
        "--confirm-delete",
        action="store_true",
        help="Second confirmation required with --execute.",
    )
    return parser


async def run(args: argparse.Namespace) -> int:
    if args.limit < 1 or args.limit > 1000:
        print("LIMIT_INVALID --limit must be between 1 and 1000")
        return 2
    if args.execute and not args.confirm_delete:
        print("DELETION_BLOCKED --execute requires --confirm-delete")
        return 2

    now = parse_utc_datetime(args.now) if args.now else datetime.now(timezone.utc)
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
    counters = {"completed": 0, "failed": 0, "skipped": 0}
    try:
        async with session_factory() as db:
            task_ids = await list_due_project_file_cleanup_task_ids(db, now, args.limit)
            print(
                f"PROJECT_FILE_CLEANUP_{'EXECUTE' if args.execute else 'DRY_RUN'} "
                f"limit={args.limit} selected={len(task_ids)}"
            )
            for task_id in task_ids:
                print(f"TASK selected task_id={task_id}")
                if not args.execute:
                    continue
                result = await process_project_file_cleanup_task(db, task_id)
                status = str(result["status"])
                counters[status] += 1
                print(
                    f"TASK result task_id={task_id} status={status} "
                    f"removed={bool(result['removed'])}"
                )
    finally:
        await engine.dispose()

    if args.execute:
        print(
            "PROJECT_FILE_CLEANUP_EXECUTE_COMPLETE "
            f"completed={counters['completed']} failed={counters['failed']} "
            f"skipped={counters['skipped']}"
        )
    else:
        print("PROJECT_FILE_CLEANUP_DRY_RUN_COMPLETE no_data_changed=true")
    return 0


def main() -> int:
    return asyncio.run(run(build_parser().parse_args()))


if __name__ == "__main__":
    sys.exit(main())
