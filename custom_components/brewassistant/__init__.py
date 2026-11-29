"""BrewAssistant custom integration.

BrewAssistant Python Core exposes normalized brewing state from Home Assistant
and Python-owned runtime stores. Legacy YAML/helper sync is intentionally not
maintained in the Python-only branch.
"""

from __future__ import annotations

from datetime import datetime, timezone
import asyncio
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError

from .brewday.brewday_audit import (
    async_clear_brewday_audit_log,
    async_load_brewday_audit_log,
    async_record_brewday_audit_event,
    async_record_brewday_audit_snapshot,
    async_start_brewday_audit_log,
    async_stop_brewday_audit_log,
)
from .brewday.brewday_audit_autostart import async_setup_brewday_audit_autostart
from .brewday.brewday_refresh import request_manual_brewfather_refresh
from .brewzilla.brewzilla_mash_in_gate import (
    async_confirm_mash_in_complete,
    async_mark_mash_in_started,
    async_start_mash_circulation,
)
from .brewzilla.brewzilla_orchestration import async_abort_brewzilla, async_apply_brewzilla_target_if_allowed
from .brewzilla import brewzilla_boil_pump_guard, brewzilla_boil_cooling_gate
from .carbonation_backend.carbonation_runtime import (
    async_load_carbonation_runtime,
    async_save_carbonation_runtime,
    pause_carbonation_runtime,
    reset_carbonation_runtime,
    start_carbonation_runtime,
    update_carbonation_runtime,
)
from .grainfather_fermenter.supervised_target import setup_gf30_supervised_target_adapter
from .grainfather_fermenter.preflight_runtime import (
    async_load_gf30_preflight_runtime,
    async_save_gf30_preflight_runtime,
    clear_gf30_preflight_runtime,
    record_gf30_manual_reference,
)
from .cooling.cooling_runtime import confirm_cooling_manual_override, clear_cooling_manual_override
from .const import DOMAIN, PLATFORMS
from .coordinator import BrewAssistantCoordinator
from .grainfather_fermenter.legacy_cleanup import async_remove_legacy_entities, async_strip_legacy_options
from .hlt.runtime import async_setup_hlt_simulation
from .kegerator.guard import async_setup_kegerator_guard
from .brewday.manual_brewday_runtime import ManualRuntimeState
from .brewday.manual_brewday_access import assert_manual_brewday_mutation_allowed
from .brewday.brewday_execution_mode import (
    acknowledge_external_reconnect,
    async_load_brewday_recipe_context,
)
from .brewday.manual_brewday_store import get_manual_brewday_session, new_manual_brewday_session
from .brewday.brewday_start_preflight import async_start_verified

_LOGGER = logging.getLogger(__name__)
SERVICE_FORCE_BREWFATHER_REFRESH = "force_brewfather_refresh"
SERVICE_APPLY_BREWZILLA_TARGET = "apply_brewzilla_target"
SERVICE_ABORT_BREWZILLA = "abort_brewzilla"
SERVICE_MASH_IN_STARTED = "mash_in_started"
SERVICE_MASH_IN_COMPLETE = "mash_in_complete"
SERVICE_START_MASH_CIRCULATION = "start_mash_circulation"
SERVICE_BREWDAY_AUDIT_START = "brewday_audit_start"
SERVICE_BREWDAY_AUDIT_STOP = "brewday_audit_stop"
SERVICE_BREWDAY_AUDIT_CLEAR = "brewday_audit_clear"
SERVICE_BREWDAY_AUDIT_SNAPSHOT = "brewday_audit_snapshot"
SERVICE_EXTERNAL_RECONNECT_ACK = "brewday_reconnect_ack"
SERVICE_BREWDAY_START_VERIFIED = "brewday_start_verified"
SERVICE_BOIL_COOLING_CHOICE = "boil_cooling_choice"
SERVICE_MANUAL_PREPARE = "manual_brewday_prepare"
SERVICE_MANUAL_START = "manual_brewday_start"
SERVICE_MANUAL_PAUSE = "manual_brewday_pause"
SERVICE_MANUAL_NEXT = "manual_brewday_next"
SERVICE_MANUAL_START_MASH = "manual_brewday_start_mash"
SERVICE_MANUAL_START_BOIL = "manual_brewday_start_boil"
SERVICE_MANUAL_START_WHIRLPOOL = "manual_brewday_start_whirlpool"
SERVICE_MANUAL_START_COOLING = "manual_brewday_start_cooling"
SERVICE_MANUAL_FINISH = "manual_brewday_finish"
SERVICE_MANUAL_RESET = "manual_brewday_reset"
SERVICE_COOLING_CONFIRM_OVERRIDE = "cooling_confirm_override"
SERVICE_COOLING_CLEAR_OVERRIDE = "cooling_clear_override"
SERVICE_CARBONATION_START = "carbonation_start"
SERVICE_CARBONATION_UPDATE = "carbonation_update"
SERVICE_CARBONATION_PAUSE = "carbonation_pause"
SERVICE_CARBONATION_RESET = "carbonation_reset"
SERVICE_GF30_RECORD_MANUAL_TEMPERATURE = "gf30_record_manual_temperature"
SERVICE_GF30_CLEAR_PREFLIGHT = "gf30_clear_preflight"

