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


def test_gc2_options_are_exposed_and_blank_disables_calibration():
    import ast
    from types import SimpleNamespace
    root = Path(__file__).resolve().parents[1] / "custom_components/brewassistant"
    flow = ast.parse((root / "config_flow.py").read_text())
    keys = next(n.value for n in flow.body if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "CONFIG_KEYS" for t in n.targets))
    assert {"CONF_GC2_ENERGY_ENTITY", "CONF_GC2_COMPRESSOR_THRESHOLD_W"} <= {n.id for n in keys.elts}
    coordinator = ast.parse((root / "coordinator.py").read_text())
    helper = next(n for n in coordinator.body if isinstance(n, ast.FunctionDef)
                  and n.name == "_optional_gc2_mapping")
    namespace = {"ConfigEntry": object}
    exec(compile(ast.Module(body=[helper], type_ignores=[]), "<test>", "exec"), namespace)
    entry = SimpleNamespace(options={"threshold": ""}, data={"threshold": "100"})
    assert namespace["_optional_gc2_mapping"](entry, "threshold", "") == ""


def test_manual_loop_topology_and_gca_demand():
    def signal(entity, value):
        return {"entity": entity, "value": value}
    gf = {"provider": "gf30", "cooling": signal("binary_sensor.gf_cool", "on"),
          "heating": signal("binary_sensor.gf_heat", "off")}
    gca = {"provider": "gca", "cooling": signal("binary_sensor.gca_cool", "off"),
           "heating": signal("binary_sensor.gca_heat", "on")}
    s = gc2.build_gc2_snapshot(loop_count="2", loops=[gf, gca], now=NOW)
    assert s["loop_1"]["state"] == "cooling_requested"
    assert s["loop_2"]["state"] == "heating_requested"
    assert s["cooling_demand_count"] == 1
    assert s["compressor_state"] == "unknown"
    s = gc2.build_gc2_snapshot(loop_count="1", loops=[gf, gca], now=NOW)
    assert s["loop_2"]["state"] == "not_connected"
    assert s["cooling_demand_count"] == 1
    s = gc2.build_gc2_snapshot(loop_count="2", loops=[gf], now=NOW)
    assert s["cooling_demand_count"] is None
    assert s["known_cooling_requests"] == 1
    assert s["loop_2"]["state"] == "unknown"
    assert gc2.build_loop_snapshot("3")["loop_count"] is None
    assert gc2.build_loop_snapshot(2, [gf, gf])["cooling_demand_count"] is None


def test_conflicting_demand_and_invalid_source():
    raw = {"cooling": {"entity": "binary_sensor.c", "value": "on"},
           "heating": {"entity": "binary_sensor.h", "value": "on"}}
    s = gc2.build_loop_snapshot(1, [raw])
    assert s["loop_1"]["state"] == "conflict"
    assert s["cooling_demand_count"] is None
    raw["cooling"]["entity"] = "switch.c"
    assert gc2.build_loop_snapshot(1, [raw])["loop_1"]["state"] == "unknown"
