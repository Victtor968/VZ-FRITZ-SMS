"""Opt-in, socket-free SMS-Q01 mutation diagnostic.

Run from the candidate root. The optional import-only mode is for a machine
without Core/aiohttp/pyotp. It exercises only the SQLite and pre-transport
tests, with a synthetic Linux boot ID. It is not the acceptance gate.
"""
import argparse
import importlib
from pathlib import Path
import sys
import types
import unittest
from contextlib import nullcontext
from unittest.mock import patch


def run_tests(names, boot_override):
    suite = unittest.defaultTestLoader.loadTestsFromNames(names)
    with boot_override():
        return unittest.TextTestRunner(verbosity=1).run(suite)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline-import-only", action="store_true")
    args = parser.parse_args()
    package_name = "custom_components.vz_fritz_sms"
    if args.offline_import_only:
        # Prevent importing HA's initializer. Empty HTTP and TOTP modules
        # deliberately expose no API, so accidental transport use fails.
        package = types.ModuleType(package_name)
        package.__path__ = [str(Path.cwd() / "custom_components/vz_fritz_sms")]
        sys.modules[package_name] = package
        for name in ("aiohttp", "pyotp"):
            sys.modules[name] = types.ModuleType(name)

    router = importlib.import_module(package_name + ".router")
    budget = importlib.import_module(package_name + ".budget")
    original_init = budget.AttemptBudget.__init__

    def synthetic_boot(self, path):
        original_init(self, path)
        self._boot_id = lambda: "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"

    def boot_override():
        if args.offline_import_only:
            return patch.object(budget.AttemptBudget, "__init__", synthetic_boot)
        return nullcontext()

    baseline = run_tests([
        "tests.test_reservation_policy", "tests.test_budget", "tests.test_clock_guard",
        "tests.test_budget_dot", "tests.test_budget_recovery",
    ], boot_override)
    if not baseline.wasSuccessful():
        raise SystemExit("Unmodified offline baseline failed")

    test = ["tests.test_reservation_policy.ReservationPolicy.test_not_started_counts_against_both_windows"]
    mutations = (
        (budget, "AttemptBudget", "_reserve", "now-latest<60", "now-latest<59"),
        (budget, "AttemptBudget", "_reserve", "fetchone()[0]>=5:", "fetchone()[0]>=6:"),
        (budget, "AttemptBudget", "_reserve", "now-3600,)).fetchone()[0]>=5:",
         "now-3599,)).fetchone()[0]>=5:"),
        (router, "RouterClient", "send_sms", "await settle(attempt,outcome)", "pass"),
        (router, "RouterClient", "send_sms", "async with self._lock:\n            try:\n                await _permit",
         "async with asyncio.Lock():\n            try:\n                await _permit"),
        (router, "RouterClient", "send_sms", "reservation, interrupted = await _finish_locked(reserve())",
         "reservation, interrupted = asyncio.get_running_loop().create_future(), None\n"
         "                reservation.set_result(1)"),
    )
    for module, cls, method, before, after in mutations:
        source = Path(module.__file__).read_text()
        if source.count(before) != 1:
            raise SystemExit("Mutation anchor changed: " + before)
        # Recompile in memory, then use the real module globals (including the
        # original error classes). The candidate files are never altered.
        namespace = vars(module).copy()
        exec(compile(source.replace(before, after), module.__file__, "exec"), namespace)
        replacement = getattr(namespace[cls], method)
        mutant = types.FunctionType(replacement.__code__, vars(module), method,
                                    replacement.__defaults__, replacement.__closure__)
        mutant.__kwdefaults__ = replacement.__kwdefaults__
        with patch.object(getattr(module, cls), method, mutant):
            result = run_tests(test, boot_override)
        if not result.failures or result.errors or result.skipped:
            raise SystemExit("Mutation did not cause an assertion failure: " + before)
        print("MUTATION KILLED:", before, "->", after)


if __name__ == "__main__":
    main()
