"""Philips HomeRun 2000 — lokální integrace (cloud jen na mapu)."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .const import CONF_DEVICE_ID, DOMAIN
from .coordinator import HomerunCoordinator
from .map_view import async_register_map_view

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.VACUUM, Platform.SENSOR, Platform.IMAGE]

SERVICE_CLEAN_ROOMS = "clean_rooms"
SERVICE_CAPTURE_TEMPLATES = "capture_templates"
SERVICE_CAPTURE_FRAMES = "capture_frames"
SERVICE_REFRESH_MAP = "refresh_map"

ATTR_DEVICE_ID = "device_id"

SCHEMA_BASE = {
    vol.Optional(ATTR_DEVICE_ID): cv.string,
}

SCHEMA_CLEAN_ROOMS = vol.Schema(
    {
        **SCHEMA_BASE,
        vol.Required("rooms"): vol.All(cv.ensure_list, [vol.Coerce(int)]),
        vol.Optional("suction"): vol.All(vol.Coerce(int), vol.Range(min=1, max=4)),
        vol.Optional("water"): vol.All(vol.Coerce(int), vol.Range(min=0, max=3)),
        vol.Optional("passes"): vol.All(vol.Coerce(int), vol.Range(min=1, max=3)),
    }
)

SCHEMA_CAPTURE = vol.Schema(
    {
        **SCHEMA_BASE,
        vol.Optional("duration", default=300): vol.All(
            vol.Coerce(int), vol.Range(min=30, max=3600)
        ),
    }
)

SCHEMA_REFRESH = vol.Schema(SCHEMA_BASE)

SCHEMA_CAPTURE_FRAMES = vol.Schema(
    {
        **SCHEMA_BASE,
        vol.Optional("duration", default=300): vol.All(
            vol.Coerce(int), vol.Range(min=30, max=3600)
        ),
    }
)


def _coordinator(
    hass: HomeAssistant, device_id: str | None = None
) -> HomerunCoordinator:
    """Najde načteného koordinátora; při více robotech podle ``device_id``."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if device_id:
        for entry in entries:
            if entry.data.get(CONF_DEVICE_ID) == device_id:
                return entry.runtime_data
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="unknown_device",
            translation_placeholders={"device_id": device_id},
        )
    for entry in entries:
        coordinator = entry.runtime_data
        if isinstance(coordinator, HomerunCoordinator):
            return coordinator
    raise HomeAssistantError(translation_domain=DOMAIN, translation_key="not_loaded")


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Zaregistruje služby a mapovou URL jednou pro celou doménu."""
    async_register_map_view(hass)

    async def _clean_rooms(call: ServiceCall) -> None:
        coordinator = _coordinator(hass, call.data.get(ATTR_DEVICE_ID))
        await coordinator.async_clean_rooms(
            call.data["rooms"],
            suction=call.data.get("suction"),
            water=call.data.get("water"),
            passes=call.data.get("passes"),
        )

    async def _capture_templates(call: ServiceCall) -> dict[str, list[str]]:
        coordinator = _coordinator(hass, call.data.get(ATTR_DEVICE_ID))
        found = await coordinator.async_capture_templates(call.data["duration"])
        _LOGGER.info("Zachyceno %s nových šablon místností", len(found))
        return {"templates": sorted(found)}

    async def _capture_frames(call: ServiceCall) -> dict[str, Any]:
        coordinator = _coordinator(hass, call.data.get(ATTR_DEVICE_ID))
        frames = await hass.async_add_executor_job(
            coordinator.device.capture_frames, call.data["duration"]
        )
        _LOGGER.info("Zachyceno %s typů rámců", len(frames))
        return {"frames": frames}

    async def _refresh_map(call: ServiceCall) -> None:
        coordinator = _coordinator(hass, call.data.get(ATTR_DEVICE_ID))
        await coordinator.async_update_map()

    hass.services.async_register(
        DOMAIN, SERVICE_CLEAN_ROOMS, _clean_rooms, schema=SCHEMA_CLEAN_ROOMS
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_CAPTURE_TEMPLATES,
        _capture_templates,
        schema=SCHEMA_CAPTURE,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_CAPTURE_FRAMES,
        _capture_frames,
        schema=SCHEMA_CAPTURE_FRAMES,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_REFRESH_MAP, _refresh_map, schema=SCHEMA_REFRESH
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Načte robota a jeho platformy."""
    coordinator = HomerunCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Odpojí platformy a zavře lokální socket."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        coordinator: HomerunCoordinator = entry.runtime_data
        await hass.async_add_executor_job(coordinator.device.close)
    return unloaded


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Změna options (místnosti, cloud) → znovu načíst integraci."""
    await hass.config_entries.async_reload(entry.entry_id)
