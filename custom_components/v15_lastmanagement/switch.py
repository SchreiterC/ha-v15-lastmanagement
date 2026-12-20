"""Explicitly opt-in controls. Simulation never calls Home Assistant services."""
from homeassistant.components.switch import SwitchEntity
from homeassistant.helpers.restore_state import RestoreEntity
from .const import DOMAIN, CONF_RESTART_LIVE, CONF_RESTART_PV
from .device import v15_device_info
from .operating_modes import (
    MODE_ACTIVE, MODE_DEMO, MODE_OFF, MODE_TRIAL, restored_mode,
)

async def async_setup_entry(hass, entry, async_add_entities):
    m = hass.data[DOMAIN][entry.entry_id]
    entities = [V15Control(m), V15Simulation(m), V15Demo(m)]
    if m.evcc.configured:
        entities.append(V15EvccControl(m))
    if m.pv.configured:
        entities.append(V15PvStartControl(m))
    async_add_entities(entities)

class V15BaseSwitch(SwitchEntity):
    _attr_has_entity_name = False
    def __init__(self, monitor):
        self.monitor = monitor
        self._attr_unique_id = f"{monitor.entry.entry_id}_{self.key}"
        self._attr_device_info = v15_device_info(monitor)
    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(self.monitor.subscribe(self.async_write_ha_state))


class V15RestorableSwitch(V15BaseSwitch, RestoreEntity):
    """Use HA's persistent state store only for explicitly opted-in modes."""

class V15Control(V15RestorableSwitch):
    key = "live_control"
    _attr_name = "V15 Aktive Lastabschaltung"
    _attr_icon = "mdi:transmission-tower-off"
    @property
    def is_on(self):
        return self.monitor.enabled

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        previous = await self.async_get_last_state()
        requested = restored_mode(
            previous.attributes.get("operating_mode") if previous else None,
            previous is not None and previous.state == "on",
            bool(self.monitor.config.get(CONF_RESTART_LIVE, False)),
        )
        if requested == MODE_ACTIVE and not (
            self.monitor.load_entities or self.monitor.hc.loads
        ):
            requested = MODE_TRIAL
        # The coordinator starts in trial. Only apply a different restored mode.
        if requested != MODE_TRIAL:
            await self.monitor.async_set_operating_mode(requested)

    @property
    def extra_state_attributes(self):
        return {"last_action": self.monitor.last_action,
                "configured_switches": self.monitor.load_entities,
                "operating_mode": self.monitor.operating_mode,
                "restore_enabled_after_restart": bool(
                    self.monitor.config.get(CONF_RESTART_LIVE, False))}
    async def async_turn_on(self, **kwargs):
        await self.monitor.async_set_operating_mode(MODE_ACTIVE)

    async def async_turn_off(self, **kwargs):
        await self.monitor.async_set_operating_mode(MODE_OFF)

class V15Simulation(V15BaseSwitch):
    key = "simulation"
    _attr_name = "V15 Probelauf ohne Schalten"
    _attr_icon = "mdi:test-tube"
    @property
    def is_on(self):
        # Demo internally uses simulation calculations too, but is a separate
        # user-facing mode: only one of the three legacy mode switches is ON.
        return self.monitor.operating_mode == MODE_TRIAL
    async def async_turn_on(self, **kwargs):
        await self.monitor.async_set_operating_mode(MODE_TRIAL)

    async def async_turn_off(self, **kwargs):
        await self.monitor.async_set_operating_mode(MODE_OFF)

class V15Demo(V15BaseSwitch):
    key = "demo_data"
    _attr_name = "V15 Demo mit künstlichen Messwerten"
    _attr_icon = "mdi:chart-bell-curve-cumulative"

    @property
    def is_on(self):
        return self.monitor.demo_data

    async def async_turn_on(self, **kwargs):
        await self.monitor.async_set_operating_mode(MODE_DEMO)

    async def async_turn_off(self, **kwargs):
        await self.monitor.async_set_operating_mode(MODE_TRIAL)


class V15EvccControl(V15BaseSwitch):
    """Separate, explicit opt-in for actual evcc max-current/mode control."""
    key = "evcc_live_control"
    _attr_name = "V15 evcc-Ladestromregelung"
    _attr_icon = "mdi:ev-station"

    @property
    def is_on(self):
        return self.monitor.evcc.enabled

    @property
    def extra_state_attributes(self):
        e = self.monitor.evcc
        return {
            "status": e.status,
            "original_max_current_a": e.original_current,
            "paused_by_v15": e.owned_pause,
            "last_action": e.last_action,
        }

    async def async_turn_on(self, **kwargs):
        self.monitor.evcc.activate()
        self.monitor.simulation = False
        self.monitor.update()

    async def async_turn_off(self, **kwargs):
        self.monitor.evcc.deactivate(
            "V15 evcc-Steuerung deaktiviert; Ladezustand und Stromlimit in evcc prüfen"
        )
        self.monitor.update()


class V15PvStartControl(V15RestorableSwitch):
    """Independent live enable for an explicitly armed dishwasher PV start."""
    key = "pv_start_live"
    _attr_name = "V15 PV-Programmstart"
    _attr_icon = "mdi:solar-power"

    @property
    def is_on(self):
        return self.monitor.pv.enabled

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        if not self.monitor.config.get(CONF_RESTART_PV, False):
            return
        previous = await self.async_get_last_state()
        p = self.monitor.pv
        if (previous is not None and previous.state == "on"
                and p.configured and not self.monitor.demo_data
                and all((p.selected, p.operation, p.door, p.remote,
                         p.remote_start, p.connectivity, p.device_id))):
            # Restore only observation. Never restore a one-shot consent
            # or start an appliance based on an input_boolean already ON.
            self.monitor.simulation = False
            p.restore_live_enable()
            self.monitor.update()

    @property
    def extra_state_attributes(self):
        p = self.monitor.pv
        return {
            "status": p.last_reason,
            "restore_enabled_after_restart": bool(
                self.monitor.config.get(CONF_RESTART_PV, False)),
            "fresh_arm_required": p.require_fresh_arm,
            "arm_seen_off": p.arm_seen_off,
            "missing_home_connect_entities": list(getattr(p, "missing_entities", [])),
            "selected_program_entity": p.selected,
            "operation_state_entity": p.operation,
            "door_entity": p.door,
            "remote_control_entity": p.remote,
            "remote_start_entity": p.remote_start,
            "connectivity_entity": p.connectivity,
            "planned_start": p.planned_start,
            "planned_energy_wh": p.planned_wh,
            "last_attempt": p.last_attempt,
            "confirmation_pending": p.pending_until is not None,
        }

    async def async_turn_on(self, **kwargs):
        p = self.monitor.pv
        if not p.configured or not all(
            (p.selected, p.operation, p.door, p.remote, p.remote_start,
             p.connectivity, p.device_id)
        ):
            raise ValueError("Home Connect dishwasher entities are incomplete")
        if self.monitor.demo_data:
            raise ValueError("Synthetic demo active")
        self.monitor.simulation = False
        p.enabled = True
        self.monitor.update()

    async def async_turn_off(self, **kwargs):
        self.monitor.pv.deactivate()
        self.monitor.update()
