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


def shedding_capacity(ordered_switches, get_state, sensor_map, maximum_watts,
                      minimum_watts, now, stale_seconds, excluded=()):
    """Read-only potential of configured switches, never a switching decision.

    Unknown and stale measurements are not zero and are not replaced with
    configured maximum restoration power. Those maxima are disclosed only
    as separate, unverified values. Duplicate sensor mappings are rejected.
    """
    sensor_counts = {}
    for sensor in sensor_map.values():
        sensor_counts[sensor] = sensor_counts.get(sensor, 0) + 1
    measured = {}
    unknown = []
    maxima = {}
    standby = []
    excluded_switches = []
    for entity_id in dict.fromkeys(ordered_switches):
        if entity_id in excluded:
            excluded_switches.append(entity_id)
            continue
        switch = get_state(entity_id)
        if switch is None or switch.state not in ("on", "off"):
            unknown.append(entity_id)
            continue
        if switch.state == "off":
            continue
        sensor = sensor_map.get(entity_id)
        watts = None
        if sensor and sensor_counts[sensor] == 1:
            watts = measured_watts(
                get_state(sensor), now, stale_seconds,
                getattr(switch, "last_changed", None),
            )
        if watts is None:
            unknown.append(entity_id)
            try:
                maximum = float(maximum_watts.get(entity_id, 0))
            except (TypeError, ValueError, OverflowError):
                maximum = 0
            if math.isfinite(maximum) and 10 <= maximum <= 25000:
                maxima[entity_id] = maximum
            continue
        if watts <= minimum_watts:
            standby.append(entity_id)
            watts = 0.0
        measured[entity_id] = watts

    total = sum(measured.values())
    if not math.isfinite(total):
        total = None
    if unknown and not measured:
        total = None
    status = ("unknown" if total is None else
              "partial" if unknown else "measured")
    return {
        "measured_w": total,
        "status": status,
        "measured_switches_w": measured,
        "unknown_switches": unknown,
        "configured_maxima_w": maxima,
        "standby_switches": standby,
        "excluded_switches": excluded_switches,
    }
