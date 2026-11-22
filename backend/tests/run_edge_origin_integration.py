import os
import subprocess
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

BACKEND_ROOT = Path(__file__).resolve().parent.parent
RUNNER_PATH = Path(__file__).resolve()

# Each scenario gets a fresh process so the module-level async engine, asyncpg
# pool, and event loop are not reused across TestClient lifespans.
SCENARIOS = [
    "test_production_middleware_accepts_authenticated_business_routes",
    "test_production_middleware_blocks_unauthenticated_business_routes",
    "test_production_middleware_rejects_railway_default_host",
]


def run_scenario(name: str) -> int:
    sys.path.insert(0, str(RUNNER_PATH.parent))
    sys.path.insert(0, str(BACKEND_ROOT))

    import tests.test_edge_origin_integration as suite

    try:
        getattr(suite, name)()
    except Exception:
        print(f"FAIL {name}")
        traceback.print_exc()
        return 1
    print(f"PASS {name}")
    return 0


def main() -> int:
    if len(sys.argv) == 2:
        scenario = sys.argv[1]
        if scenario not in SCENARIOS:
            print(f"Unknown scenario: {scenario}")
            return 2
        return run_scenario(scenario)

    failed = []
    for scenario in SCENARIOS:
        result = subprocess.run(
            [sys.executable, "-X", "utf8", str(RUNNER_PATH), scenario],
            cwd=BACKEND_ROOT,
            env=os.environ.copy(),
        )
        if result.returncode != 0:
            failed.append(scenario)

    if failed:
        print(f"{len(failed)} test(s) failed: {', '.join(failed)}")
        return 1
    print("ALL EDGE ORIGIN INTEGRATION TESTS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
