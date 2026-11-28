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

from . import floorplan
from .const import CONF_DEVICE_ID, DOMAIN
from .coordinator import HomerunCoordinator
from .map_view import async_register_map_view

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.VACUUM,
    Platform.SENSOR,
    Platform.IMAGE,
    Platform.BINARY_SENSOR,
]

SERVICE_CLEAN_ROOMS = "clean_rooms"
SERVICE_CAPTURE_TEMPLATES = "capture_templates"
SERVICE_CAPTURE_FRAMES = "capture_frames"
SERVICE_REFRESH_MAP = "refresh_map"
SERVICE_UPLOAD_FLOORPLAN = "upload_floorplan"
SERVICE_REMOVE_FLOORPLAN = "remove_floorplan"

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

_CALIB_POINT = vol.Schema(
    {
        vol.Required("image"): vol.Schema(
            {
                vol.Required("x"): vol.Coerce(float),
                vol.Required("y"): vol.Coerce(float),
            }
        ),
        vol.Required("map"): vol.Schema(
            {
                vol.Required("x"): vol.Coerce(float),
                vol.Required("y"): vol.Coerce(float),
            }
        ),
    }
)

SCHEMA_UPLOAD_FLOORPLAN = vol.Schema(
    {
        **SCHEMA_BASE,
        # base64 nebo celý data URI; obrázek se ukládá do .storage integrace.
        vol.Optional("image"): cv.string,
        # Dva referenční body: obrázek ↔ mapa robota, obojí v procentech.
        vol.Optional("calibration"): vol.All(cv.ensure_list, [_CALIB_POINT]),
        vol.Optional("source"): cv.string,
    }
)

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


def _refresh_map_entities(hass: HomeAssistant) -> None:
    """Překreslí entity, aby atributy `floorplan` nezůstaly staré."""
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        coordinator = entry.runtime_data
        if isinstance(coordinator, HomerunCoordinator):
            coordinator.async_update_listeners()


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Zaregistruje služby a mapovou URL jednou pro celou doménu."""
    async_register_map_view(hass)
    await floorplan.async_load(hass)

    async def _clean_rooms(call: ServiceCall) -> None:
        coordinator = _coordinator(hass, call.data.get(ATTR_DEVICE_ID))
        await coordinator.async_clean_rooms(
            call.data["rooms"],
            suction=call.data.get("suction"),
            water=call.data.get("water"),
            passes=call.data.get("passes"),
        )

    async def _capture_templates(call: ServiceCall) -> dict[str, Any]:
        coordinator = _coordinator(hass, call.data.get(ATTR_DEVICE_ID))
        found = await coordinator.async_capture_templates(call.data["duration"])
        _LOGGER.info("Zachyceno %s nových šablon místností", len(found))
        return {
            "templates": sorted(found),
            # Co robot během naslouchání poslal — bez toho se „0 šablon“
            # nedá odlišit od „robot nic neposlal“.
            "capture": coordinator.device.last_capture,
        }

    async def _capture_frames(call: ServiceCall) -> dict[str, Any]:
        coordinator = _coordinator(hass, call.data.get(ATTR_DEVICE_ID))
        result = await coordinator.async_capture_frames(call.data["duration"])
        frames = result.get("frames") or {}
        _LOGGER.info("Zachyceno %s typů rámců", len(frames))
        # Rámce i statistiky zvlášť — dřív se počet přepsal se seznamem
        # a hex rámců se z odpovědi ztratil.
        return {"frames": frames, "capture": result.get("stats")}

    async def _refresh_map(call: ServiceCall) -> None:
        coordinator = _coordinator(hass, call.data.get(ATTR_DEVICE_ID))
        await coordinator.async_update_map()

    async def _upload_floorplan(call: ServiceCall) -> None:
        await floorplan.async_save(
            hass,
            image=call.data.get("image"),
            calibration=call.data.get("calibration"),
            source=call.data.get("source"),
        )
        _refresh_map_entities(hass)

    async def _remove_floorplan(call: ServiceCall) -> None:
        await floorplan.async_remove(hass)
        _refresh_map_entities(hass)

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
    hass.services.async_register(
        DOMAIN,
        SERVICE_UPLOAD_FLOORPLAN,
        _upload_floorplan,
        schema=SCHEMA_UPLOAD_FLOORPLAN,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_REMOVE_FLOORPLAN,
        _remove_floorplan,
        schema=SCHEMA_REFRESH,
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
        coordinator.async_cancel_tasks()
        await hass.async_add_executor_job(coordinator.device.close)
    return unloaded


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Změna options (místnosti, cloud) → znovu načíst integraci."""
    await hass.config_entries.async_reload(entry.entry_id)
