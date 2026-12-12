"""Minimal test runner for tests/test_analytics_aggregates.py (pytest-free env)."""
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DEEPSEEK_API_KEY", "test-only-import")

import tests.test_analytics_aggregates as suite

failed = 0
for name in sorted(dir(suite)):
    if not name.startswith("test_"):
        continue
    fn = getattr(suite, name)
    try:
        fn()
        print(f"PASS {name}")
    except Exception:
        failed += 1
        print(f"FAIL {name}")
        traceback.print_exc()

if failed:
    print(f"{failed} test(s) failed")
    sys.exit(1)
print("ALL ANALYTICS AGGREGATE TESTS PASSED")
