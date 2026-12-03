"""Pure storage-calibration decisions. No Home Assistant imports or I/O.

This is a foundation, not a live Victron controller. A hardware adapter must
verify measurement boundaries, ownership, actuator responses and fail-safe
behaviour before applying any decision.
"""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
import math


class Phase(str, Enum):
    CHARGE = "charge"
    PAUSE = "pause"
    HOLD = "hold"
    RESTORE = "restore"
    RECOVERY = "recovery"


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def overdue(now: datetime, last_completed: datetime | None, *, start_hour=9,
            allow_first=False) -> bool:
    """Catch up a missed previous calendar month, in configured local time.

    A missing completion record is not automatic permission to charge.
    Convert timestamps to the same configured HA timezone before calling.
    Once started, a persisted session does not depend on this predicate.
    """
    if not isinstance(start_hour, int) or not 0 <= start_hour <= 23:
        raise ValueError("Invalid catch-up start hour")
    if last_completed is None:
        missed = allow_first
    else:
        delta = (now.year - last_completed.year) * 12 + now.month - last_completed.month
        missed = delta > 1
    return bool(missed and (now.day > 1 or now.hour >= start_hour))


@dataclass(frozen=True)
class ChargeBudget:
    target_a: int
    base_import_w: float | None
    available_charge_w: float
    reason: str


def charge_budget(*, grid_w, storage_ac_w, quarter_budget_w, import_limit_w,
                  ac_charge_budget_w, dc_voltage_v, voltage_ceiling_v,
                  efficiency, maximum_a, original_limit_a, margin_w,
                  measurements_valid):
    """Conservative cap; inputs must have validated units, age and sign.

    grid_w is total metered import (+), storage_ac_w is the storage-only
    AC contribution (+ charging, - discharging). It must exclude passthrough
    loads. ac_charge_budget_w is a separately validated absolute charging
    allowance for the inverter AC circuit, not a breaker rating. The adapter
    must independently enforce actual AC current and quarter-hour limits.
    """
    if not measurements_valid:
        return ChargeBudget(0, None, 0, "invalid_measurements")
    vals = (grid_w, storage_ac_w, quarter_budget_w, import_limit_w,
            ac_charge_budget_w, dc_voltage_v, voltage_ceiling_v, efficiency,
            maximum_a, original_limit_a, margin_w)
    if not all(finite(v) for v in vals):
        return ChargeBudget(0, None, 0, "invalid_input")
    if not (quarter_budget_w >= 0 and import_limit_w > 0 and
            ac_charge_budget_w >= 0 and 0 < dc_voltage_v <= voltage_ceiling_v and
            0 < efficiency <= 1 and maximum_a >= 0 and
            (original_limit_a == -1 or original_limit_a >= 0) and margin_w >= 0):
        return ChargeBudget(0, None, 0, "invalid_input")
    # Account for the loss of battery discharge when raising minimum SOC.
    base = grid_w - storage_ac_w
    available = max(0.0, min(quarter_budget_w, import_limit_w) - base - margin_w)
    available = min(available, ac_charge_budget_w)
    limit = maximum_a if original_limit_a == -1 else min(maximum_a, original_limit_a)
    amps = max(0, math.floor(min(limit, available * efficiency / voltage_ceiling_v)))
    return ChargeBudget(amps, base, available, "headroom" if amps else "no_headroom")


@dataclass(frozen=True)
class Session:
    """Persist before the first actuator write; never infer from minimum SOC."""
    original_min_soc: float
    original_limit_a: float
    target_soc: float
    hold_seconds: int
    hold_elapsed_s: float = 0


@dataclass(frozen=True)
class Decision:
    phase: Phase
    target_current_a: int | None
    minimum_soc: float | None
    hold_elapsed_s: float
    reason: str


def plan_active_session(session: Session, *, soc, soc_valid, observed_seconds,
                        budget: ChargeBudget, enabled, ownership_verified,
                        startup_ready, restarted, pause_requested):
    """Plan a persisted session; restoration is a separate verified transaction.

    observed_seconds must represent continuous, fresh SOC observation since
    the previous step; no downtime can be counted. On restart or unknown SOC,
    reset the hold proof. A PAUSE asks for 0 A and retains the raised min SOC.
    The adapter must confirm 0 A is effective or enter hardware-specific
    fail-safe recovery; no decision here claims a hardware command succeeded.
    """
    valid_session = (
        all(finite(v) for v in (session.original_min_soc, session.original_limit_a,
                                session.target_soc, session.hold_seconds,
                                session.hold_elapsed_s)) and
        0 <= session.original_min_soc <= session.target_soc <= 100 and
        (session.original_limit_a == -1 or session.original_limit_a >= 0) and
        session.hold_seconds > 0 and session.hold_elapsed_s >= 0
    )
    if not valid_session or not ownership_verified:
        # Never overwrite an unknown/manual setting or restore a guessed value.
        return Decision(Phase.RECOVERY, None, None, 0, "ownership_or_snapshot_unknown")
    if not enabled:
        return Decision(Phase.RESTORE, 0, session.original_min_soc, 0, "cancelled")
    if not startup_ready or restarted:
        return Decision(Phase.PAUSE, 0, session.target_soc, 0, "startup")
    valid_soc = soc_valid and finite(soc) and 0 <= soc <= 100
    at_target = valid_soc and soc >= session.target_soc
    # The first valid target observation starts a hold; the caller must pass
    # zero for an interval with an unknown/below-target preceding observation.
    elapsed = (session.hold_elapsed_s + observed_seconds
               if at_target and finite(observed_seconds) and observed_seconds >= 0
               else 0)
    if at_target and elapsed >= session.hold_seconds:
        return Decision(Phase.RESTORE, 0, session.original_min_soc,
                        elapsed, "completed")
    if not valid_soc or pause_requested or budget.target_a <= 0:
        return Decision(Phase.PAUSE, 0, session.target_soc, elapsed,
                        "invalid_soc" if not valid_soc else "load_or_measurement_pause")
    cap = budget.target_a if session.original_limit_a == -1 else min(
        budget.target_a, math.floor(session.original_limit_a))
    if cap <= 0:
        return Decision(Phase.PAUSE, 0, session.target_soc, elapsed, "original_limit")
    return Decision(Phase.HOLD if at_target else Phase.CHARGE,
                    cap, session.target_soc, elapsed, "target_hold" if at_target else "charging")
