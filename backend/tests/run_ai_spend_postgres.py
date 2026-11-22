"""Focused PostgreSQL integration check for shared AI spend reservation."""

import asyncio
import os
import secrets
import sys
import uuid
from pathlib import Path

if not os.getenv("DATABASE_URL"):
    raise RuntimeError("DATABASE_URL must point at an isolated PostgreSQL test database")

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

os.environ["AI_ENABLED"] = "true"
os.environ["AI_USER_REQUEST_LIMIT"] = "2"
os.environ["AI_USER_TOKEN_LIMIT"] = "100000"
os.environ["AI_USER_CONCURRENT_LIMIT"] = "1"
os.environ["AI_GLOBAL_REQUEST_LIMIT"] = "100"
os.environ["AI_GLOBAL_TOKEN_LIMIT"] = "1000000"
os.environ.pop("AI_GLOBAL_BUDGET_USD", None)

from sqlalchemy import text

from app.core.database import async_session
from app.services.ai_spend import AiSpendDenied, AiSpendGuard


async def _reserve(email: str):
    async with async_session() as db:
        user_id = int(
            (
                await db.execute(
                    text("select id from users where email = :email"),
                    {"email": email},
                )
            ).scalar_one()
        )
        try:
            await AiSpendGuard(db).authorize(
                user_id=user_id,
                model="deepseek-test-model",
                request_kind="concurrency_test",
                reserved_tokens=100,
            )
            return None
        except AiSpendDenied as exc:
            return exc.reason


async def main() -> int:
    email = f"ai-spend-{uuid.uuid4().hex[:12]}@example.invalid"
    async with async_session() as db:
        await db.execute(
            text(
                "insert into users (name, email, hashed_password, plan) "
                "values (:name, :email, :password, 'trial')"
            ),
            {"name": "AI Spend Test", "email": email, "password": secrets.token_hex(32)},
        )
        await db.commit()
    first, second = await asyncio.gather(_reserve(email), _reserve(email))
    succeeded = [result for result in (first, second) if result is None]
    denied = [result for result in (first, second) if result is not None]
    if len(succeeded) != 1 or not denied:
        print(f"CONCURRENCY_BYPASS first={first} second={second}")
        return 1
    print("PASS ai_spend_shared_concurrency", "denied=", denied[0])
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
