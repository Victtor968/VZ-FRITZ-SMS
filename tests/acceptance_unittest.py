"""Full acceptance only: freeze scenario inventory and fail on skipped tests.

This wrapper does not replace ordinary unittest discovery for development.
The original individual tests remain unchanged and execute under the same Core image.
"""
import json
from pathlib import Path
import unittest


def _ids(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from _ids(test)
        else:
            yield test.id()


def main():
    expected = json.loads(Path(__file__).with_name("expected_python_scenarios.json").read_text())
    suite = unittest.defaultTestLoader.discover("tests", top_level_dir=".")
    actual = list(_ids(suite))
    if not expected or len(set(expected)) != len(expected) or actual != expected:
        raise SystemExit("Acceptance Python scenario inventory differs from frozen expected list")
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    if (not result.wasSuccessful() or result.testsRun != len(expected) or result.skipped
            or result.expectedFailures or result.unexpectedSuccesses):
        raise SystemExit("Acceptance Python gate requires every expected scenario to pass (zero skips or expected failures)")
    print(f"Python acceptance inventory: {result.testsRun}/{len(expected)} passed; zero skips or expected failures")


if __name__ == "__main__":
    main()
