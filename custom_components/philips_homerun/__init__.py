"""Philips HomeRun 2000 — lokální integrace bez cloudu (cloud jen na mapu)."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .coordinator import HomerunCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.VACUUM, Platform.SENSOR, Platform.IMAGE]

SERVICE_CLEAN_ROOMS = "clean_rooms"
SERVICE_CAPTURE_TEMPLATES = "capture_templates"
SERVICE_REFRESH_MAP = "refresh_map"

SCHEMA_CLEAN_ROOMS = vol.Schema(
    {
        vol.Required("rooms"): vol.All(vol.Coerce(list), [vol.Coerce(int)]),
        vol.Optional("suction"): vol.Coerce(int),
        vol.Optional("water"): vol.Coerce(int),
        vol.Optional("passes"): vol.Coerce(int),
    }
)

SCHEMA_CAPTURE = vol.Schema({vol.Optional("duration", default=300): vol.Coerce(int)})
SCHEMA_REFRESH = vol.Schema({})


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Registruje služby jednou pro celou doménu."""

    async def _coordinator() -> HomerunCoordinator:
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            coordinator = getattr(entry, "runtime_data", None)
            if isinstance(coordinator, HomerunCoordinator):
                return coordinator
        raise HomeAssistantError("Integrace Philips HomeRun není načtená")

    async def _clean_rooms(call: ServiceCall) -> None:
        coordinator = await _coordinator()
        await coordinator.async_clean_rooms(
            call.data["rooms"],
            suction=call.data.get("suction"),
            water=call.data.get("water"),
            passes=call.data.get("passes"),
        )

    async def _capture_templates(call: ServiceCall) -> None:
        coordinator = await _coordinator()
        found = await coordinator.async_capture_templates(call.data["duration"])
        _LOGGER.info("Zachyceno %s nových šablon místností", len(found))

    async def _refresh_map(call: ServiceCall) -> None:
        coordinator = await _coordinator()
        await coordinator.async_update_map()

    hass.services.async_register(DOMAIN, SERVICE_CLEAN_ROOMS, _clean_rooms, schema=SCHEMA_CLEAN_ROOMS)
    hass.services.async_register(
        DOMAIN, SERVICE_CAPTURE_TEMPLATES, _capture_templates, schema=SCHEMA_CAPTURE
    )
    hass.services.async_register(DOMAIN, SERVICE_REFRESH_MAP, _refresh_map, schema=SCHEMA_REFRESH)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = HomerunCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        coordinator: HomerunCoordinator = entry.runtime_data
        coordinator.device.close()
    return unloaded


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
