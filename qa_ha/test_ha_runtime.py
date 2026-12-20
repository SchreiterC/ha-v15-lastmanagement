"""End-to-end V15/evcc integration tests against an in-process Home Assistant.

No connection to real HA, evcc, go-e or Victron. Test entities are local HA
states; a mock evcc service records commands, instead of forwarding them.
"""

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.v15_lastmanagement.const import (
    DOMAIN, CONF_GRID, CONF_LIMIT, CONF_RESERVE, CONF_REVERSED, CONF_LOADS,
    CONF_STALE, CONF_EVCC_CONFIGURED, CONF_EVCC_CURRENT, CONF_EVCC_MODE,
    CONF_DYNAMIC_LOADS, CONF_LOAD_POWER_SENSORS, CONF_LOAD_MIN_W,
    CONF_EVCC_POWER, CONF_EVCC_PHASES, CONF_EVCC_FIXED_PHASES,
    CONF_EVCC_MIN_A, CONF_EVCC_MAX_A, CONF_EVCC_VOLTAGE, CONF_EVCC_MARGIN_W,
    CONF_EVCC_STABLE_S, CONF_EVCC_STEP_S, CONF_EVCC_ALLOW_PAUSE,
    CONF_RESTART_LIVE,
    CONF_RESTART_PV, CONF_PV_ENABLED, CONF_PV_SELECTED, CONF_PV_ARM,
    CONF_COST_CONFIGURED, CONF_COST_REGION, CONF_COST_MODE,
    CONF_PV_FORECAST, CONF_PV_EARLIEST, CONF_PV_DEADLINE,
    CONF_PV_DURATION, CONF_PV_MIN_WH, CONF_PV_WATTS, CONF_PV_MARGIN,
    CONF_PV_STABLE,
)

GRID = "sensor.v15_lab_grid"
CURRENT = "select.v15_lab_max_current"
MODE = "select.v15_lab_mode"
CHARGING = "sensor.v15_lab_charge_power"
PHASES = "sensor.v15_lab_phases"

BASE = {
    CONF_GRID: GRID,
    CONF_LIMIT: 5.0,
    CONF_RESERVE: 0.5,
    CONF_REVERSED: False,
    CONF_LOADS: [],
    CONF_STALE: 120,
}
EVCC = {
    CONF_EVCC_CONFIGURED: True,
    CONF_EVCC_CURRENT: CURRENT,
    CONF_EVCC_MODE: MODE,
    CONF_EVCC_POWER: CHARGING,
    CONF_EVCC_PHASES: PHASES,
    CONF_EVCC_FIXED_PHASES: 3,
    CONF_EVCC_MIN_A: 6,
    CONF_EVCC_MAX_A: 16,
    CONF_EVCC_VOLTAGE: 230,
    CONF_EVCC_MARGIN_W: 300,
    CONF_EVCC_STABLE_S: 90,
    CONF_EVCC_STEP_S: 30,
    CONF_EVCC_ALLOW_PAUSE: False,
}


def set_virtual_states(hass: HomeAssistant):
    """Set up synthetic evcc entities inside the disposable HA instance."""
    hass.states.async_set(GRID, "1100", {"unit_of_measurement": "W"})
    hass.states.async_set(CURRENT, "16", {"options": [str(n) for n in range(6, 17)]})
    hass.states.async_set(MODE, "smart", {"options": ["off", "smart", "now"]})
    hass.states.async_set(CHARGING, "6.9", {"unit_of_measurement": "kW"})
    hass.states.async_set(PHASES, "3")


