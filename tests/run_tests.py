"""Zero-dependency test runner: python tests/run_tests.py (pytest also works)."""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_brain_config
import test_e2e
import test_clap
import test_tools


def main() -> int:
    failed = 0
    for mod in (test_clap, test_tools, test_brain_config, test_e2e):
        for name, fn in sorted(vars(mod).items()):
            if name.startswith("test_"):
                try:
                    fn()
                    print(f"PASS {mod.__name__}.{name}")
                except Exception:
                    failed += 1
                    print(f"FAIL {mod.__name__}.{name}")
                    traceback.print_exc()
    print("FAILED" if failed else "ALL TESTS PASSED")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
