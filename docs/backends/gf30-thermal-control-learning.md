# GF30: thermal learning and GC2 — current architecture

Updated 2026-11-29. The DIY freezer design is retired. Its previous documentation remains available in Git history. Historical observations must not be interpreted as GC2 measurements.

## Ownership

- GF30 controller owns beer-temperature regulation and heating/cooling demand. GC2 owns coolant regulation. Neither BrewAssistant nor HA controls GC2 supply, setpoint or pump.
- FermZilla chamber remains a separate provider. Brewfather supplies the recipe; BrewAssistant tracking and supervised target proposals remain provider-independent.
- Optional coolant temperature and external cooler power/supply telemetry are read-only. Missing coolant temperature prevents coolant-based learning, not fermentation or power observation. Compressor classification requires GC2 field validation. Pump operation and flow are unverified.

## Thermal learning and safe-point

Preserve persistent manual/Pill observations, dual-sensor temperature comparisons, source freshness and passive heat/cool rates. Conflicting or stale beer-temperature observations must inhibit new automatic recommendations and be surfaced; never create a competing temperature controller. Learning must not issue actuator commands. A GF30 cooling signal is only a command/expected activity, not proof of flow or heat transfer. Actual beer-temperature response can be observed independently.

## Cold crash

Requires explicit operator confirmation and suck-back protection. No automatic GC2 power or target writes. Validate coolant mixture and hardware limits using manufacturer instructions independently of BA telemetry.

## Historical evidence

The 2026-09-26 DIY coolant test remains a historical record: [field note](../gf30-coolant-field-note-2026-09-26.md). Earlier GF30 electrical pump signatures are not transferable to GC2 and must not be used to claim pump operation. Preserve old records without using them as GC2 calibration.
