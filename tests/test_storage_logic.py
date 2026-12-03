"""Regression tests from the private V7.5 calibration experience."""
import importlib.util
from dataclasses import replace
from datetime import datetime
from pathlib import Path
import sys
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "custom_components/v15_lastmanagement/storage_logic.py"
spec = importlib.util.spec_from_file_location("v15_storage_logic_test", SOURCE)
m = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = m
spec.loader.exec_module(m)


class TestStorageBudget(unittest.TestCase):
    def budget(self, **kw):
        args = dict(grid_w=-10, storage_ac_w=-2930, quarter_budget_w=4500,
                    import_limit_w=4000, ac_charge_budget_w=2500,
                    dc_voltage_v=52.3, voltage_ceiling_v=56.5,
                    efficiency=.85, maximum_a=15, original_limit_a=15,
                    margin_w=0, measurements_valid=True)
        args.update(kw)
        return m.charge_budget(**args)

    def test_discharge_is_not_free_headroom(self):
        r = self.budget()
        self.assertEqual(r.base_import_w, 2920)
        self.assertEqual(r.available_charge_w, 1080)
        self.assertEqual(r.target_a, 15)

    def test_high_house_load_reduces_current(self):
        self.assertEqual(self.budget(grid_w=3900, storage_ac_w=0).target_a, 1)
        self.assertEqual(self.budget(grid_w=4001, storage_ac_w=0).target_a, 0)

    def test_existing_charge_not_counted_twice(self):
        self.assertEqual(self.budget(grid_w=3686, storage_ac_w=450).base_import_w, 3236)
        self.assertEqual(self.budget(grid_w=3686, storage_ac_w=450).target_a, 11)

    def test_quarter_hour_budget(self):
        self.assertEqual(self.budget(quarter_budget_w=3000).target_a, 1)

    def test_ac_circuit_allowance(self):
        self.assertEqual(self.budget(ac_charge_budget_w=500).target_a, 7)

    def test_respect_original_limit(self):
        self.assertEqual(self.budget(original_limit_a=3).target_a, 3)
        self.assertEqual(self.budget(original_limit_a=-1).target_a, 15)
        self.assertEqual(self.budget(original_limit_a=0).target_a, 0)

    def test_missing_stale_or_invalid_input_pauses(self):
        for kwargs in (dict(measurements_valid=False), dict(grid_w=float("nan")),
                       dict(original_limit_a=-2), dict(dc_voltage_v=60),
                       dict(efficiency=0), dict(ac_charge_budget_w=-1)):
            with self.subTest(kwargs=kwargs):
                self.assertEqual(self.budget(**kwargs).target_a, 0)


class TestCalibration(unittest.TestCase):
    def setUp(self):
        self.session = m.Session(10, 15, 100, 7200)
        self.budget = m.ChargeBudget(15, 2000, 1000, "headroom")

    def decide(self, session=None, **kw):
        args = dict(soc=60, soc_valid=True, observed_seconds=0,
                    budget=self.budget, enabled=True, ownership_verified=True,
                    startup_ready=True, restarted=False, pause_requested=False)
        args.update(kw)
        return m.plan_active_session(session or self.session, **args)

    def test_calendar_catchup(self):
        last = datetime(2026, 10, 26)
        self.assertFalse(m.overdue(datetime(2026, 12, 1, 8, 59), last))
        self.assertTrue(m.overdue(datetime(2026, 12, 1, 9), last))
        self.assertTrue(m.overdue(datetime(2026, 12, 2, 1), last))
        self.assertFalse(m.overdue(datetime(2026, 12, 2, 9), datetime(2026, 11, 20)))
        self.assertTrue(m.overdue(datetime(2027, 1, 1, 9), datetime(2026, 11, 20)))

    def test_unknown_completion_requires_consent(self):
        now = datetime(2026, 12, 3, 10)
        self.assertFalse(m.overdue(now, None))
        self.assertTrue(m.overdue(now, None, allow_first=True))

    def test_charge(self):
        d = self.decide()
        self.assertEqual((d.phase, d.target_current_a, d.minimum_soc),
                         (m.Phase.CHARGE, 15, 100))

    def test_pause_no_discharge(self):
        for args in (dict(pause_requested=True), dict(soc_valid=False),
                     dict(budget=m.ChargeBudget(0, None, 0, "invalid_measurements"))):
            with self.subTest(args=args):
                d = self.decide(**args)
                self.assertEqual((d.phase, d.target_current_a, d.minimum_soc),
                                 (m.Phase.PAUSE, 0, 100))
        self.assertEqual(self.decide().phase, m.Phase.CHARGE)

    def test_restart_preserves_progress_not_hold_proof(self):
        d = self.decide(replace(self.session, hold_elapsed_s=7000),
                        restarted=True, soc=100, observed_seconds=300)
        self.assertEqual((d.phase, d.target_current_a, d.minimum_soc, d.hold_elapsed_s),
                         (m.Phase.PAUSE, 0, 100, 0))
        self.assertEqual(self.decide(startup_ready=False).phase, m.Phase.PAUSE)

    def test_hold_and_completion(self):
        s = replace(self.session, hold_elapsed_s=7100)
        d = self.decide(s, soc=100, observed_seconds=99)
        self.assertEqual(d.phase, m.Phase.HOLD)
        self.assertEqual(d.hold_elapsed_s, 7199)
        d = self.decide(s, soc=100, observed_seconds=100)
        self.assertEqual((d.phase, d.target_current_a, d.minimum_soc, d.reason),
                         (m.Phase.RESTORE, 0, 10, "completed"))

    def test_interruption_resets_hold_if_soc_drops(self):
        d = self.decide(replace(self.session, hold_elapsed_s=7199),
                        soc=99, observed_seconds=2)
        self.assertEqual(d.hold_elapsed_s, 0)
        self.assertEqual(d.phase, m.Phase.CHARGE)

    def test_manual_cancel_restores_only_known_snapshot(self):
        self.assertEqual(self.decide(enabled=False).phase, m.Phase.RESTORE)
        d = self.decide(enabled=False, ownership_verified=False)
        self.assertEqual((d.phase, d.minimum_soc, d.target_current_a),
                         (m.Phase.RECOVERY, None, None))

    def test_no_override_of_original_limit(self):
        d = self.decide(replace(self.session, original_limit_a=3))
        self.assertEqual(d.target_current_a, 3)

    def test_invalid_snapshot_no_guessed_commands(self):
        d = self.decide(replace(self.session, original_min_soc=float("nan")))
        self.assertEqual(d.phase, m.Phase.RECOVERY)
        self.assertIsNone(d.minimum_soc)


if __name__ == "__main__":
    unittest.main()