@pytest.fixture
async def v15(hass: HomeAssistant):
    set_virtual_states(hass)
    entry = MockConfigEntry(
        domain=DOMAIN, title="V15 Lab", unique_id="v15_main",
        data=BASE, options=EVCC,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    yield entry
    if entry.entry_id in hass.data.get(DOMAIN, {}):
        await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()


def entity_id(hass, entry, platform, key):
    registry = er.async_get(hass)
    result = registry.async_get_entity_id(
        platform, DOMAIN, f"{entry.entry_id}_{key}"
    )
    assert result is not None, f"Missing {platform} entity for {key}"
    return result


async def test_runtime_entities_and_disabled_by_default(hass: HomeAssistant, v15):
    """Real HA entity registry + actual integration entry setup."""
    diagnostic = entity_id(hass, v15, "sensor", "diagnosis")
    evcc_switch = entity_id(hass, v15, "switch", "evcc_live_control")
    target = entity_id(hass, v15, "sensor", "evcc_target_current")

    assert hass.states.get(diagnostic) is not None
    assert hass.states.get(target) is not None
    assert hass.states.get(evcc_switch).state == "off"
    assert hass.states.get(entity_id(hass, v15, "switch", "live_control")).state == "off"
    diag_attrs = hass.states.get(diagnostic).attributes
    assert diag_attrs["evcc_configured"] is True
    assert diag_attrs["evcc_live_control"] is False


async def test_explicit_service_enable_then_reload_disables(hass: HomeAssistant, v15):
    """HA switch service allows opt-in; reloading must not restore consent."""
    switch_id = entity_id(hass, v15, "switch", "evcc_live_control")
    await hass.services.async_call("switch", "turn_on", {"entity_id": switch_id}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(switch_id).state == "on"
    assert await hass.config_entries.async_reload(v15.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(switch_id).state == "off"


async def test_opt_in_live_shedding_restored_after_reload(hass: HomeAssistant):
    """Real HA RestoreEntity must preserve only explicit consented mode."""
    set_virtual_states(hass)
    load = "switch.v15_dummy_load"
    hass.states.async_set(load, "on")
    entry = MockConfigEntry(
        domain=DOMAIN, title="V15 Restore Lab", unique_id="v15_main",
        data={**BASE, CONF_LOADS: [load]},
        options={CONF_RESTART_LIVE: True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    live = entity_id(hass, entry, "switch", "live_control")
    simulation = entity_id(hass, entry, "switch", "simulation")
    assert hass.states.get(live).state == "off"
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": live}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(live).state == "on"
    assert hass.states.get(simulation).state == "off"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(live).state == "on"
    assert hass.states.get(simulation).state == "off"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_opt_in_pv_live_restores_without_reusing_old_arm(
    hass: HomeAssistant, monkeypatch
):
    """PV live switch restored, but ON arm from previous session invalid."""
    from custom_components.v15_lastmanagement.pv_start import V15PvStartController
    from datetime import datetime, timedelta, timezone

    arm = "input_boolean.v15_test_arm"
    selected = "select.v15_test_dishwasher"
    op = "sensor.v15_test_operation"
    door = "sensor.v15_test_door"
    remote = "binary_sensor.v15_test_remote"
    remote_start = "binary_sensor.v15_test_remote_start"
    online = "binary_sensor.v15_test_online"
    forecast = "sensor.v15_test_pv"

    def fake_resolve(self):
        self.selected = selected
        self.operation = op
        self.door = door
        self.remote = remote
        self.remote_start = remote_start
        self.connectivity = online
        self.device_id = "virtual-home-connect-device"
        self.missing_entities = []

    monkeypatch.setattr(V15PvStartController, "resolve", fake_resolve)
    set_virtual_states(hass)
    hass.states.async_set(arm, "on")
    hass.states.async_set(selected, "dishcare_dishwasher_program_eco_50")
    hass.states.async_set(op, "ready")
    hass.states.async_set(door, "closed")
    hass.states.async_set(remote, "on")
    hass.states.async_set(remote_start, "on")
    hass.states.async_set(online, "on")
    hass.states.async_set(forecast, "0", {"wh_period_15m": {}})

    entry = MockConfigEntry(
        domain=DOMAIN, title="PV Restart Lab", unique_id="v15_main",
        data={**BASE,
              CONF_PV_ENABLED: True,
              CONF_PV_SELECTED: selected,
              CONF_PV_ARM: arm,
              CONF_PV_FORECAST: forecast,
              CONF_PV_EARLIEST: "09:00",
              CONF_PV_DEADLINE: "15:00",
              CONF_PV_DURATION: 240,
              CONF_PV_MIN_WH: 1500,
              CONF_PV_WATTS: 2500,
              CONF_PV_MARGIN: 300,
              CONF_PV_STABLE: 90},
        options={CONF_RESTART_PV: True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    pv = entity_id(hass, entry, "switch", "pv_start_live")
    assert hass.states.get(pv).state == "off"
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": pv}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(pv).state == "on"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(pv).state == "on"
    monitor = hass.data[DOMAIN][entry.entry_id]
    assert monitor.pv.require_fresh_arm is True
    assert monitor.pv.arm_seen_off is False
    assert monitor.pv._fresh_arm_ready() is False
    assert monitor.pv.require_fresh_arm is True
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_default_live_shedding_remains_off_after_reload(hass: HomeAssistant):
    """Existing users are not changed by new optional recovery settings."""
    set_virtual_states(hass)
    load = "switch.v15_dummy_load"
    hass.states.async_set(load, "on")
    entry = MockConfigEntry(
        domain=DOMAIN, title="V15 Default Lab", unique_id="v15_main",
        data={**BASE, CONF_LOADS: [load]}, options={},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    live = entity_id(hass, entry, "switch", "live_control")
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": live}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(live).state == "on"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(live).state == "off"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_no_evcc_commands_without_opt_in(hass: HomeAssistant, v15):
    """Sensor events alone must never issue charger commands."""
    calls = []
    async def record(call):
        calls.append(dict(call.data))
    hass.services.async_register("select", "select_option", record)
    # Move the virtual grid sensor: updates run through Home Assistant events.
    hass.states.async_set(GRID, "4000", {"unit_of_measurement": "W"})
    await hass.async_block_till_done()
    hass.states.async_set(GRID, "500", {"unit_of_measurement": "W"})
    await hass.async_block_till_done()
    assert calls == []
    switch_id = entity_id(hass, v15, "switch", "evcc_live_control")
    assert hass.states.get(switch_id).state == "off"


async def test_integration_user_flow_shows_evcc_settings(hass: HomeAssistant):
    """The actual configuration flow must expose an optional evcc page."""
    set_virtual_states(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**BASE, CONF_EVCC_CONFIGURED: True}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "evcc"
    fields = {key.schema for key in result["data_schema"].schema}
    assert CONF_EVCC_CURRENT in fields
    assert CONF_EVCC_MODE in fields
    assert CONF_EVCC_POWER in fields


async def test_network_tariff_sensors_are_opt_in_and_informational(hass: HomeAssistant):
    """An actual HA config entry exposes three cost-preview entities."""
    from datetime import timedelta
    from homeassistant.util import dt as dt_util
    set_virtual_states(hass)
    entry = MockConfigEntry(
        domain=DOMAIN, title="V15 Tariff Lab", unique_id="v15_main",
        data=BASE,
        options={
            CONF_COST_CONFIGURED: True,
            CONF_COST_MODE: "draft2027",
            CONF_COST_REGION: "Burgenland",
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    peak = entity_id(hass, entry, "sensor", "network_peak")
    charge = entity_id(hass, entry, "sensor", "network_charge")
    target = entity_id(hass, entry, "sensor", "network_potential")
    assert hass.states.get(peak).state == "unknown"
    monitor = hass.data[DOMAIN][entry.entry_id]
    now = dt_util.now().replace(minute=0, second=0, microsecond=0)
    monitor.costs.complete_slot(
        now, now + timedelta(minutes=15), 1250, 900
    )
    monitor.notify()
    await hass.async_block_till_done()
    assert float(hass.states.get(peak).state) == 5.0
    assert float(hass.states.get(charge).state) == 17.0
    assert float(hass.states.get(target).state) == 0.0
    attributes = hass.states.get(charge).attributes
    assert attributes["not_an_invoice"] is True
    # Monetary estimates must not use the "measurement" state class.
    assert "state_class" not in attributes
    assert "state_class" not in hass.states.get(target).attributes
    assert hass.states.get(peak).attributes["state_class"] == "measurement"
    assert "Entwurf" in attributes["legal_status"]
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_no_hardware_connection_after_unload(hass: HomeAssistant, v15):
    """After a real HA unload, no active V15 runtime remains."""
    from custom_components.v15_lastmanagement.const import DOMAIN
    assert v15.entry_id in hass.data[DOMAIN]
    assert await hass.config_entries.async_unload(v15.entry_id)
    await hass.async_block_till_done()
    assert v15.entry_id not in hass.data[DOMAIN]


async def test_real_ha_service_path_reduces_virtual_evcc_current(
    hass: HomeAssistant, v15, freezer
):
    """Drive actual state events and the real HA service bus, never a device."""
    from datetime import datetime, timedelta, timezone

    calls = []

    async def virtual_select_service(call):
        calls.append((call.data["entity_id"], call.data["option"]))
        entity = call.data["entity_id"]
        if entity == CURRENT:
            hass.states.async_set(
                CURRENT, str(call.data["option"]),
                {"options": [str(n) for n in range(6, 17)]},
            )
        elif entity == MODE:
            hass.states.async_set(
                MODE, str(call.data["option"]),
                {"options": ["off", "smart", "now"]},
            )
        else:
            raise AssertionError(f"Unexpected select entity: {entity}")

    # The intercepted select service is the *only* charger endpoint.
    hass.services.async_register("select", "select_option", virtual_select_service)
    start = datetime(2026, 11, 10, 13, 0, tzinfo=timezone.utc)
    freezer.move_to(start)
    # HA preserves last_updated when only reporting the same state. Recreate
    # the virtual states under the frozen test clock so freshness is genuine.
    for lab_entity in (GRID, CURRENT, MODE, CHARGING, PHASES):
        hass.states.async_remove(lab_entity)
    set_virtual_states(hass)
    await hass.async_block_till_done()
    from homeassistant.util import dt as dt_util
    assert abs((dt_util.utcnow() - hass.states.get(CHARGING).last_updated).total_seconds()) < 5
    evcc_switch = entity_id(hass, v15, "switch", "evcc_live_control")
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": evcc_switch}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(evcc_switch).state == "on"

    # More than two simulated minutes, sampled every five seconds, are needed
    # to satisfy the 95% quarter-hour coverage requirement.
    for second in range(0, 146, 5):
        freezer.move_to(start + timedelta(seconds=second))
        hass.states.async_set(
            GRID, "9000", {"unit_of_measurement": "W"}, force_update=True
        )
        hass.states.async_set(
            CHARGING, "6.9", {"unit_of_measurement": "kW"}, force_update=True
        )
        await hass.async_block_till_done()

    assert (CURRENT, "6") in calls
    assert all(option != "now" for _, option in calls)


async def test_metered_load_setup_and_selection(hass: HomeAssistant):
    """Actual HA setup, state reads and optional config flow; no hardware."""
    set_virtual_states(hass)
    a, b = "switch.metered_a", "switch.metered_b"
    pa, pb = "sensor.metered_a_power", "sensor.metered_b_power"
    for entity in (a, b):
        hass.states.async_set(entity, "on")
    hass.states.async_set(pa, "2", {"unit_of_measurement": "W"})
    hass.states.async_set(pb, "0.8", {"unit_of_measurement": "kW"})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**BASE, CONF_LOADS: [a, b], CONF_DYNAMIC_LOADS: True}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "load_power"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_LOAD_MIN_W: 10, a: GRID, b: pb}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"]["base"] == "load_power_sensor_conflict"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_LOAD_MIN_W: 10, a: pa, b: pb}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    entry = result["result"]
    # Loads are stored as config subentries, in list order.
    assert CONF_LOAD_POWER_SENSORS not in entry.data
    loads = sorted((sub.data for sub in entry.subentries.values()), key=lambda d: d["priority"])
    assert [(d["switch_entity"], d.get("power_sensor")) for d in loads] == [(a, pa), (b, pb)]
    monitor = hass.data[DOMAIN][entry.entry_id]
    assert monitor._first_on_switch() == b
    assert not monitor.enabled
    hass.states.async_set(pa, "100", {"unit_of_measurement": "W"})
    await hass.async_block_till_done()
    assert monitor._first_on_switch() == a
    hass.states.async_set(pa, "unavailable", {"unit_of_measurement": "W"})
    await hass.async_block_till_done()
    assert monitor._first_on_switch() == a
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_last_completed_quarter_without_cost_preview(
    hass: HomeAssistant, v15, freezer
):
    """The read-only sensor uses completed, real intervals, not current power."""
    from datetime import datetime, timedelta, timezone
    from homeassistant.util import dt as dt_util
    from custom_components.v15_lastmanagement.math_v15 import quarter_start

    sensor = entity_id(hass, v15, "sensor", "last_completed_quarter_kw")
    monitor = hass.data[DOMAIN][v15.entry_id]
    assert not monitor.costs.enabled
    assert hass.states.get(sensor).state == "unknown"
    freezer.move_to(datetime(2026, 12, 11, 6, 15, 2, tzinfo=timezone.utc))
    end = quarter_start(dt_util.now())
    start = end - timedelta(minutes=15)
    monitor.slot = start
    monitor.energy_wh = 1250
    monitor.coverage_s = 900
    monitor.update()
    await hass.async_block_till_done()
    state = hass.states.get(sensor)
    assert float(state.state) == 5.0
    assert state.attributes["energy_kwh"] == 1.25
    assert state.attributes["measurement_coverage_percent"] == 100
    assert state.attributes["slot_start"] == start.isoformat()
    assert state.attributes["slot_end"] == end.isoformat()
    assert state.attributes["device_class"] == "power"
    assert state.attributes["state_class"] == "measurement"

    # A new current-slot reading must not overwrite the previous quarter.
    monitor.energy_wh = 100
    monitor.update()
    await hass.async_block_till_done()
    assert float(hass.states.get(sensor).state) == 5.0

    # Low coverage in the next completed quarter invalidates the displayed
    # value instead of carrying the older, plausible-looking value forward.
    freezer.move_to(datetime(2026, 12, 11, 6, 30, 2, tzinfo=timezone.utc))
    monitor.coverage_s = 100
    monitor.update()
    await hass.async_block_till_done()
    state = hass.states.get(sensor)
    assert state.state == "unknown"
    assert state.attributes["status"] == "insufficient_coverage"

    # Synthetic demo data never appear as an observed completed quarter.
    monitor.demo_data = True
    monitor.demo_started = dt_util.now()
    monitor.energy_wh = 1250
    monitor.coverage_s = 900
    freezer.move_to(datetime(2026, 12, 11, 6, 45, 2, tzinfo=timezone.utc))
    monitor.update()
    await hass.async_block_till_done()
    state = hass.states.get(sensor)
    assert state.state == "unknown"
    assert state.attributes["status"] == "demo"


async def test_shedding_information_sensors(hass: HomeAssistant, freezer):
    """Compare real HA state readings without authorizing any load control."""
    from datetime import datetime, timezone
    from homeassistant.util import dt as dt_util
    from custom_components.v15_lastmanagement.const import CONF_RESTORE_POWERS
    from custom_components.v15_lastmanagement.math_v15 import quarter_start

    freezer.move_to(datetime(2026, 12, 11, 6, 7, 30, tzinfo=timezone.utc))
    a, b, c = "switch.capacity_a", "switch.capacity_b", "switch.capacity_c"
    pa, pb = "sensor.capacity_a", "sensor.capacity_b"
    hass.states.async_set(GRID, "6800", {"unit_of_measurement": "W"})
    for switch in (a, b, c):
        hass.states.async_set(switch, "on")
    hass.states.async_set(pa, "2.4", {"unit_of_measurement": "kW"})
    hass.states.async_set(pb, "5", {"unit_of_measurement": "W"})
    entry = MockConfigEntry(
        domain=DOMAIN, title="V15 Capacity Lab", unique_id="v15_main",
        data={**BASE, CONF_LOADS: [a, b, c], CONF_DYNAMIC_LOADS: True},
        options={CONF_LOAD_POWER_SENSORS: {a: pa, b: pb},
                 CONF_RESTORE_POWERS: {c: 600}},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    monitor = hass.data[DOMAIN][entry.entry_id]
    required = entity_id(hass, entry, "sensor", "shedding_required_kw")
    capacity = entity_id(hass, entry, "sensor", "shedding_measured_kw")
    balance = entity_id(hass, entry, "sensor", "shedding_balance_kw")
    assert hass.states.get(required).state == "unknown"
    monitor.slot = quarter_start(dt_util.now())
    monitor.energy_wh = 500
    monitor.coverage_s = 450
    monitor.update()
    await hass.async_block_till_done()
    assert float(hass.states.get(required).state) == 1.8
    assert float(hass.states.get(capacity).state) == 2.4
    attrs = hass.states.get(capacity).attributes
    assert attrs["capacity_status"] == "partial"
    assert list(attrs["unknown_switches"]) == [c]
    assert attrs["configured_maxima_w"][c] == 600
    assert hass.states.get(balance).state == "unknown"

    hass.states.async_set(c, "off")
    await hass.async_block_till_done()
    assert float(hass.states.get(balance).state) == 0.6
    assert hass.states.get(capacity).attributes["active_load_control"] is False
    assert not monitor.enabled

    hass.states.async_set(pa, "unavailable", {"unit_of_measurement": "kW"})
    await hass.async_block_till_done()
    assert float(hass.states.get(capacity).state) == 0
    assert hass.states.get(capacity).attributes["capacity_status"] == "partial"
    assert hass.states.get(balance).state == "unknown"

    monitor.energy_wh = 1126
    monitor.update()
    await hass.async_block_till_done()
    assert hass.states.get(required).state == "unknown"
    assert hass.states.get(required).attributes["reduction_status"] == "budget_exhausted"

    monitor.demo_data = True
    monitor.demo_started = dt_util.now()
    monitor.update()
    await hass.async_block_till_done()
    for sensor in (required, capacity, balance):
        assert hass.states.get(sensor).state == "unknown"
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_four_operating_modes_and_reload(hass: HomeAssistant):
    """Select and legacy switches stay synchronized, and restart consent is exact."""
    set_virtual_states(hass)
    load = "switch.v15_mode_load"
    hass.states.async_set(load, "on")
    entry = MockConfigEntry(
        domain=DOMAIN, title="V15 Mode Lab", unique_id="v15_main",
        data={**BASE, CONF_LOADS: [load]},
        options={CONF_RESTART_LIVE: True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    selector = entity_id(hass, entry, "select", "operating_mode")
    live = entity_id(hass, entry, "switch", "live_control")
    trial = entity_id(hass, entry, "switch", "simulation")
    demo = entity_id(hass, entry, "switch", "demo_data")

    async def set_mode(mode):
        await hass.services.async_call(
            "select", "select_option", {"entity_id": selector, "option": mode},
            blocking=True,
        )
        await hass.async_block_till_done()

    assert hass.states.get(selector).state == "trial"
    await set_mode("off")
    assert hass.states.get(selector).state == "off"
    assert hass.states.get(live).state == "off"
    assert hass.states.get(trial).state == "off"
    assert hass.states.get(demo).state == "off"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(selector).state == "off"

    await set_mode("active")
    assert hass.states.get(selector).state == "active"
    assert hass.states.get(live).state == "on"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(selector).state == "active"

    await set_mode("demo")
    assert hass.states.get(demo).state == "on"
    assert hass.states.get(live).state == "off"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(selector).state == "trial"
    assert hass.states.get(demo).state == "off"

    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_operating_mode_restore_disabled_is_trial(hass: HomeAssistant):
    """Opted-out reload must not reactivate loads, including from active."""
    set_virtual_states(hass)
    load = "switch.v15_mode_disabled_load"
    hass.states.async_set(load, "on")
    entry = MockConfigEntry(
        domain=DOMAIN, title="V15 Mode Default", unique_id="v15_main",
        data={**BASE, CONF_LOADS: [load]},
        options={CONF_RESTART_LIVE: False},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    selector = entity_id(hass, entry, "select", "operating_mode")
    await hass.services.async_call(
        "select", "select_option", {"entity_id": selector, "option": "active"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert hass.states.get(selector).state == "active"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(selector).state == "trial"
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