KEGERATOR_CLIMATE_ENTITY = "climate.kegerator_kylskap"
KEGERATOR_CLIMATE_TARGET = 4.0
KEGERATOR_CLIMATE_OFF_STATES = {"off", "unknown", "unavailable", "none", ""}


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate v1 entries to the GC2-compatible configuration."""
    if entry.version > 2:
        return False
    if entry.version == 1:
        async_strip_legacy_options(hass, entry, migrate=True)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up BrewAssistant from a config entry."""
    async_strip_legacy_options(hass, entry)
    async_remove_legacy_entities(hass, entry)
    await async_load_brewday_audit_log(hass)
    await async_load_brewday_recipe_context(hass)
    await async_load_carbonation_runtime(hass)
    await async_load_gf30_preflight_runtime(hass)
    setup_gf30_supervised_target_adapter()
    hass.async_create_task(_ensure_kegerator_climate_on(hass))
    await async_setup_kegerator_guard(hass)

    coordinator = BrewAssistantCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    entry.async_on_unload(async_setup_brewday_audit_autostart(hass))
    # Separate simulation-only timer; never participates in physical BZ writes.
    entry.async_on_unload(async_setup_hlt_simulation(hass, entry))
    _register_services(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _ensure_kegerator_climate_on(hass: HomeAssistant) -> None:
    """Keep the configured kegerator climate on after Home Assistant restart."""
    await asyncio.sleep(60)

    state = hass.states.get(KEGERATOR_CLIMATE_ENTITY)
    if state is None:
        return

    if state.state not in KEGERATOR_CLIMATE_OFF_STATES:
        return

    await hass.services.async_call(
        "climate",
        "set_temperature",
        {
            "entity_id": KEGERATOR_CLIMATE_ENTITY,
            "temperature": KEGERATOR_CLIMATE_TARGET,
        },
        blocking=True,
    )
    await hass.services.async_call(
        "climate",
        "set_hvac_mode",
        {
            "entity_id": KEGERATOR_CLIMATE_ENTITY,
            "hvac_mode": "cool",
        },
        blocking=True,
    )
    _LOGGER.warning(
        "BrewAssistant restored %s from %s to cool %.1f °C",
        KEGERATOR_CLIMATE_ENTITY,
        state.state,
        KEGERATOR_CLIMATE_TARGET,
    )


def _register_services(hass: HomeAssistant) -> None:
    """Register BrewAssistant services."""
    if hass.services.has_service(DOMAIN, SERVICE_FORCE_BREWFATHER_REFRESH):
        return

    async def _refresh_runtime_sensors() -> None:
        await hass.services.async_call(
            "homeassistant",
            "update_entity",
            {"entity_id": [
                "sensor.brewassistant_brewday_runtime_summary",
                "sensor.brewassistant_brewday_runtime_state",
                "sensor.brewassistant_brewday_runtime_stage",
                "sensor.brewassistant_brewday_runtime_step",
                "sensor.brewassistant_brewday_runtime_next_step",
                "sensor.brewassistant_brewday_live_time_remaining_minutes",
                "sensor.brewassistant_brewday_live_progress",
                "sensor.brewassistant_brewday_event_log_summary",
                "sensor.brewassistant_brewday_event_log_event_count",
                "sensor.brewassistant_brewday_event_log_last_event",
                "sensor.brewassistant_brewday_event_log_last_step",
                "sensor.brewassistant_brewday_event_log_last_target",
                "sensor.brewassistant_brewday_stage",
                "sensor.brewassistant_brewday_stage_reason",
                "sensor.brewassistant_brewday_stage_status_line",
                "sensor.brewassistant_brewday_stage_icon",
                "sensor.brewassistant_brewday_stage_group",
                "sensor.brewassistant_brewday_stage_priority",
                "sensor.brewassistant_brewday_stage_suggested_action",
                "sensor.brewassistant_brewday_stage_control_hint",
                "sensor.brewassistant_cooling_status",
                "sensor.brewassistant_cooling_target_temperature",
                "sensor.brewassistant_cooling_summary",
                "sensor.brewassistant_cooling_advice",
                "number.brewassistant_cooling_target_temperature",
                "sensor.brewassistant_wort_cooling_status",
                "sensor.brewassistant_wort_cooling_summary",
                "sensor.brewassistant_wort_cooling_reference_temperature",
                "sensor.brewassistant_wort_cooling_target_temperature",
                "sensor.brewassistant_wort_cooling_delta",
                "sensor.brewassistant_wort_cooling_rate",
                "sensor.brewassistant_wort_cooling_eta_minutes",
                "sensor.brewassistant_wort_pitch_ready",
                "sensor.brewassistant_brewzilla_orchestration_mode",
                "sensor.brewassistant_brewzilla_control_reason",
                "sensor.brewassistant_brewzilla_requested_target",
                "sensor.brewassistant_brewzilla_applied_target",
                "sensor.brewassistant_brewzilla_target_delta",
                "sensor.brewassistant_brewzilla_target_sync_needed",
                "sensor.brewassistant_brewzilla_can_apply_target",
                "sensor.brewassistant_brewzilla_safety_state",
                "sensor.brewassistant_brewzilla_runtime_state",
                "sensor.brewassistant_brewzilla_runtime_summary",
                "binary_sensor.brewassistant_brewzilla_mash_in_gate_pending",
                "button.brewassistant_mash_in_started",
                "button.brewassistant_mash_in_complete",
            ]},
            blocking=False,
        )

    async def _refresh_carbonation_sensors() -> None:
        await hass.services.async_call(
            "homeassistant",
            "update_entity",
            {"entity_id": [
                "sensor.brewassistant_carbonation_status",
                "sensor.brewassistant_carbonation_method",
                "sensor.brewassistant_carbonation_target_volumes",
                "sensor.brewassistant_carbonation_temperature",
                "sensor.brewassistant_carbonation_recommended_pressure_bar",
                "sensor.brewassistant_carbonation_recommended_pressure_psi",
                "sensor.brewassistant_carbonation_actual_pressure_bar",
                "sensor.brewassistant_carbonation_actual_pressure_psi",
                "sensor.brewassistant_carbonation_equilibrium_volumes",
                "sensor.brewassistant_carbonation_estimated_volumes",
                "sensor.brewassistant_carbonation_progress_percent",
                "sensor.brewassistant_carbonation_started_at",
                "sensor.brewassistant_carbonation_age_days",
                "sensor.brewassistant_carbonation_summary",
            ]},
            blocking=False,
        )

    async def _refresh_gf30_sensors() -> None:
        await hass.services.async_call(
            "homeassistant",
            "update_entity",
            {"entity_id": [
                "sensor.brewassistant_gf30_preflight_status",
                "sensor.brewassistant_gf30_preflight_pill_temperature",
                "sensor.brewassistant_gf30_preflight_manual_temperature",
                "sensor.brewassistant_gf30_preflight_temperature_delta",
                "sensor.brewassistant_gf30_preflight_observation_count",
                "sensor.brewassistant_gf30_preflight_eligible_sample_count",
                "sensor.brewassistant_gf30_preflight_mean_absolute_delta",
                "sensor.brewassistant_gf30_preflight_learning_confidence",
                "sensor.brewassistant_gf30_preflight_pill_rate",
                "sensor.brewassistant_gf30_preflight_mean_cooling_rate",
                "sensor.brewassistant_gf30_dual_sensor_status",
                "sensor.brewassistant_gf30_dual_sensor_temperature_delta",
                "sensor.brewassistant_gf30_safe_point",
                "sensor.brewassistant_gf30_coolant_status",
                "sensor.brewassistant_gf30_coolant_temperature",
                "sensor.brewassistant_gf30_freezer_air_temperature",
                "sensor.brewassistant_gf30_freezer_air_minus_coolant",
                "sensor.brewassistant_gf30_coolant_thermostat_target",
            ]},
            blocking=False,
        )

    def _jump_to_manual_stage(*, keywords: tuple[str, ...], fallback_index: int | None = None) -> None:
        session = get_manual_brewday_session(hass)
        stage_index = None
        for index, stage in enumerate(session.plan.stages):
            stage_name = stage.name.lower()
            if any(keyword in stage_name for keyword in keywords):
                stage_index = index
                break

        if stage_index is None:
            stage_index = fallback_index if fallback_index is not None else 0
        stage_index = max(0, min(stage_index, len(session.plan.stages) - 1))

        session.active_stage_index = stage_index
        session.active_step_index = 0
        session.step_started_at = datetime.now(timezone.utc)
        session.paused_at = None
        session.remaining_when_paused = None
        session.state = ManualRuntimeState.RUNNING

    async def _handle_force_brewfather_refresh(call: ServiceCall) -> None:
        result = await request_manual_brewfather_refresh(hass)
        await async_record_brewday_audit_event(
            hass,
            "manual_brewfather_refresh",
            note=str(result),
            always_record=False,
        )
        if result.get("refreshed"):
            _LOGGER.info("Manual Brewfather Brew Tracker refresh requested")
        else:
            _LOGGER.info(
                "Manual Brewfather Brew Tracker refresh skipped: %s (%s s remaining)",
                result.get("reason"),
                result.get("cooldown_remaining_seconds"),
            )

    async def _handle_apply_brewzilla_target(call: ServiceCall) -> None:
        result = await async_apply_brewzilla_target_if_allowed(hass)
        await _refresh_runtime_sensors()
        if result.get("applied"):
            _LOGGER.info("BrewZilla direct action applied: %s", result.get("apply_result"))
        else:
            _LOGGER.info(
                "BrewZilla direct action skipped: %s (%s)",
                result.get("apply_result"),
                result.get("control_reason"),
            )

    async def _handle_abort_brewzilla(call: ServiceCall) -> None:
        result = await async_abort_brewzilla(hass)
        await async_record_brewday_audit_event(hass, "abort", brewzilla_result=result, always_record=True)
        await _refresh_runtime_sensors()
        _LOGGER.warning("BrewZilla ABORT executed: %s", result.get("actions"))

    async def _handle_mash_in_started(call: ServiceCall) -> None:
        result = await async_mark_mash_in_started(hass)
        await _refresh_runtime_sensors()
        _LOGGER.warning("BrewZilla mash-in started executed: %s", result.get("last_start_result"))

    async def _handle_mash_in_complete(call: ServiceCall) -> None:
        result = await async_confirm_mash_in_complete(hass)
        await _refresh_runtime_sensors()
        _LOGGER.warning("BrewZilla mash-in complete executed: %s", result.get("last_resume_result"))

    async def _handle_start_mash_circulation(call: ServiceCall) -> None:
        result = await async_start_mash_circulation(hass)
        await _refresh_runtime_sensors()
        _LOGGER.warning("BrewZilla start mash circulation executed: %s", result.get("actions"))

    async def _handle_brewday_audit_start(call: ServiceCall) -> None:
        await async_start_brewday_audit_log(hass, note=str(call.data.get("note") or ""))
        await _refresh_runtime_sensors()

    async def _handle_brewday_audit_stop(call: ServiceCall) -> None:
        await async_stop_brewday_audit_log(hass, note=str(call.data.get("note") or ""))
        await _refresh_runtime_sensors()

    async def _handle_brewday_audit_clear(call: ServiceCall) -> None:
        await async_clear_brewday_audit_log(hass)
        await _refresh_runtime_sensors()

    async def _handle_brewday_audit_snapshot(call: ServiceCall) -> None:
        await async_record_brewday_audit_snapshot(hass, note=str(call.data.get("note") or ""))
        await _refresh_runtime_sensors()

    async def _handle_external_reconnect_ack(call: ServiceCall) -> None:
        acknowledge_external_reconnect(
            hass,
            mode=str(call.data.get("mode") or ""),
            expected_step=str(call.data.get("expected_step") or ""),
            expected_session_id=call.data.get("expected_session_id"),
        )
        await async_record_brewday_audit_event(
            hass, "brewday_reconnect_ack", always_record=True,
            note=(
                "mode=" + str(call.data.get("mode") or "")
                + " step=" + str(call.data.get("expected_step") or "")
            ),
        )
        await _refresh_runtime_sensors()

    async def _handle_brewday_start_verified(call: ServiceCall) -> None:
        result = await async_start_verified(
            hass,
            confirmed=call.data.get("confirmed") is True,
            expected_session_id=str(call.data.get("expected_session_id") or ""),
            expected_step_id=str(call.data.get("expected_step_id") or ""),
            expected_profile_id=str(call.data.get("expected_profile_id") or ""),
        )
        await async_record_brewday_audit_event(
            hass, "brewday_start_verified", always_record=True,
            note=(
                "Operator START accepted for verified RCL session "
                + str((result.get("identity") or {}).get("session_id") or "unknown")
            ),
        )
        await _refresh_runtime_sensors()

    async def _handle_boil_cooling_choice(call: ServiceCall) -> None:
        """Arm only the current verified RCL BOIL; no immediate hardware write."""
        try:
            result = brewzilla_boil_cooling_gate.select(
                hass,
                choice=str(call.data.get("choice") or ""),
                confirmed=call.data.get("confirmed") is True,
                expected_session_id=str(call.data.get("expected_session_id") or ""),
                expected_profile_id=str(call.data.get("expected_profile_id") or ""),
                expected_step_id=str(call.data.get("expected_step_id") or ""),
                expected_transition_at=str(call.data.get("expected_transition_at") or ""),
                active_boil=brewzilla_boil_pump_guard._current_boil(hass),
            )
        except ValueError as exc:
            raise HomeAssistantError(str(exc)) from exc
        await async_record_brewday_audit_event(
            hass, "boil_cooling_choice", always_record=True,
            note=(
                "Operator BOIL cooling choice: "
                + result["boil_cooling_choice"] + " for RCL session "
                + str(result["boil_cooling_session_id"])
            ),
        )
        await hass.services.async_call(
            "homeassistant", "update_entity",
            {"entity_id": "sensor.brewassistant_brewzilla_boil_cooling_status"},
            blocking=False,
        )
        _LOGGER.info("BOIL cooling selection acknowledged: %s", result["boil_cooling_choice"])

    async def _handle_manual_prepare(call: ServiceCall) -> None:
        assert_manual_brewday_mutation_allowed(hass, action="prepare")
        session = get_manual_brewday_session(hass)
        session.prepare()
        await _refresh_runtime_sensors()

    async def _handle_manual_start(call: ServiceCall) -> None:
        assert_manual_brewday_mutation_allowed(hass, action="start")
        session = get_manual_brewday_session(hass)
        session.start()
        await _refresh_runtime_sensors()

    async def _handle_manual_pause(call: ServiceCall) -> None:
        assert_manual_brewday_mutation_allowed(hass, action="pause")
        session = get_manual_brewday_session(hass)
        session.pause()
        await _refresh_runtime_sensors()

    async def _handle_manual_next(call: ServiceCall) -> None:
        assert_manual_brewday_mutation_allowed(hass, action="next")
        session = get_manual_brewday_session(hass)
        session.next()
        await _refresh_runtime_sensors()

    async def _handle_manual_start_mash(call: ServiceCall) -> None:
        assert_manual_brewday_mutation_allowed(hass, action="start_mash")
        _jump_to_manual_stage(keywords=("mash", "mäsk"), fallback_index=1)
        await _refresh_runtime_sensors()

    async def _handle_manual_start_boil(call: ServiceCall) -> None:
        assert_manual_brewday_mutation_allowed(hass, action="start_boil")
        _jump_to_manual_stage(keywords=("boil", "kok"), fallback_index=3)
        await _refresh_runtime_sensors()

    async def _handle_manual_start_whirlpool(call: ServiceCall) -> None:
        assert_manual_brewday_mutation_allowed(hass, action="start_whirlpool")
        _jump_to_manual_stage(keywords=("whirlpool", "hop stand", "hopstand"), fallback_index=4)
        await _refresh_runtime_sensors()

    async def _handle_manual_start_cooling(call: ServiceCall) -> None:
        assert_manual_brewday_mutation_allowed(hass, action="start_cooling")
        _jump_to_manual_stage(keywords=("chill", "cool", "kyl"), fallback_index=max(0, len(get_manual_brewday_session(hass).plan.stages) - 1))
        await _refresh_runtime_sensors()

    async def _handle_manual_finish(call: ServiceCall) -> None:
        assert_manual_brewday_mutation_allowed(hass, action="finish")
        session = get_manual_brewday_session(hass)
        session.finish()
        await _refresh_runtime_sensors()

    async def _handle_manual_reset(call: ServiceCall) -> None:
        assert_manual_brewday_mutation_allowed(hass, action="reset")
        new_manual_brewday_session(hass)
        await _refresh_runtime_sensors()

    async def _handle_carbonation_start(call: ServiceCall) -> None:
        start_carbonation_runtime(hass, dict(call.data))
        await async_save_carbonation_runtime(hass)
        await _refresh_carbonation_sensors()

    async def _handle_carbonation_update(call: ServiceCall) -> None:
        update_carbonation_runtime(hass, dict(call.data))
        await async_save_carbonation_runtime(hass)
        await _refresh_carbonation_sensors()

    async def _handle_carbonation_pause(call: ServiceCall) -> None:
        pause_carbonation_runtime(hass)
        await async_save_carbonation_runtime(hass)
        await _refresh_carbonation_sensors()

    async def _handle_carbonation_reset(call: ServiceCall) -> None:
        reset_carbonation_runtime(hass)
        await async_save_carbonation_runtime(hass)
        await _refresh_carbonation_sensors()

    async def _handle_gf30_record_manual_temperature(call: ServiceCall) -> None:
        try:
            record = record_gf30_manual_reference(
                hass,
                temperature_c=call.data.get("temperature_c"),
                observed_at=call.data.get("observed_at"),
                note=str(call.data.get("note") or ""),
                phase=str(call.data.get("phase") or "unspecified"),
            )
        except (TypeError, ValueError) as err:
            raise HomeAssistantError(str(err)) from err
        await async_save_gf30_preflight_runtime(hass)
        await _refresh_gf30_sensors()
        _LOGGER.info(
            "GF30 manual thermal reference recorded: %.2f °C · status=%s · pill=%s",
            record.manual_temperature_c,
            record.status,
            record.pill_temperature_c,
        )

    async def _handle_gf30_clear_preflight(call: ServiceCall) -> None:
        clear_gf30_preflight_runtime(hass)
        await async_save_gf30_preflight_runtime(hass)
        await _refresh_gf30_sensors()
        _LOGGER.info("GF30 thermal preflight history cleared")

    async def _handle_cooling_confirm_override(call: ServiceCall) -> None:
        try:
            confirm_cooling_manual_override(hass, confirmed=call.data.get("confirmed") is True,
                                            target_temperature=float(call.data["target_temperature"]))
        except (ValueError, TypeError, KeyError) as err:
            raise HomeAssistantError(str(err)) from err
        await _refresh_runtime_sensors()

    async def _handle_cooling_clear_override(call: ServiceCall) -> None:
        clear_cooling_manual_override(hass)
        await _refresh_runtime_sensors()

    hass.services.async_register(DOMAIN, SERVICE_COOLING_CONFIRM_OVERRIDE, _handle_cooling_confirm_override)
    hass.services.async_register(DOMAIN, SERVICE_COOLING_CLEAR_OVERRIDE, _handle_cooling_clear_override)
    hass.services.async_register(DOMAIN, SERVICE_FORCE_BREWFATHER_REFRESH, _handle_force_brewfather_refresh)
    hass.services.async_register(DOMAIN, SERVICE_APPLY_BREWZILLA_TARGET, _handle_apply_brewzilla_target)
    hass.services.async_register(DOMAIN, SERVICE_ABORT_BREWZILLA, _handle_abort_brewzilla)
    hass.services.async_register(DOMAIN, SERVICE_MASH_IN_STARTED, _handle_mash_in_started)
    hass.services.async_register(DOMAIN, SERVICE_MASH_IN_COMPLETE, _handle_mash_in_complete)
    hass.services.async_register(DOMAIN, SERVICE_START_MASH_CIRCULATION, _handle_start_mash_circulation)
    hass.services.async_register(DOMAIN, SERVICE_BREWDAY_AUDIT_START, _handle_brewday_audit_start)
    hass.services.async_register(DOMAIN, SERVICE_BREWDAY_AUDIT_STOP, _handle_brewday_audit_stop)
    hass.services.async_register(DOMAIN, SERVICE_BREWDAY_AUDIT_CLEAR, _handle_brewday_audit_clear)
    hass.services.async_register(DOMAIN, SERVICE_BREWDAY_AUDIT_SNAPSHOT, _handle_brewday_audit_snapshot)
    hass.services.async_register(DOMAIN, SERVICE_EXTERNAL_RECONNECT_ACK, _handle_external_reconnect_ack)
    hass.services.async_register(DOMAIN, SERVICE_BREWDAY_START_VERIFIED, _handle_brewday_start_verified)
    hass.services.async_register(DOMAIN, SERVICE_BOIL_COOLING_CHOICE, _handle_boil_cooling_choice)
    hass.services.async_register(DOMAIN, SERVICE_MANUAL_PREPARE, _handle_manual_prepare)
    hass.services.async_register(DOMAIN, SERVICE_MANUAL_START, _handle_manual_start)
    hass.services.async_register(DOMAIN, SERVICE_MANUAL_PAUSE, _handle_manual_pause)
    hass.services.async_register(DOMAIN, SERVICE_MANUAL_NEXT, _handle_manual_next)
    hass.services.async_register(DOMAIN, SERVICE_MANUAL_START_MASH, _handle_manual_start_mash)
    hass.services.async_register(DOMAIN, SERVICE_MANUAL_START_BOIL, _handle_manual_start_boil)
    hass.services.async_register(DOMAIN, SERVICE_MANUAL_START_WHIRLPOOL, _handle_manual_start_whirlpool)
    hass.services.async_register(DOMAIN, SERVICE_MANUAL_START_COOLING, _handle_manual_start_cooling)
    hass.services.async_register(DOMAIN, SERVICE_MANUAL_FINISH, _handle_manual_finish)
    hass.services.async_register(DOMAIN, SERVICE_MANUAL_RESET, _handle_manual_reset)
    hass.services.async_register(DOMAIN, SERVICE_CARBONATION_START, _handle_carbonation_start)
    hass.services.async_register(DOMAIN, SERVICE_CARBONATION_UPDATE, _handle_carbonation_update)
    hass.services.async_register(DOMAIN, SERVICE_CARBONATION_PAUSE, _handle_carbonation_pause)
    hass.services.async_register(DOMAIN, SERVICE_CARBONATION_RESET, _handle_carbonation_reset)
    hass.services.async_register(DOMAIN, SERVICE_GF30_RECORD_MANUAL_TEMPERATURE, _handle_gf30_record_manual_temperature)
    hass.services.async_register(DOMAIN, SERVICE_GF30_CLEAR_PREFLIGHT, _handle_gf30_clear_preflight)


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the config entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload BrewAssistant config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)

    return unload_ok