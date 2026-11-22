"""Controlled admin flag provisioning.

Examples:
  python scripts/admin_access.py --email owner@example.com --verify
  python scripts/admin_access.py --email owner@example.com --grant --confirm
  python scripts/admin_access.py --email owner@example.com --revoke --confirm
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Verify or provision the controlled database admin flag.")
    parser.add_argument("--email", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--grant", action="store_true")
    mode.add_argument("--revoke", action="store_true")
    mode.add_argument("--verify", action="store_true")
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Required with --grant or --revoke.",
    )
    return parser


def normalize_database_url(url: str) -> str:
    if url.startswith("postgresql+asyncpg://"):
        return url.replace("postgresql+asyncpg://", "postgresql://", 1)
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql://", 1)
    if url.startswith("postgresql://"):
        return url
    raise ValueError("DATABASE_URL must use a PostgreSQL URL")


async def run(args: argparse.Namespace) -> int:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL is not set.")
        return 2
    if (args.grant or args.revoke) and not args.confirm:
        print("PROVISIONING_BLOCKED --confirm is required for --grant or --revoke")
        return 2

    import asyncpg

    conn = await asyncpg.connect(normalize_database_url(database_url))
    try:
        row = await conn.fetchrow(
            "select id, is_admin from users where lower(email) = lower($1)",
            args.email,
        )
        if row is None:
            print("ADMIN_TARGET_NOT_FOUND")
            return 2

        if args.verify:
            print(f"ADMIN_VERIFY user_id={row['id']} is_admin={row['is_admin']}")
            return 0

        desired = args.grant
        if bool(row["is_admin"]) == desired:
            print(f"ADMIN_NO_CHANGE user_id={row['id']} is_admin={row['is_admin']}")
            return 0

        result = await conn.execute(
            "update users set is_admin = $1, updated_at = now() where id = $2 and is_admin = $3",
            desired,
            row["id"],
            not desired,
        )
        if result.strip().split()[-1] != "1":
            print("ADMIN_UPDATE_CONFLICT")
            return 2
        print(f"ADMIN_{'GRANTED' if desired else 'REVOKED'} user_id={row['id']} is_admin={desired}")
        return 0
    finally:
        await conn.close()


def main() -> int:
    try:
        return asyncio.run(run(build_parser().parse_args()))
    except ValueError as exc:
        print(f"DATABASE_URL_INVALID: {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
