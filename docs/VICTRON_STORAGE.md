# Optional Victron storage integration – 0.5.0 development

**Status: draft, no live control and no release.** This branch starts with pure
calculation and session policy tests. Do not install it for Victron control.
The private YAML V7.5 remains independent. The public integration must continue
to work unchanged for installations without a storage adapter.

## Evidence and requirements

Private field test: the first complete calibration finished on 2026-12-03 at
05:19 local time. Minimum SOC and DVCC were restored, flags cleared, and measured
monthly 15-minute peak was 4.474 kW versus a 5 kW target. Restart recovery was
also field-tested. This is not a hardware certification or a test of every
fault path. Values from this installation are examples, not public defaults.

### Persistent session and ownership

- Separate calibration request/session from actual charging. Lack of power,
  stale readings, wallbox charging and ordinary load pauses request 0 A while
  retaining the calibration minimum SOC. Never reset SOC simply on a pause.
- Persist original minimum SOC and DC limit, device/entity identities, last
  confirmed and pending commands, session generation and completion timestamp
  before the first write. Resume only demonstrably owned settings. Unknown or
  corrupt ownership requires manual recovery, not guessed actuator writes.
- On HA restart/reload, first request a safe pause for a known session, verify
  fresh measurements and effective pause, then resume; do not count offline
  time toward hold. A temporary outage is not a normal session termination.
- Explicit user cancel, verified completion or a necessary device-specific
  fail-safe can lead to restoration. Stop charging before restoring minimum
  SOC and the original DC cap, verify each step and keep recovery pending on
  failure. Never overwrite manual/external edits silently.
- Calendar catch-up: missed previous month from 09:00 local on the first day,
  continue until completed even across midnight; no PV or price dependency
  for opted-in overdue sessions. No date backdating. Current-month PV and
  tariff preferences will be separate policy; an unknown last completion is
  not permission for an automatic grid charge. Target SOC/hold/interval and
  calendar/timezone configurable; use battery manufacturer's requirements.

### Power and actuator safety

- Validated grid import sign, units, measurement timestamps and boundary.
  Direct phase sum only if it measures the whole grid connection; it is not
  independent redundancy when it comes from the same meter.
- Account for disappearance of battery discharge before charging. A measured
  inverter AC flow can be used as storage-only power only if its boundary
  is verified (no passthrough loads). The V15 quarter-hour budget and an
  instantaneous import margin both constrain increases.
- Separate installation-specific AC protection/current and DC charge limits;
  never infer one from the other or override original lower limits. Do not
  change AC input settings. Hardware protection remains authoritative.
- Explicit opt-in; configurable entity IDs, range/step checks and conservative
  ramp; stale, inconsistent or missing data stops increases and requests
  pause. Independent measured current, charge power and quarter-hour safety
  checks remain active during pending commands. Unconfirmed increases or
  reductions alone are not reasons for a discharge cycle when the actual
  operating point is safe. Retry rate limited; if a required pause is not
  effective, escalate to a tested device-specific fail-safe and notify.
- Establish actual 0 A behaviour and the charge-disable fallback for each
  supported adapter. Minimum SOC does not guarantee no discharge under every
  ESS/peak shaving or outage configuration. Software is not a circuit breaker.
- Confirm all values at the command boundary; serialize device commands and
  coordinate priority/budget with evcc and switch control. No competing
  external controllers, including private YAML V7.x, for the same actuators.
- SOC at configured target continuously for configured hold duration, with
  fresh observations, not extrapolated across gaps. Only record completion
  when this proof exists; restore safely. ESS auto-recharge close to target
  must be separately validated; do not assume minimum SOC alone guarantees
  a full charge.

## Implementation stages and acceptance gates

1. Pure policy and conservative power budget (this change), regression tests.
2. HA adapter: optional config flow and translations; validated telemetry,
   persistent ownership/recovery, one serialized scheduler, diagnostics,
   initially read-only/dry run and explicitly enabled write mode.
3. Mock Victron HA runtime tests: startup, reload, missing data, delayed
   confirmations, failed 0 A, conflicts, manual overrides, calendar rollovers,
   hold reset, completion/restoration and integration removal. Include
   no-storage configuration regression (existing V15 users).
4. Simulator scenarios and real hardware tests with appropriate limits and
   no concurrent control. Validate original settings restoration and actual
   load limits throughout. Publish a beta only after the automated gates;
   do not mark real-hardware paths as tested until observed.
