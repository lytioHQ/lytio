"""Minimal feature flag tests with safe defaults and fail-closed parsing."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app
from app.services.feature_flags import FEATURE_FLAGS, all_flags, get_flag, is_enabled


def test_flags_have_safe_defaults():
    defaults = {name: spec["default"] for name, spec in FEATURE_FLAGS.items()}
    assert defaults == {
        "growth_events_enabled": True,
        "feedback_backend_enabled": True,
        "error_monitoring_enabled": True,
        "external_analytics_enabled": False,
        "external_error_monitoring_enabled": False,
    }


def test_environment_overrides_supported_flags(monkeypatch=None):
    assert get_flag("feedback_backend_enabled", env={"GROWTH_FLAG_FEEDBACK_BACKEND_ENABLED": "false"}) is False
    assert get_flag("growth_events_enabled", env={"GROWTH_FLAG_GROWTH_EVENTS_ENABLED": "1"}) is True


def test_invalid_and_unknown_flags_fail_closed():
    assert get_flag("growth_events_enabled", env={"GROWTH_FLAG_GROWTH_EVENTS_ENABLED": "maybe"}) is False
    assert get_flag("unknown_flag", env={"GROWTH_FLAG_UNKNOWN_FLAG": "true"}) is False
    assert is_enabled("unknown_flag") is False


def test_all_flags_only_returns_safe_public_shape():
    flags = all_flags(env={"GROWTH_FLAG_EXTERNAL_ANALYTICS_ENABLED": "true"})
    assert flags["external_analytics_enabled"] is True
    assert set(flags) == set(FEATURE_FLAGS)


def test_feature_config_route_is_registered():
    paths = set()
    stack = list(app.routes)
    while stack:
        route = stack.pop()
        if hasattr(route, "original_router"):
            stack.extend(route.original_router.routes)
        elif hasattr(route, "routes"):
            stack.extend(route.routes)
        elif hasattr(route, "path"):
            paths.add(route.path)
    assert "/api/config/features" in paths
