"""Load subentry helpers without a Home Assistant runtime."""
import importlib
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest

# Bare package (no __init__ execution, which needs Home Assistant).
_pkg = ModuleType("v15_loads_pkg")
_pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components/v15_lastmanagement")]
sys.modules["v15_loads_pkg"] = _pkg
loads = importlib.import_module("v15_loads_pkg.loads")


def sub(data, kind="load"):
    return SimpleNamespace(subentry_type=kind, data=data)


class TestLegacyMigration(unittest.TestCase):
    def test_options_win_and_other_keys_survive(self):
        data = {"load_switches": ["switch.old"], "restore_load_watts": {"switch.old": 1500},
                "load_power_sensors": {}, "limit_kw": 5.0, "future": 1}
        options = {"load_switches": ["switch.b", "switch.a"],
                   "restore_load_watts": {"switch.a": 60, "switch.b": 350},
                   "load_power_sensors": {"switch.a": "sensor.a"}, "limit_kw": 4.0}
        new_data, new_options, result = loads.migrate_legacy(data, options)
        self.assertEqual(new_data, {"limit_kw": 5.0, "future": 1})
        self.assertEqual(new_options, {"limit_kw": 4.0})
        self.assertEqual(result, [
            {"switch_entity": "switch.b", "priority": 1, "shed_watts": 350.0},
            {"switch_entity": "switch.a", "priority": 2, "shed_watts": 60.0,
             "power_sensor": "sensor.a"},
        ])

    def test_data_only_entry(self):
        _, _, result = loads.migrate_legacy({"load_switches": ["switch.a"]}, {})
        self.assertEqual(result, [{"switch_entity": "switch.a", "priority": 1}])

    def test_invalid_watts_are_not_carried_over(self):
        _, _, result = loads.migrate_legacy(
            {}, {"load_switches": ["switch.a", "switch.b"],
                 "restore_load_watts": {"switch.a": 5, "switch.b": "x"}})
        self.assertTrue(all("shed_watts" not in load for load in result))


class TestFlatSettings(unittest.TestCase):
    def test_priority_order_and_stable_ties(self):
        entry = SimpleNamespace(data={}, options={}, subentries={
            "1": sub({"switch_entity": "switch.c", "priority": 2}),
            "2": sub({"switch_entity": "switch.a", "priority": 1, "shed_watts": 100}),
            "3": sub({"switch_entity": "switch.b", "priority": 2, "power_sensor": "sensor.b"}),
            "4": sub({"other": True}, kind="something_else"),
        })
        self.assertEqual(loads.load_settings(entry), {
            "load_switches": ["switch.a", "switch.c", "switch.b"],
            "restore_load_watts": {"switch.a": 100.0},
            "load_power_sensors": {"switch.b": "sensor.b"},
        })

    def test_equal_priority_alphabetical_like_the_list(self):
        def named(title, data):
            return SimpleNamespace(subentry_type="load", data=data, title=title)
        entry = SimpleNamespace(data={}, options={}, subentries={
            "1": named("2 · Zebra", {"switch_entity": "switch.z", "priority": 2}),
            "2": named("2 · apple 10", {"switch_entity": "switch.a10", "priority": 2}),
            "3": named("2 · Apple 9", {"switch_entity": "switch.a9", "priority": 2}),
            "4": named("1 · Last", {"switch_entity": "switch.l", "priority": 1}),
        })
        self.assertEqual(loads.load_settings(entry)["load_switches"],
                         ["switch.l", "switch.a9", "switch.a10", "switch.z"])

    def test_unmigrated_entry_keeps_legacy_values(self):
        entry = SimpleNamespace(data={"load_switches": ["switch.x"]}, options={}, subentries={})
        self.assertEqual(loads.load_settings(entry)["load_switches"], ["switch.x"])

    def test_entry_without_subentries_attribute(self):
        entry = SimpleNamespace(data={}, options={"load_switches": ["switch.y"]})
        self.assertEqual(loads.load_settings(entry)["load_switches"], ["switch.y"])

    def test_next_priority(self):
        self.assertEqual(loads.next_priority([]), 1)
        self.assertEqual(loads.next_priority([{"priority": 3}, {"priority": "x"}]), 4)


class TestTitles(unittest.TestCase):
    def test_title_parts(self):
        load = {"priority": 2, "shed_watts": 60.0, "power_sensor": "sensor.k"}
        self.assertEqual(loads.load_title("Kühlschrank KG 1", load), "2 · Kühlschrank KG 1 · 60 W · Messung")
        self.assertEqual(loads.load_title("Lamp", {"priority": 1}), "1 · Lamp")

    def test_base_name_round_trip_and_rename(self):
        for title, name in [("2 · Kühlschrank KG 1 · 60 W · Messung", "Kühlschrank KG 1"),
                            ("1 · Lamp", "Lamp"), ("1 · A · B · 7.5 W", "A · B"),
                            ("Renamed by user", "Renamed by user"), ("", "")]:
            self.assertEqual(loads.base_name(title), name)


if __name__ == "__main__":
    unittest.main()
