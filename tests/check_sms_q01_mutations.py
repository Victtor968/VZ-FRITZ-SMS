"""Socket-free SMS-Q01 mutation gate.

Run from the candidate root with python -m tests.check_sms_q01_mutations. The optional import-only mode is for a machine
without Core/aiohttp/pyotp. It exercises only the SQLite and pre-transport
tests, with a synthetic Linux boot ID. It is not the acceptance gate.
"""
import argparse
import importlib
import inspect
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


def install_import_only_stubs():
    # Prevent importing HA's initializer. Empty HTTP and TOTP modules
    # deliberately expose no API, so accidental transport use fails.
    package_name = "custom_components.vz_fritz_sms"
    package = types.ModuleType(package_name)
    package.__path__ = [str(Path.cwd() / "custom_components/vz_fritz_sms")]
    sys.modules[package_name] = package
    for name in ("aiohttp", "pyotp"):
        sys.modules[name] = types.ModuleType(name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline-import-only", action="store_true")
    args = parser.parse_args()
    package_name = "custom_components.vz_fritz_sms"
    if args.offline_import_only:
        install_import_only_stubs()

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
        (budget, "AttemptBudget", "_reserve", "(60,1,'attendere", "(59,1,'attendere"),
        (budget, "AttemptBudget", "_reserve", "(3600,hourly,'limite", "(3600,hourly+1,'limite"),
        (budget, "AttemptBudget", "_reserve", "(3600,hourly,'limite",
         "(3599,hourly,'limite"),
        (router, "RouterClient", "send_sms", "await settle(attempt,outcome)", "pass"),
        (router, "RouterClient", "send_sms", "async with self._lock:\n            try:\n                await _permit",
         "async with asyncio.Lock():\n            try:\n                await _permit"),
        (router, "RouterClient", "send_sms", "reservation, interrupted = await _finish_locked(reserve())",
         "reservation, interrupted = asyncio.get_running_loop().create_future(), None\n"
         "                reservation.set_result(1)"),
    )
    additional = (
        (budget, "AttemptBudget", "_reserve", "(86400,daily,'limite",
         "(86400,daily+1,'limite", "tests.test_budget.BudgetTests.test_daily_boundaries_and_profile_changes"),
        (budget, "AttemptBudget", "_check_files", "not self.marker.exists():\n            self._integrity_lost=True",
         "not self.marker.exists():\n            self._integrity_lost=False", "tests.test_budget.BudgetTests.test_unknown_profile_and_hot_loss_latch"),
        (router, "RouterClient", "send_sms",
         "await _permit(guard, authorize, margin=SEND_MARGIN)  # Recheck after the I/O queue, before reservation.",
         "pass",
         "tests.test_reservation_policy.ReservationPolicy.test_guard_revoked_under_lock_never_reserves"),
        (router, "RouterClient", "send_sms",
         "# A committed reservation counts even when no SMS started.\n                    raise interrupted",
         "# A committed reservation counts even when no SMS started.\n                    pass",
         "tests.test_reservation_policy.ReservationPolicy.test_cancelled_committed_reservation_counts_without_login"),
        (budget, "AttemptBudget", "_reserve", "(day_cutoff,))]",
         "(day_cutoff+1,))]", "tests.test_budget.BudgetTests.test_daily_boundaries_and_profile_changes"),
        (budget, "AttemptBudget", "_reserve", "if not fresh:conn.execute('BEGIN IMMEDIATE')",
         "if not fresh:conn.execute('BEGIN')", "tests.test_budget.BudgetTests.test_competing_transaction_cannot_read_before_writer_commit"),
        (router, "RouterClient", "send_sms", "type(attempt) is not int", "not isinstance(attempt, int)",
         "tests.test_reservation_policy.ReservationPolicy.test_cancelled_invalid_reservation_never_settles_another_id"),
    )
    additional += (
        (budget, "AttemptBudget", "_observe", "snapshot not in lineage.accepted",
         "False", "tests.test_clock_guard.ClockGuard.test_hot_restore_state_regression_blocks_settlement"),
        (budget, "AttemptBudget", "_bind_lineage", "_LINEAGES.setdefault(self.path, _Lineage())",
         "_Lineage()", "tests.test_clock_guard.ClockGuard.test_shared_hot_restore_and_external_write"),
        (budget, "AttemptBudget", "_commit", "lineage.accepted = previous",
         "pass", "tests.test_clock_guard.ClockGuard.test_shared_failed_commit_does_not_publish_snapshot"),
        (budget, "AttemptBudget", "_guard_clock", "hold=max(0,hold-delta)",
         "hold=86400 if hold else 0", "tests.test_clock_guard.ClockGuard.test_inherited_hold_preserves_remaining_time_across_wall_and_boot"),
    )
    additional += (
        (budget, "AttemptBudget", "_guard_clock", "Fraction(mono)-Fraction(mono0) if previous==boot else 0",
         "Fraction(mono)-Fraction(mono0) if previous==boot else 86400", "tests.test_clock_guard.ClockGuard.test_boot_change_preserves_proven_age_and_history"),
        (budget, "AttemptBudget", "_guard_clock", "SET boot=?,mono=?,logical=?",
         "SET boot=?,mono=mono+0*?,logical=?", "tests.test_clock_guard.ClockGuard.test_availability_checkpoint_exact_and_idle"),
        (budget, "AttemptBudget", "_reserve", "stamps.extend([stamp]*min(count,30))",
         "pass", "tests.test_clock_guard.ClockGuard.test_debt_only_checkpoint_and_reboot"),
        (budget, "AttemptBudget", "_migrate_clock", "recovered_age=max(0,-_round_up(Fraction(deadline)-Fraction(anchor)-duration))",
         "recovered_age=max(0,-_round_up(Fraction(deadline)-Fraction(anchor)-duration))+1", "tests.test_clock_guard.ClockGuard.test_debt_windows_and_capacity"),
        (budget, "AttemptBudget", "_reserve", "min(count,30)",
         "min(count,29)", "tests.test_clock_guard.ClockGuard.test_debt_only_checkpoint_and_reboot"),
        (budget, "AttemptBudget", "_reserve", "if transition:hourly=min(hourly,5)",
         "if transition:hourly=12", "tests.test_clock_guard.ClockGuard.test_availability_profile_transition_persists"),
    )
    if not args.offline_import_only:
        polling = importlib.import_module(package_name + ".polling")
        panel = importlib.import_module(package_name + ".panel_api")
        config_flow = importlib.import_module(package_name + ".config_flow")
        integration = importlib.import_module(package_name)
        additional += (
            (integration, None, "_track_block_time", "require_confirmation if automatic else (lambda: None)", "require_confirmation", "tests.test_polling_q02.PollingTests.test_manual_reconfigure_block_does_not_latch_healthy_runtime"),
            (integration, None, "_track_block_time", "            entry.async_start_reauth(hass)", "            pass", "tests.test_polling_q02.PollingTests.test_foreground_post_block_prevents_automatic_login_after_deadline"),
            (router, "RouterClient", "_login", "and not tree.find('SID').attrib", "and True", "tests.test_polling_q02.PollingTests.test_blocktime_ambiguous_never_sends_credentials_or_clears_pause"),
            (router, "RouterClient", "send_sms", "                self.before_login()\n            except RouterLoginConfirmationRequired:", "                pass\n            except RouterLoginConfirmationRequired:", "tests.test_polling_q02.PollingTests.test_foreground_post_block_prevents_automatic_login_after_deadline"),
            (config_flow, None, "not_started_key",
             'f"{prefix}_{err.reason}"',
             '(f"{prefix}_reply_changed" if err.reason == "block_time" else f"{prefix}_block_time" if err.reason == "reply_changed" else f"{prefix}_{err.reason}")',
             "tests.test_verification_intent.VerifyFlow.test_native_reason_keys_are_distinct"),
            (panel, "PanelController", "confirm_send",
             "err.reason if isinstance(err.reason, str) and err.reason in PREFLIGHT_REASONS else 'other'",
             "err.reason", "tests.test_panel_session.PanelSessionTests.test_preflight_reason_whitelist"),
            (panel, None, "public_row", "'controlsReplaced': sanitized", "'controlsReplaced': False",
             "tests.test_panel_session.PanelSessionTests.test_explicit_ledger_unavailable_and_normalization"),
            (router, "RouterClient", "_login", "        self.before_login()\n        tree=await self._request('GET'", "        pass\n        tree=await self._request('GET'", "tests.test_polling_q02.PollingTests.test_foreground_post_block_prevents_automatic_login_after_deadline"),
            (router, "RouterClient", "_login", "        after_challenge()",
             "        self.on_block_clear()\n        after_challenge()",
             "tests.test_polling_q02.PollingTests.test_blocktime_ambiguous_never_sends_credentials_or_clears_pause"),
            (router, "RouterClient", "_login", "block_time = _block_time(tree, missing='')",
             "block_time = _block_time(tree, missing='0')", "tests.test_polling_q02.PollingTests.test_native_bounded_blocktime_with_polling_off_and_safe_recheck"),
            (router, "RouterClient", "_login", "block_time = _block_time(tree, missing='')",
             "block_time = tree.findtext('BlockTime','')", "tests.test_polling_q02.PollingTests.test_native_ambiguous_blocktime_never_authenticates_and_valid_clear_recovers"),
            (router, "RouterClient", "_io_queued", "return bool(self._lock.pending)",
             "return False", "tests.test_polling_q02.PollingTests.test_native_queued_foreground_and_http_cancellation"),
            (polling, "JournalPoller", "fingerprints",
             "identity.append(next(item[k] for k in ('text','message','body','content') if k in item))",
             "pass", "tests.test_polling_q02.PollingTests.test_native_uid_reuse_and_flags"),
        )
    cases = [(*case, test) for case in mutations] + [(*case[:5], [case[5]]) for case in additional]
    for module, cls, method, before, after, selected in cases:
        source = Path(module.__file__).read_text()
        if source.count(before) != 1:
            raise SystemExit("Mutation anchor changed: " + before)
        # Recompile in memory, then use the real module globals (including the
        # original error classes). The candidate files are never altered.
        namespace = vars(module).copy()
        owner = getattr(module, cls) if cls else module
        if cls is None:
            # Re-executing a whole integration module can register a second
            # ConfigFlow class in Core's global registry. Compile only the
            # selected standalone function, preserving its real globals below.
            function_source = inspect.getsource(getattr(owner, method))
            if function_source.count(before) != 1:
                raise SystemExit("Mutation anchor not in standalone function: " + before)
            exec(compile(function_source.replace(before, after), module.__file__, "exec"), namespace)
        else:
            exec(compile(source.replace(before, after), module.__file__, "exec"), namespace)
        replacement = inspect.unwrap(getattr(namespace[cls], method) if cls else namespace[method])
        mutant = types.FunctionType(replacement.__code__, vars(module), method,
                                    replacement.__defaults__, replacement.__closure__)
        mutant.__kwdefaults__ = replacement.__kwdefaults__
        if hasattr(getattr(owner, method), "__wrapped__"):
            mutant = budget._serialized(mutant)
        with patch.object(owner, method, mutant):
            result = run_tests(selected, boot_override)
        if not result.failures or result.errors or result.skipped:
            raise SystemExit("Mutation did not cause an assertion failure: " + before)
        print("MUTATION KILLED:", before, "->", after)


if __name__ == "__main__":
    main()
