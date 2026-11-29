"""Retire obsolete DIY freezer mappings and integration-owned sensors."""
from __future__ import annotations

from homeassistant.helpers import entity_registry as er

from ..const import DOMAIN

LEGACY_OPTIONS = frozenset({
    "gf30_freezer_air_temp_entity",
    "gf30_coolant_thermostat_entity",
})
LEGACY_SENSOR_KEYS = frozenset({
    "gf30_freezer_air_temperature",
    "gf30_freezer_air_minus_coolant",
    "gf30_coolant_thermostat_target",
})


def async_strip_legacy_options(hass, entry, *, migrate=False):
    """Remove only retired mappings, preserving unrelated data and options."""
    data = {key: value for key, value in entry.data.items() if key not in LEGACY_OPTIONS}
    options = {key: value for key, value in entry.options.items() if key not in LEGACY_OPTIONS}
    changes = {}
    if data != entry.data:
        changes["data"] = data
    if options != entry.options:
        changes["options"] = options
    if migrate:
        changes["version"] = 2
    if changes:
        hass.config_entries.async_update_entry(entry, **changes)


def async_remove_legacy_entities(hass, entry):
    """Remove only our obsolete sensors belonging to this config entry."""
    registry = er.async_get(hass)
    unique_ids = {f"{DOMAIN}_{key}" for key in LEGACY_SENSOR_KEYS}
    for item in er.async_entries_for_config_entry(registry, entry.entry_id):
        if (
            item.platform == DOMAIN
            and item.domain == "sensor"
            and item.unique_id in unique_ids
        ):
            registry.async_remove(item.entity_id)
