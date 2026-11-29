# BrewAssistant Python backend layout

Status: active development  
Code snapshot documented: 2026-09-24

This directory contains the Home Assistant integration entry points plus the Python-owned BrewAssistant backend domains.

The code-local `README.md` files are the first place to check when changing backend ownership or control boundaries. Longer documents under `docs/` provide design history, test notes and deeper background, but may describe an earlier implementation state.

## Directory map

| Directory | Role | Control level |
| --- | --- | --- |
| [`brewday/`](./brewday/) | Normalized Brewday Runtime, Manual Brewday, stage interpretation, physical timing and flight recorder | Runtime/state ownership; no generic hardware control |
| [`brewzilla/`](./brewzilla/) | BrewZilla/RAPT hot-side adapter and physical control/safety chain | Hardware control with phase authority, guards and ABORT |
| [`cooling/`](./cooling/) | Cooling Runtime v2, CFC/immersion/manual cooling and cooling advice | Read/advice today; BrewZilla wort pump is operator-owned |
| [`fermentation_tracking/`](./fermentation_tracking/) | Independent SG/temperature observations, calculations and readiness | Read/track only |
| [`fermentation_chamber/`](./fermentation_chamber/) | Chamber-air recommendation and supervised climate target bridge | Recommendation + Supervised Apply |
| [`grainfather_fermenter/`](./grainfather_fermenter/) | Grainfather fermentation-device discovery plus GF30 thermal/preflight diagnostics, persistent manual/Pill history, dual-sensor safe-point and optional GC2 coolant/supply telemetry | Read-only/fail-passive; no GF30/pump/GC2 write; future Supervised Apply target bridge only after live validation |
| [`fermentation/`](./fermentation/) | Compatibility imports for the separated fermentation backends | Compatibility only |
| [`carbonation_backend/`](./carbonation_backend/) | Persistent carbonation session and pressure/volume guidance | Read/guidance only |
| [`climate_backend/`](./climate_backend/) | Kegerator Climate Supervisor | Direct climate-target adjustment when enabled/in scope |
| [`kegerator/`](./kegerator/) | Serving-fridge guard, fan control/model and serving presets | Policy-mediated fan/legacy guard actions |
| [`modules/`](./modules/) | Capability/module manifests and registry | Metadata only |
| [`shared/`](./shared/) | Cross-domain helpers, currently rolling temperature statistics | Read-only support |
| `brand/` | Home Assistant integration artwork | Assets only |
| `translations/` | Home Assistant strings (`en`, `sv`) | Presentation only |

The reserved `grainfather` module in the module registry remains the future **hot-side** adapter for Grainfather brewing systems such as G30/G40-class hardware. `grainfather_fermenter/` is deliberately separate and must not take over that reservation.

## Root files

The Home Assistant platform entry files stay at the integration root:

```text
sensor.py
binary_sensor.py
switch.py
button.py
select.py
number.py
```

They should primarily register/route entities into backend code rather than become new backend domains.

Other important root services:

- `__init__.py` wires startup, runtime loading, service registration and the current kegerator restart restore helper.
- `coordinator.py` provides normalized integration data used by several read-only domains.
- `control_policy.py` is the common action-policy layer used by selected backends such as the kegerator.
- `supervised_apply.py` owns the generic pending/confirm/reject flow used by backends such as `fermentation_chamber` and generic BrewZilla positive actions.
- `configured_entities.py` and `const.py` centralize configured source entities and constants.
- `source_health.py`, `smart_recommendations.py`, `next_action.py`, `workflow.py` and `runtime.py` are core/support surfaces rather than standalone hardware backends.

## Ownership rules that cross directories

### Brewday -> BrewZilla

`brewday` owns normalized process intent. `brewzilla` converts trusted hot-side intent into BrewZilla/RAPT control decisions. Brewday Runtime must remain usable without BrewZilla.

### External process-temperature handoff

```text
Heat strike -> Mash -> Mash out -> Sparge -> Pre-boil
  owner: hot-side Brewday/BrewZilla path

Boil starts
  hot-side releases external process probe

Chill -> Transfer
  owner: Cooling
  role: CFC wort-out/process temperature when counterflow cooling is selected
```

The BrewZilla internal temperature remains the kettle/safety temperature and must not silently replace an owned CFC outlet sensor.

### Fermentation split

`fermentation_tracking` owns observations and fermentation state calculations. Physical temperature actuation is delegated to exactly one selected provider. The current provider is `fermentation_chamber`; `grainfather_fermenter` is the prepared alternative for Grainfather fermentation hardware such as GF30. The legacy `fermentation/` package only preserves old imports/registrations.

```text
                    fermentation_tracking
                           |
                    target/recommendation
                           |
              +------------+------------+
              |                         |
 fermentation_chamber            grainfather_fermenter
 current chamber provider        future GF30 provider
```

The GF30 path is currently read-only. It may persist manual/Pill preflight observations and expose diagnostic sensors, but it does not actuate GF30, pump, GC2 supply or coolant setpoint. A future target write must pass through BrewAssistant Supervised Apply first and must not be enabled until real hardware/service readback has been validated. Both physical providers must never control the same fermentation simultaneously.

### Kegerator split

The Home Assistant climate integration owns normal compressor regulation. `climate_backend` adjusts the climate target when its supervisor is enabled and carbonation/serving scope is active. `kegerator/fan_control.py` owns only the circulation fan. `kegerator/guard.py` is a separate legacy/policy-mediated compressor guard and restart watchdog and should not be confused with the Climate Supervisor.

## Documentation rule

When backend behavior changes, update the README in the owning directory in the same PR. Document:

1. responsibility and explicit non-responsibilities;
2. source data and owned state;
3. physical writes, if any;
4. safety/confirmation boundaries;
5. persistence or in-memory state;
6. important public entities/services;
7. compatibility layers and known implementation gaps.
