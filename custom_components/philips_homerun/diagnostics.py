"""Diagnostika integrace — bez klíčů a bez velkých DP payloadů."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.redact import async_redact_data

from . import dp_registry
from .const import (
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_LOCAL_KEY,
    CONF_ROOM_TEMPLATES,
)

TO_REDACT = {
    CONF_LOCAL_KEY,
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_ROOM_TEMPLATES,
}

# DP 14 (path_data) a DP 15 (command_trans) jsou binární bloky, do diagnostiky nepatří.
BULKY_DPS = {"14", "15"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Vrátí diagnostiku jednoho robota."""
    coordinator = entry.runtime_data
    dps = {
        key: value
        for key, value in (coordinator.data or {}).items()
        if key not in BULKY_DPS
    }
    return {
        "entry": {
            "title": entry.title,
            "version": entry.version,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "connection": {
            "last_update_success": coordinator.last_update_success,
            "last_exception": repr(coordinator.last_exception),
            "update_interval": str(coordinator.update_interval),
            "failures_in_a_row": coordinator.connection_failures,
            "last_error": coordinator.last_error,
            "last_success": (
                coordinator.last_success.isoformat()
                if coordinator.last_success
                else None
            ),
            "capturing_frames": coordinator.capturing,
            "last_capture": coordinator.device.last_capture,
        },
        "coordinator": {"status": coordinator.status, "dps": dps},
        # Registry DP: co robot posílá, ale integrace to zatím nezná, je vidět
        # tady — je to vodítko pro další reverzní inženýrství, ne chyba.
        "dp_registry": {
            **dp_registry.summary(),
            "undocumented_in_state": dp_registry.unknown_dps(dps),
        },
        "rooms": coordinator.rooms,
        "templates": sorted(coordinator.templates),
        "missing_templates": coordinator.missing_templates,
        "map": {
            "cloud_configured": coordinator.cloud_configured,
            "available": coordinator.map_png is not None,
            "downloaded_at": coordinator.map_updated_at,
            "size": len(coordinator.map_png or b""),
        },
    }
