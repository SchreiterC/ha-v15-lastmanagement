"""Shed loads as config subentries: pure helpers without Home Assistant imports.

Each shed load is one config subentry of type ``load``. The coordinator still
consumes the classic flat keys (ordered switch list, restoration watts, power
sensors); ``load_settings`` derives them from the subentries so the control
logic is unchanged. ``migrate_legacy`` converts a version 1.1 entry, where the
loads lived in ``load_switches``/``restore_load_watts``/``load_power_sensors``.
"""
import math
import re

from .const import CONF_LOADS, CONF_RESTORE_POWERS, CONF_LOAD_POWER_SENSORS

SUBENTRY_LOAD = "load"
CONF_SWITCH = "switch_entity"
CONF_PRIORITY = "priority"
CONF_SHED_W = "shed_watts"  # running power (no startup peak), also used for restoration
CONF_POWER_SENSOR = "power_sensor"
# Language-neutral mark for "power sensor configured" (titles are not translated).
SENSOR_MARK = "📈"

LEGACY_KEYS = (CONF_LOADS, CONF_RESTORE_POWERS, CONF_LOAD_POWER_SENSORS)


def _valid_watts(value):
    try:
        watts = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return watts if math.isfinite(watts) and 10 <= watts <= 25000 else None


def legacy_loads(config):
    """Load dicts in priority order from a flat (data + options) config."""
    switches = list(dict.fromkeys(
        s for s in (config.get(CONF_LOADS) or []) if isinstance(s, str)))
    powers = config.get(CONF_RESTORE_POWERS) or {}
    sensors = config.get(CONF_LOAD_POWER_SENSORS) or {}
    result = []
    for index, switch in enumerate(switches, start=1):
        load = {CONF_SWITCH: switch, CONF_PRIORITY: index}
        watts = _valid_watts(powers.get(switch))
        if watts is not None:
            load[CONF_SHED_W] = watts
        sensor = sensors.get(switch)
        if isinstance(sensor, str) and sensor:
            load[CONF_POWER_SENSOR] = sensor
        result.append(load)
    return result


def migrate_legacy(data, options):
    """Return (data, options, loads) for the 1.1 -> 1.2 migration.

    Options take precedence over data, exactly like the runtime merge
    ``{**entry.data, **entry.options}``. Only the three load keys are
    removed; every other key, known or unknown, is kept unchanged.
    """
    loads = legacy_loads({**data, **options})
    new_data = {k: v for k, v in data.items() if k not in LEGACY_KEYS}
    new_options = {k: v for k, v in options.items() if k not in LEGACY_KEYS}
    return new_data, new_options, loads


CONF_NAME = "_name"  # transient: subentry name for tie-breaking, never stored


def _natural(text):
    """Case-insensitive, numbers by value (like the HA frontend list)."""
    return [int(part) if part.isdigit() else part.casefold()
            for part in re.split(r"(\d+)", text or "")]


def ordered_loads(loads):
    """Sort by priority (1 = shed first); equal priorities alphabetically by
    name, as the HA frontend lists the subentries; then insertion order."""
    def key(item):
        index, load = item
        try:
            prio = int(load.get(CONF_PRIORITY))
        except (TypeError, ValueError):
            prio = 10**6
        return (prio, _natural(load.get(CONF_NAME)), index)
    return [load for _, load in sorted(enumerate(loads), key=key)]


def flat_settings(loads):
    """Classic flat keys as consumed by the coordinator."""
    switches, powers, sensors = [], {}, {}
    for load in ordered_loads(loads):
        switch = load.get(CONF_SWITCH)
        if not isinstance(switch, str) or switch in switches:
            continue
        switches.append(switch)
        watts = _valid_watts(load.get(CONF_SHED_W))
        if watts is not None:
            powers[switch] = watts
        sensor = load.get(CONF_POWER_SENSOR)
        if isinstance(sensor, str) and sensor:
            sensors[switch] = sensor
    return {CONF_LOADS: switches, CONF_RESTORE_POWERS: powers,
            CONF_LOAD_POWER_SENSORS: sensors}


def load_settings(entry):
    """Flat load keys from the entry's load subentries.

    An entry without load subentries but with legacy keys (not yet migrated)
    keeps its legacy values, so the result never silently drops loads.
    """
    subentries = getattr(entry, "subentries", None) or {}
    loads = [{**sub.data, CONF_NAME: base_name(getattr(sub, "title", ""))}
             for sub in subentries.values()
             if getattr(sub, "subentry_type", None) == SUBENTRY_LOAD]
    if not loads:
        loads = legacy_loads({**entry.data, **entry.options})
    return flat_settings(loads)


def next_priority(loads):
    prios = []
    for load in loads:
        try:
            prios.append(int(load.get(CONF_PRIORITY)))
        except (TypeError, ValueError):
            continue
    return max(prios, default=0) + 1


# Subentry title: "<priority> · <name> · <W> W · 📈". HA shows only the
# title per subentry, so the key facts go there. The name part is kept when
# the user renames the subentry in HA; only prefix and suffix are rebuilt.
_TITLE = re.compile(r"^\d+ · (?P<name>.*?)(?: · \d+(?:\.\d+)? W)?(?: · 📈)?$")


def base_name(title):
    match = _TITLE.match(title or "")
    return match.group("name") if match else (title or "")


def load_title(name, load):
    parts = [str(load.get(CONF_PRIORITY, "?")), name]
    watts = _valid_watts(load.get(CONF_SHED_W))
    if watts is not None:
        parts.append(f"{watts:g} W")
    if load.get(CONF_POWER_SENSOR):
        parts.append(SENSOR_MARK)
    return " · ".join(parts)
