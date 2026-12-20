"""Pure operating-mode rules for the V15 load-shedding controller.

These modes affect central load shedding, not independently opted-in evcc
charging or PV appliance scheduling. Demo is never restored after a reload.
"""

MODE_OFF = "off"
MODE_ACTIVE = "active"
MODE_TRIAL = "trial"
MODE_DEMO = "demo"

OPERATING_MODES = (MODE_OFF, MODE_ACTIVE, MODE_TRIAL, MODE_DEMO)


def current_mode(monitor):
    """Derive the one selected mode from the existing runtime flags."""
    if monitor.demo_data:
        return MODE_DEMO
    if monitor.enabled and not monitor.simulation:
        return MODE_ACTIVE
    if monitor.simulation:
        return MODE_TRIAL
    return MODE_OFF


def restored_mode(previous_mode, previous_live_on, restore_enabled):
    """Restore explicit opt-in state; default to safe, non-switching trial.

    Old releases only stored the on/off state of the live-control switch;
    upgrading from them preserves active when explicitly authorized.
    """
    if not restore_enabled:
        return MODE_TRIAL
    if previous_mode in (MODE_OFF, MODE_ACTIVE, MODE_TRIAL):
        return previous_mode
    if previous_mode == MODE_DEMO:
        return MODE_TRIAL
    return MODE_ACTIVE if previous_live_on else MODE_TRIAL
