"""Minimal process-environment feature flags.

Flags fail closed for unknown names and unparsable values. These flags are for
rollout control only and never replace server-side authorization.
"""

from __future__ import annotations

import os
from typing import Any, Mapping

FEATURE_FLAGS: dict[str, dict[str, Any]] = {
    "growth_events_enabled": {
        "default": True,
        "purpose": "Persist first-party product events.",
    },
    "feedback_backend_enabled": {
        "default": True,
        "purpose": "Persist feedback and power the authorized admin inbox.",
    },
    "error_monitoring_enabled": {
        "default": True,
        "purpose": "Store sanitized first-party error reports.",
    },
    "external_analytics_enabled": {
        "default": False,
        "purpose": "Reserved for an explicitly approved external analytics adapter.",
    },
    "external_error_monitoring_enabled": {
        "default": False,
        "purpose": "Reserved for an explicitly approved external monitoring adapter.",
    },
}

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


def _env_name(name: str) -> str:
    return "GROWTH_FLAG_" + name.upper()


def get_flag(name: str, env: Mapping[str, str] | None = None) -> bool:
    spec = FEATURE_FLAGS.get(name)
    if not spec:
        return False
    source = os.environ if env is None else env
    raw = source.get(_env_name(name))
    if raw is None:
        return bool(spec["default"])
    cleaned = raw.strip().lower()
    if cleaned in _TRUE:
        return True
    if cleaned in _FALSE:
        return False
    return False


def is_enabled(name: str) -> bool:
    return get_flag(name)


def all_flags(env: Mapping[str, str] | None = None) -> dict[str, bool]:
    return {name: get_flag(name, env) for name in FEATURE_FLAGS}
