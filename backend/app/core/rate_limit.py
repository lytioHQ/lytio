"""Process-local rate limiting for the Online Beta.

This limiter intentionally has no external service dependency. It is safe for a
single API process, but counters are **not shared** between workers or
replicas. Public deployment must either run one API process or use a verified
edge/shared limiter. Do not describe this implementation as distributed rate
limiting.
"""

from __future__ import annotations

import os
import re
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Callable

from fastapi import Request
from fastapi.responses import JSONResponse


@dataclass(frozen=True)
class RateLimitRule:
    """A fixed-window limit for one request category."""

    name: str
    limit: int
    window_seconds: int
    pattern: re.Pattern[str]


@dataclass(frozen=True)
class RateLimitDecision:
    rule_name: str
    retry_after: int


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def default_rules() -> tuple[RateLimitRule, ...]:
    """Endpoint-specific limits chosen to absorb normal Beta use while bounding abuse."""

    return (
        # Credential endpoints are expensive to attack and can lock out source IPs.
        RateLimitRule(
            "auth",
            _env_int("RATE_LIMIT_AUTH_LIMIT", 10),
            _env_int("RATE_LIMIT_AUTH_WINDOW_SECONDS", 900),
            re.compile(r"^/api/auth/(register|login)$"),
        ),
        # Upload is already capped at 20MB; this bounds repeated processing.
        RateLimitRule(
            "upload",
            _env_int("RATE_LIMIT_UPLOAD_LIMIT", 30),
            _env_int("RATE_LIMIT_UPLOAD_WINDOW_SECONDS", 900),
            re.compile(r"^/api/upload$"),
        ),
        # AI and verification jobs trigger provider calls or longer backend work.
        RateLimitRule(
            "ai_analysis",
            _env_int("RATE_LIMIT_AI_ANALYSIS_LIMIT", 30),
            _env_int("RATE_LIMIT_AI_ANALYSIS_WINDOW_SECONDS", 3600),
            re.compile(
                r"^/api/analysis/sales$|"
                r"^/api/analysis/chat$|"
                r"^/api/projects/[^/]+/(analysis|focused-insight|verification)$"
            ),
        ),
        # Anonymous event ingestion is public but low cost and contract-validated.
        RateLimitRule(
            "growth_events",
            _env_int("RATE_LIMIT_GROWTH_EVENTS_LIMIT", 120),
            _env_int("RATE_LIMIT_GROWTH_EVENTS_WINDOW_SECONDS", 3600),
            re.compile(r"^/api/growth/events$"),
        ),
        RateLimitRule(
            "feedback",
            _env_int("RATE_LIMIT_FEEDBACK_LIMIT", 20),
            _env_int("RATE_LIMIT_FEEDBACK_WINDOW_SECONDS", 3600),
            re.compile(r"^/api/feedback$"),
        ),
        RateLimitRule(
            "error_reports",
            _env_int("RATE_LIMIT_ERROR_REPORTS_LIMIT", 60),
            _env_int("RATE_LIMIT_ERROR_REPORTS_WINDOW_SECONDS", 3600),
            re.compile(r"^/api/error-reports$"),
        ),
    )


class RateLimiter:
    """Fixed-window counters keyed by route category and trusted client identity."""

    def __init__(
        self,
        rules: tuple[RateLimitRule, ...] | None = None,
        *,
        enabled: bool | None = None,
        trust_proxy_headers: bool | None = None,
        now_func: Callable[[], float] = time.time,
    ) -> None:
        self.rules = rules or default_rules()
        self.enabled = os.getenv("RATE_LIMIT_ENABLED", "true").lower() in {"1", "true", "yes", "on"} if enabled is None else enabled
        self.trust_proxy_headers = (
            os.getenv("RATE_LIMIT_TRUST_PROXY_HEADERS", "false").lower() in {"1", "true", "yes", "on"}
            if trust_proxy_headers is None
            else trust_proxy_headers
        )
        self._now_func = now_func
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def _identity(self, request: Request) -> str:
        # X-Forwarded-For is honored only after an operator explicitly says the
        # preceding proxy is trusted. A client cannot otherwise spoof its key.
        if self.trust_proxy_headers:
            forwarded_for = request.headers.get("x-forwarded-for")
            if forwarded_for:
                first = forwarded_for.split(",", 1)[0].strip()
                if first:
                    return first
            real_ip = request.headers.get("x-real-ip")
            if real_ip:
                return real_ip.strip()
        return request.client.host if request.client else "unknown"

    def check(self, request: Request) -> RateLimitDecision | None:
        if not self.enabled or request.method != "POST":
            return None

        path = request.url.path
        rule = next((candidate for candidate in self.rules if candidate.pattern.match(path)), None)
        if rule is None or rule.limit <= 0 or rule.window_seconds <= 0:
            return None

        key = (rule.name, self._identity(request))
        now = self._now_func()
        with self._lock:
            hits = self._hits[key]
            cutoff = now - rule.window_seconds
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= rule.limit:
                retry_after = max(1, int(rule.window_seconds - (now - hits[0])))
                return RateLimitDecision(rule.name, retry_after)
            hits.append(now)
        return None

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()

    def set_rule_limit(self, name: str, limit: int) -> None:
        """Testing/operations helper: adjust one rule without creating a second matching rule."""

        updated: list[RateLimitRule] = []
        for rule in self.rules:
            if rule.name == name:
                updated.append(
                    RateLimitRule(rule.name, limit, rule.window_seconds, rule.pattern)
                )
            else:
                updated.append(rule)
        self.rules = tuple(updated)


class RateLimitMiddleware:
    """ASGI middleware that returns the project's normal JSON error shape on 429."""

    def __init__(self, app, limiter: RateLimiter) -> None:
        self.app = app
        self.limiter = limiter

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        decision = self.limiter.check(request)
        if decision is not None:
            response = JSONResponse(
                status_code=429,
                content={
                    "detail": "Too many requests. Please try again later.",
                    "status": "error",
                },
                headers={"Retry-After": str(decision.retry_after)},
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)
