"""Vysavač: lokální ovládání, fan speed a úklid konkrétních místností."""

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
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DP_BATTERY,
    DP_CLEAN_AREA,
    DP_CLEAN_TIME,
    DP_CUSTOM_ROOM,
    DP_FAN_SPEED,
    DP_FAULT,
    DP_LOCATE,
    DP_STATUS,
    DOMAIN,
    FAN_SPEEDS,
    FAN_SPEEDS_REVERSE,
    STATUS_CLEANING,
    STATUS_DOCKED,
    STATUS_PAUSED,
    STATUS_RETURNING,
)
from .coordinator import HomerunCoordinator

_LOGGER = logging.getLogger(__name__)

STATUS_NAMES = {
    "standby": "v klidu",
    "smart": "celkový úklid",
    "cleaning": "uklízí",
    "select_room": "výběr místností",
    "zone_clean": "zónový úklid",
    "part_clean": "částečný úklid",
    "paused": "pozastaveno",
    "goto_pos": "jede na místo",
    "pos_arrived": "na místě",
    "pos_unarrive": "nemůže dojet",
    "goto_charge": "jede do stanice",
    "charging": "nabíjí",
    "charge_done": "nabito",
    "sleep": "spí",
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: HomerunCoordinator = entry.runtime_data
    async_add_entities([HomerunVacuum(coordinator)])


class HomerunVacuum(CoordinatorEntity[HomerunCoordinator], StateVacuumEntity):
    """Philips HomeRun 2000."""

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
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.data['device_id']}_vacuum"
        self._attr_name = None
        self._attr_device_info = {
            "identifiers": {(DOMAIN, coordinator.entry.data["device_id"])},
            "manufacturer": "Philips",
            "model": "HomeRun 2000 (XU2000)",
            "name": "Vysavač",
        }

    # ── stav ───────────────────────────────────────────────────────────────
    @property
    def _status(self) -> str:
        return str((self.coordinator.data or {}).get(str(DP_STATUS), ""))

    @property
    def activity(self) -> VacuumActivity | None:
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
        value = (self.coordinator.data or {}).get(str(DP_BATTERY))
        return int(value) if isinstance(value, (int, float)) else None

    @property
    def fan_speed(self) -> str | None:
        value = (self.coordinator.data or {}).get(str(DP_FAN_SPEED))
        return FAN_SPEEDS_REVERSE.get(value) if value else None

    @property
    def fan_speed_list(self) -> list[str]:
        return list(FAN_SPEEDS)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        dps = self.coordinator.data or {}
        templates = self.coordinator.templates
        rooms = self.coordinator.rooms
        return {
            "stav_robota": STATUS_NAMES.get(self._status, self._status),
            "rezim": dps.get("4"),
            "cisteni_min": dps.get(str(DP_CLEAN_TIME)),
            "cisteni_m2": dps.get(str(DP_CLEAN_AREA)),
            "chyba": dps.get(str(DP_FAULT)),
            "custom_room": dps.get(str(DP_CUSTOM_ROOM)),
            "mistnosti": rooms,
            "sablony_mistnosti": sorted(templates),
            "chybejici_sablony": sorted(set(rooms) - set(templates)),
        }

    # ── příkazy ────────────────────────────────────────────────────────────
    async def async_start(self) -> None:
        await self.coordinator.async_start()

    async def async_pause(self) -> None:
        await self.coordinator.async_pause()

    async def async_stop(self, **kwargs: Any) -> None:
        await self.coordinator.async_pause()

    async def async_return_to_base(self, **kwargs: Any) -> None:
        await self.coordinator.async_return_to_base()

    async def async_locate(self, **kwargs: Any) -> None:
        await self.coordinator.async_send_dps({str(DP_LOCATE): True})

    async def async_set_fan_speed(self, fan_speed: str, **kwargs: Any) -> None:
        value = FAN_SPEEDS.get(fan_speed.lower())
        if not value:
            raise ValueError(f"Neznámý výkon: {fan_speed}")
        await self.coordinator.async_send_dps({str(DP_FAN_SPEED): value})

    async def async_send_command(
        self, command: str, params: dict[str, Any] | list[Any] | None = None, **kwargs: Any
    ) -> None:
        params = params or {}
        if not isinstance(params, dict):
            raise ValueError("Parametry musí být slovník")

        if command == "clean_rooms":
            rooms = params.get("rooms")
            if not rooms:
                raise ValueError("Chybí seznam místností (rooms)")
            room_ids = [int(room) for room in rooms]
            await self.coordinator.async_clean_rooms(
                room_ids,
                suction=_as_int(params.get("suction")),
                water=_as_int(params.get("water")),
                passes=_as_int(params.get("passes")),
            )
            return

        if command == "clean_room_by_name":
            name = str(params.get("name", "")).strip().lower()
            room_map = self.coordinator.rooms
            match = next(
                (rid for rid, label in room_map.items() if label.strip().lower() == name), None
            )
            if match is None:
                raise ValueError(f"Místnost '{name}' není v nastavení")
            await self.coordinator.async_clean_rooms(
                [int(match)],
                suction=_as_int(params.get("suction")),
                water=_as_int(params.get("water")),
                passes=_as_int(params.get("passes")),
            )
            return

        if command == "capture_templates":
            seconds = float(params.get("duration", 300))
            found = await self.coordinator.async_capture_templates(seconds)
            _LOGGER.info("Zachyceno %s šablon", len(found))
            return

        if command == "refresh_map":
            await self.coordinator.async_update_map()
            return

        raise ValueError(f"Neznámý příkaz: {command}")


def _as_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return int(value)
