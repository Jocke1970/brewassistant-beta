"""Pure read-only GC2 telemetry normalization and conservative inference."""
from datetime import datetime, timezone
from math import isfinite


def _number(value):
    try:
        result = float(str(value).replace(",", "."))
    except (ValueError, TypeError):
        return None
    return result if isfinite(result) else None


def _observation(raw, kind, now):
    raw = raw or {}
    entity = raw.get("entity")
    value = _number(raw.get("value"))
    unit = raw.get("unit")
    stamp = raw.get("observed_at")
    age = None
    if isinstance(stamp, datetime):
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        age = (now - stamp).total_seconds()
    if kind == "power":
        value = value * 1000 if value is not None and unit == "kW" else value if unit == "W" else None
    elif kind == "energy":
        value = value / 1000 if value is not None and unit == "Wh" else value if unit == "kWh" else None
    elif kind == "coolant":
        value = (value - 32) * 5 / 9 if value is not None and unit == "°F" else value if unit == "°C" else None
    if kind != "coolant" and value is not None and value < 0:
        value = None
    if value is not None and not isfinite(value):
        value = None
    if not entity:
        status = "not_configured"
    elif value is None:
        status = "invalid_or_unavailable"
    elif age is None or age < -5:
        status = "invalid_timestamp"
    elif kind != "energy" and age > 300:
        status = "stale"
    else:
        status = "observed" if kind == "energy" else "fresh"
    return {"entity": entity, "value": value if status in ("fresh", "observed") else None,
            "status": status, "age_seconds": round(max(0, age), 1) if age is not None else None}


def build_gc2_snapshot(*, power=None, energy=None, coolant=None, supply=None,
                       threshold_w=None, now=None, loop_count=1, loops=None):
    """No actuator calls; threshold inference is opt-in and not physical proof."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    p = _observation(power, "power", now)
    e = _observation(energy, "energy", now)
    t = _observation(coolant, "coolant", now)
    supply = supply or {}
    supply_state = str(supply.get("value")).lower()
    if not supply.get("entity") or supply_state not in ("on", "off"):
        supply_state = "unknown"
    threshold = _number(threshold_w)
    calibrated = threshold is not None and threshold > 0
    compressor = "unknown"
    if p["value"] is None:
        reason = "power_not_fresh"
    elif not calibrated:
        reason = "threshold_not_calibrated"
    elif supply_state == "off" and p["value"] >= threshold:
        reason = "supply_power_conflict"
    elif p["value"] >= threshold:
        compressor, reason = "inferred_running", "power_at_or_above_threshold"
    else:
        compressor, reason = "inferred_not_running", "power_below_threshold"
    if reason == "supply_power_conflict":
        status = "conflict"
    elif p["status"] == "fresh":
        status = "monitoring"
    elif any(x["entity"] for x in (p, e, t)) or supply.get("entity"):
        status = "partial_telemetry" if p["status"] == "not_configured" or t["value"] is not None or e["value"] is not None else "power_unavailable"
    else:
        status = "not_configured"
    topology = build_loop_snapshot(loop_count, loops)
    return {**topology, "status": status, "power": p, "energy": e, "coolant": t,
            "supply_state": supply_state, "supply_entity": supply.get("entity"),
            "compressor_state": compressor, "compressor_reason": reason,
            "threshold_w": threshold if calibrated else None,
            "pump_state": "unverified", "flow_state": "unverified",
            "control_allowed": False}


def _demand_signal(raw):
    raw = raw or {}
    entity = raw.get("entity")
    value = str(raw.get("value")).lower()
    if not isinstance(entity, str) or not entity.startswith("binary_sensor.") or value not in ("on", "off"):
        value = "unknown"
    # A stable binary state is not a heartbeat; upstream availability is authoritative.
    return {"entity": entity, "state": value}


def build_loop_snapshot(loop_count, loops=None):
    """Manual topology; separate demand observations from compressor inference."""
    count = {"1": 1, "2": 2}.get(str(loop_count))
    loops = loops or []
    result = []
    for index in range(2):
        raw = loops[index] if index < len(loops) else {}
        provider = str(raw.get("provider") or ("gf30" if index == 0 else "gca")).lower()
        if provider not in ("gf30", "gca", "other"):
            provider = "unknown"
        cooling = _demand_signal(raw.get("cooling"))
        heating = _demand_signal(raw.get("heating"))
        if count is None:
            state = "unknown"
        elif index >= count:
            state = "not_connected"
        elif cooling["state"] == heating["state"] == "on":
            state = "conflict"
        elif cooling["state"] == "on":
            state = "cooling_requested"
        elif heating["state"] == "on" and cooling["state"] == "off":
            state = "heating_requested"
        elif cooling["state"] == heating["state"] == "off":
            state = "idle"
        else:
            state = "unknown"
        result.append({"provider": provider, "state": state, "cooling": cooling, "heating": heating,
                       "pump_state": "unverified", "flow_state": "unverified"})
    active = result[:count] if count is not None else []
    # Duplicate mapped sources cannot establish independent demand.
    entities = [x["cooling"]["entity"] for x in active if x["cooling"]["entity"]]
    duplicate = len(entities) != len(set(entities))
    known = sum(x["cooling"]["state"] == "on" for x in active)
    complete = count is not None and not duplicate and all(
        x["cooling"]["state"] in ("on", "off") and x["state"] != "conflict" for x in active)
    return {"loop_count": count, "loop_1": result[0], "loop_2": result[1],
            "cooling_demand_count": known if complete else None,
            "known_cooling_requests": known if count is not None and not duplicate else None,
            "loop_topology_status": "invalid_count" if count is None else "duplicate_source" if duplicate else "configured",
            "cooling_demand_complete": complete}
