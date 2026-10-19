import os
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.schemas.auth import RegisterRequest

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

_DEVELOPMENT_JWT_SECRET = "dev-secret-change-in-production"
_INSECURE_PRODUCTION_JWT_SECRETS = {
    _DEVELOPMENT_JWT_SECRET,
    "change-me-to-a-random-string",
    "change-me",
}
JWT_SECRET = os.getenv("JWT_SECRET", _DEVELOPMENT_JWT_SECRET)
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "10080"))


def validate_jwt_secret() -> None:
    """Fail closed when production would use a missing or well-known secret."""
    if os.getenv("APP_ENV", "development").strip().lower() != "production":
        return
    secret = os.getenv("JWT_SECRET")
    if not secret or not secret.strip() or secret in _INSECURE_PRODUCTION_JWT_SECRETS:
        raise RuntimeError(
            "JWT_SECRET must be set to a strong non-default value in production."
        )


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(user_id: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=JWT_EXPIRE_MINUTES)
    payload = {"sub": str(user_id), "exp": expire}
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> int | None:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("sub")
        return int(user_id) if user_id else None
    except JWTError:
        return None


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


async def get_user_by_id(db: AsyncSession, user_id: int) -> User | None:
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def create_user(db: AsyncSession, data: RegisterRequest) -> User:
    now = datetime.now(timezone.utc)
    user = User(
        name=data.name,
        email=data.email,
        hashed_password=hash_password(data.password),
        plan="trial",
        trial_started_at=now,
        trial_ends_at=now + timedelta(days=14),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user