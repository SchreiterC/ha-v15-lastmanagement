"""Pure tests for the four V15 operating modes and restart policy."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

SOURCE = (Path(__file__).resolve().parents[1]
          / "custom_components" / "v15_lastmanagement" / "operating_modes.py")
spec = importlib.util.spec_from_file_location("v15_operating_modes_test", SOURCE)
modes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(modes)


class TestOperatingModes(unittest.TestCase):
    def test_mode_is_mutually_exclusive(self):
        cases = [
            (False, False, False, modes.MODE_OFF),
            (True, False, False, modes.MODE_ACTIVE),
            (False, True, False, modes.MODE_TRIAL),
            (False, True, True, modes.MODE_DEMO),
        ]
        for enabled, simulation, demo_data, expected in cases:
            with self.subTest(expected=expected):
                monitor = SimpleNamespace(
                    enabled=enabled, simulation=simulation, demo_data=demo_data
                )
                self.assertEqual(modes.current_mode(monitor), expected)

    def test_restart_restore_enabled(self):
        expected = {
            modes.MODE_OFF: modes.MODE_OFF,
            modes.MODE_ACTIVE: modes.MODE_ACTIVE,
            modes.MODE_TRIAL: modes.MODE_TRIAL,
            modes.MODE_DEMO: modes.MODE_TRIAL,
        }
        for previous, result in expected.items():
            with self.subTest(previous=previous):
                self.assertEqual(
                    modes.restored_mode(previous, previous == modes.MODE_ACTIVE, True),
                    result,
                )

    def test_restart_restore_disabled_always_trial(self):
        for previous in (None, *modes.OPERATING_MODES):
            with self.subTest(previous=previous):
                self.assertEqual(modes.restored_mode(previous, True, False), modes.MODE_TRIAL)

    def test_legacy_live_control_upgrade(self):
        self.assertEqual(modes.restored_mode(None, True, True), modes.MODE_ACTIVE)
        self.assertEqual(modes.restored_mode(None, False, True), modes.MODE_TRIAL)
        self.assertEqual(modes.restored_mode(None, True, False), modes.MODE_TRIAL)


if __name__ == "__main__":
    unittest.main()
