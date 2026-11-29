"""Pure, conservative selection of explicitly approved metered loads."""
import math


def measured_watts(state, now, stale_seconds, not_before=None):
    """Return nonnegative W from a fresh report, or None if not trustworthy."""
    if state is None:
        return None
    try:
        reported = getattr(state, "last_reported", None) or state.last_updated
        age = (now - reported).total_seconds()
        if age < -5 or age > stale_seconds:
            return None
        if not_before is not None and reported < not_before:
            return None
        unit = str(state.attributes.get("unit_of_measurement", "")).strip().lower()
        value = float(state.state)
        if unit in ("kw", "kilowatt", "kilowatts"):
            value *= 1000
        elif unit not in ("w", "watt", "watts"):
            return None
        return value if math.isfinite(value) and value >= 0 else None
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None


def choose_switch(ordered_switches, get_state, sensor_map, minimum_watts, now, stale_seconds):
    """First ON switch, except those with a fresh reading at/below threshold.

    Unmapped, unavailable, stale or invalid measurements keep the existing
    static priority behavior. This never authorizes additional switches.
    """
    for entity_id in ordered_switches:
        switch = get_state(entity_id)
        if switch is None or switch.state != "on":
            continue
        sensor_id = sensor_map.get(entity_id)
        if sensor_id:
            watts = measured_watts(
                get_state(sensor_id), now, stale_seconds,
                getattr(switch, "last_changed", None),
            )
            if watts is not None and watts <= minimum_watts:
                continue
        return entity_id
    return None
