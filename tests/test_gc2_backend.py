"""GC2 telemetry contracts without Home Assistant runtime."""
import importlib.util
from pathlib import Path
from datetime import datetime, timezone, timedelta

spec = importlib.util.spec_from_file_location("gc2", Path(__file__).resolve().parents[1] / "custom_components/brewassistant/grainfather_fermenter/gc2.py")
gc2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gc2)
NOW = datetime(2026, 12, 3, tzinfo=timezone.utc)


def observation(value, unit, age=0):
    return {"entity": "sensor.external", "value": value, "unit": unit,
            "observed_at": NOW - timedelta(seconds=age)}


def test_optional_telemetry_and_uncalibrated_power():
    assert gc2.build_gc2_snapshot(now=NOW)["status"] == "not_configured"
    s = gc2.build_gc2_snapshot(power=observation(0.15, "kW"), now=NOW)
    assert s["power"]["value"] == 150
    assert s["status"] == "monitoring"
    assert s["compressor_state"] == "unknown"
    assert s["coolant"]["status"] == "not_configured"
    assert not s["control_allowed"]


def test_calibrated_inference_and_stale_rejection():
    for power, expected in [(100, "inferred_running"), (5, "inferred_not_running")]:
        s = gc2.build_gc2_snapshot(power=observation(power, "W"), threshold_w="100", now=NOW)
        assert s["compressor_state"] == expected
        assert s["pump_state"] == s["flow_state"] == "unverified"
    for age in (301, -60):
        s = gc2.build_gc2_snapshot(power=observation(150, "W", age), threshold_w=100, now=NOW)
        assert s["power"]["value"] is None
        assert s["compressor_state"] == "unknown"


def test_invalid_units_values_and_conflict():
    for value, unit in [(150, "A"), (-1, "W"), ("nan", "W")]:
        s = gc2.build_gc2_snapshot(power=observation(value, unit), threshold_w=100, now=NOW)
        assert s["compressor_state"] == "unknown"
    s = gc2.build_gc2_snapshot(power=observation(150, "W"), supply={"entity": "switch.gc2", "value": "off"}, threshold_w=100, now=NOW)
    assert s["status"] == "conflict"
    assert s["compressor_state"] == "unknown"


def test_energy_and_temperature_units():
    s = gc2.build_gc2_snapshot(energy=observation(1200, "Wh", 3600),
                               coolant=observation(32, "°F"), now=NOW)
    assert s["energy"]["value"] == 1.2
    assert s["coolant"]["value"] == 0
    assert s["status"] == "partial_telemetry"
