"""Vysavač: lokální ovládání, výkon a úklid konkrétních místností."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.vacuum import (
    StateVacuumEntity,
    VacuumActivity,
    VacuumEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DOMAIN,
    DP_BATTERY,
    DP_CLEAN_AREA,
    DP_CLEAN_TIME,
    DP_COMMAND,
    DP_CUSTOM_ROOM,
    DP_FAULT,
    DP_FAN_SPEED,
    DP_LOCATE,
    DP_STATUS,
    FAN_SPEEDS,
    FAN_SPEEDS_REVERSE,
    STATUS_CLEANING,
    STATUS_DOCKED,
    STATUS_PAUSED,
    STATUS_RETURNING,
)
from .coordinator import HomerunCoordinator
from .entity import HomerunEntity

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Založí entitu vysavače."""
    coordinator: HomerunCoordinator = entry.runtime_data
    async_add_entities([HomerunVacuum(coordinator)])


class HomerunVacuum(HomerunEntity, StateVacuumEntity):
    """Philips HomeRun 2000."""

    _attr_name = None
    _attr_supported_features = (
        VacuumEntityFeature.START
        | VacuumEntityFeature.PAUSE
        | VacuumEntityFeature.STOP
        | VacuumEntityFeature.RETURN_HOME
        | VacuumEntityFeature.LOCATE
        | VacuumEntityFeature.FAN_SPEED
        | VacuumEntityFeature.STATUS
        | VacuumEntityFeature.SEND_COMMAND
    )

    def __init__(self, coordinator: HomerunCoordinator) -> None:
        """Inicializace entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_vacuum"

    # ── stav ───────────────────────────────────────────────────────────────
    @property
    def _status(self) -> str:
        return str((self.coordinator.data or {}).get(str(DP_STATUS), ""))

    @property
    def activity(self) -> VacuumActivity | None:
        """Aktivita robota přeložená z DP 5."""
        status = self._status
        if status in STATUS_CLEANING:
            return VacuumActivity.CLEANING
        if status in STATUS_RETURNING:
            return VacuumActivity.RETURNING
        if status in STATUS_DOCKED:
            return VacuumActivity.DOCKED
        if status in STATUS_PAUSED:
            return VacuumActivity.IDLE
        return VacuumActivity.IDLE if status else None

    @property
    def battery_level(self) -> int | None:
        """Baterie v procentech (DP 8)."""
        value = (self.coordinator.data or {}).get(str(DP_BATTERY))
        return int(value) if isinstance(value, (int, float)) else None

    @property
    def fan_speed(self) -> str | None:
        """Aktuální výkon vysávání."""
        value = (self.coordinator.data or {}).get(str(DP_FAN_SPEED))
        return FAN_SPEEDS_REVERSE.get(value) if value else None

    @property
    def fan_speed_list(self) -> list[str]:
        """Dostupné úrovně výkonu."""
        return list(FAN_SPEEDS)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Doplňkové údaje, které nemá smysl modelovat jako senzory."""
        dps = self.coordinator.data or {}
        return {
            "status": self._status or None,
            "mode": dps.get(str(DP_COMMAND)),
            "clean_time": dps.get(str(DP_CLEAN_TIME)),
            "clean_area": dps.get(str(DP_CLEAN_AREA)),
            "fault": dps.get(str(DP_FAULT)),
            "custom_room": dps.get(str(DP_CUSTOM_ROOM)),
            "rooms": self.coordinator.rooms,
            "room_templates": sorted(self.coordinator.templates),
            "missing_templates": self.coordinator.missing_templates,
        }

    # ── příkazy ────────────────────────────────────────────────────────────
    async def async_start(self) -> None:
        """Spustí úklid celého domu."""
        await self.coordinator.async_start()

    async def async_pause(self) -> None:
        """Pozastaví úklid."""
        await self.coordinator.async_pause()

    async def async_stop(self, **kwargs: Any) -> None:
        """Zastaví úklid (robot zůstane na místě)."""
        await self.coordinator.async_pause()

    async def async_return_to_base(self, **kwargs: Any) -> None:
        """Pošle robota do stanice."""
        await self.coordinator.async_return_to_base()

    async def async_locate(self, **kwargs: Any) -> None:
        """Rozbliká robota, aby se dal najít."""
        await self.coordinator.async_send_dps({str(DP_LOCATE): True})

    async def async_set_fan_speed(self, fan_speed: str, **kwargs: Any) -> None:
        """Nastaví výkon vysávání."""
        value = FAN_SPEEDS.get(fan_speed.lower())
        if not value:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="unknown_fan_speed",
                translation_placeholders={"speed": str(fan_speed)},
            )
        await self.coordinator.async_send_dps({str(DP_FAN_SPEED): value})

    async def async_send_command(
        self, command: str, params: dict[str, Any] | list[Any] | None = None, **kwargs: Any
    ) -> None:
        """Vlastní příkazy: ``clean_rooms``, ``clean_room_by_name``, ``capture_templates``, ``refresh_map``."""
        params = params or {}
        if not isinstance(params, dict):
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="invalid_params"
            )

        if command == "clean_rooms":
            rooms = params.get("rooms")
            if not rooms:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="no_rooms"
                )
            await self.coordinator.async_clean_rooms(
                [int(room) for room in rooms],
                suction=_as_int(params.get("suction")),
                water=_as_int(params.get("water")),
                passes=_as_int(params.get("passes")),
            )
            return

        if command == "clean_room_by_name":
            name = str(params.get("name", "")).strip().lower()
            match = next(
                (
                    room_id
                    for room_id, label in self.coordinator.rooms.items()
                    if label.strip().lower() == name
                ),
                None,
            )
            if match is None:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="unknown_room",
                    translation_placeholders={"room": str(params.get("name", ""))},
                )
            await self.coordinator.async_clean_rooms(
                [int(match)],
                suction=_as_int(params.get("suction")),
                water=_as_int(params.get("water")),
                passes=_as_int(params.get("passes")),
            )
            return

        if command == "capture_templates":
            found = await self.coordinator.async_capture_templates(
                float(params.get("duration", 300))
            )
            _LOGGER.info("Zachyceno %s šablon místností", len(found))
            return

        if command == "refresh_map":
            await self.coordinator.async_update_map()
            return

        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="unknown_command",
            translation_placeholders={"command": command},
        )


def _as_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return int(value)
