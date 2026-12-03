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
                       threshold_w=None, now=None):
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
    return {"status": status, "power": p, "energy": e, "coolant": t,
            "supply_state": supply_state, "supply_entity": supply.get("entity"),
            "compressor_state": compressor, "compressor_reason": reason,
            "threshold_w": threshold if calibrated else None,
            "pump_state": "unverified", "flow_state": "unverified",
            "control_allowed": False}
