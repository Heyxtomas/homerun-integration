"""Koordinátor: lokální polling robota, šablony místností a mapa z cloudu."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import map as map_helper
from . import protocol
from .const import (
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_DEVICE_ID,
    CONF_HOST,
    CONF_LOCAL_KEY,
    CONF_REGION,
    CONF_ROOM_TEMPLATES,
    CONF_ROOMS,
    CONF_VERSION,
    DEFAULT_REGION,
    DEFAULT_VERSION,
    DOMAIN,
    DP_ACTIVATE,
    DP_CHARGE,
    DP_COMMAND,
    DP_COMMAND_TRANS,
    DP_PAUSE,
    DP_STATUS,
    MODE_SELECT_ROOM,
    MODE_SMART,
    STATUS_CLEANING,
    STATUS_DOCKED,
    UPDATE_INTERVAL,
)
from .device import HomerunDevice

_LOGGER = logging.getLogger(__name__)

MAP_REFRESH_DELAY = 120  # cloud publikuje mapu 1–2 min po dojetí do stanice


class HomerunCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Drží stav robota a stará se o mapu i šablony místností."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=UPDATE_INTERVAL),
        )
        self.entry = entry
        self.device = HomerunDevice(
            entry.data[CONF_HOST],
            entry.data[CONF_DEVICE_ID],
            entry.data[CONF_LOCAL_KEY],
            float(entry.data.get(CONF_VERSION, DEFAULT_VERSION)),
        )
        self.map_png: bytes | None = None
        self.map_updated_at: float | None = None
        self.map_info: dict[str, Any] = {}
        self.map_rooms: dict[int, dict[str, Any]] = {}
        self._last_status: str | None = None
        self._map_task: asyncio.Task | None = None
        # Kolik zachytávání rámců právě běží — polling se po tu dobu přeskakuje.
        self._capturing = 0
        # Diagnostika spojení pro entitu a diagnostics.py.
        self.last_error: str | None = None
        self.last_success: datetime | None = None
        self.connection_failures = 0

    # ── stav ───────────────────────────────────────────────────────────────
    @property
    def device_id(self) -> str:
        """Tuya device ID — unique_id všech entit i klíč zařízení."""
        return self.entry.data[CONF_DEVICE_ID]

    @property
    def rooms(self) -> dict[str, str]:
        """Místnosti z options: ``{"0": "Obývák"}``."""
        return self.entry.options.get(CONF_ROOMS, {})

    @property
    def templates(self) -> dict[str, str]:
        """Zachycené šablony místností (hex rámce 0x51)."""
        return self.entry.options.get(CONF_ROOM_TEMPLATES, {})

    @property
    def missing_templates(self) -> list[str]:
        """Místnosti z options, pro které zatím chybí šablona."""
        return sorted(set(self.rooms) - set(self.templates))

    @property
    def status(self) -> str | None:
        return (self.data or {}).get(str(DP_STATUS))

    @property
    def capturing(self) -> bool:
        """Probíhá zachytávání rámců na DP 15 (polling je pozastavený)."""
        return self._capturing > 0

    @property
    def cloud_configured(self) -> bool:
        return bool(self.entry.options.get(CONF_CLIENT_ID) and self.entry.options.get(CONF_CLIENT_SECRET))

    async def _async_update_data(self) -> dict[str, Any]:
        # Během zachytávání rámců drží robot spojení pro naslouchání — polling
        # by ho přerušil, takže vrátíme poslední stav. Entity tím nezšediví
        # a na konci zachytávání se stav hned obnoví.
        if self._capturing:
            return dict(self.data or {})

        try:
            dps = await self.hass.async_add_executor_job(self.device.status)
        except Exception as err:  # noqa: BLE001
            self.connection_failures += 1
            self.last_error = str(err)
            # Celý důvod každých 15 s je spam; první chyba a pak každá desátá.
            if self.connection_failures == 1 or self.connection_failures % 10 == 0:
                _LOGGER.warning(
                    "Robot neodpovídá (%s× v řadě): %s",
                    self.connection_failures,
                    err,
                )
            raise UpdateFailed(str(err)) from err

        self.connection_failures = 0
        self.last_error = None
        self.last_success = dt_util.utcnow()
        await self._async_learn_templates(dps)
        self._schedule_map_refresh(dps.get(str(DP_STATUS)))
        return dps

    async def _async_learn_templates(self, dps: dict[str, Any]) -> None:
        """Když robot pošle rámce 0x51/0x53, uložíme je jako šablony místností."""
        raw = protocol.decode_dp15(dps.get(str(DP_COMMAND_TRANS)))
        if not raw:
            return
        found = protocol.extract_templates(raw)
        known = self.templates
        fresh = {key: value for key, value in found.items() if key not in known}
        if not fresh:
            return
        _LOGGER.info("Nové šablony místností: %s", sorted(fresh))
        new_options = dict(self.entry.options)
        new_options[CONF_ROOM_TEMPLATES] = {**known, **fresh}
        self.hass.config_entries.async_update_entry(self.entry, options=new_options)

    def _schedule_map_refresh(self, status: str | None) -> None:
        """Po skončení úklidu stáhne novou mapu (stejně jako appka)."""
        previous, self._last_status = self._last_status, status
        if not self.cloud_configured or status is None:
            return
        if previous in STATUS_CLEANING and status in STATUS_DOCKED:
            if self._map_task and not self._map_task.done():
                self._map_task.cancel()
            self._map_task = self.hass.async_create_task(self._async_delayed_map_refresh())

    async def _async_delayed_map_refresh(self) -> None:
        await asyncio.sleep(MAP_REFRESH_DELAY)
        await self.async_update_map()

    def async_cancel_tasks(self) -> None:
        """Zruší odložené úlohy při odpojení (např. stažení mapy po úklidu)."""
        if self._map_task and not self._map_task.done():
            self._map_task.cancel()
        self._map_task = None

    # ── příkazy ────────────────────────────────────────────────────────────
    async def async_send_dps(self, values: dict[str, Any]) -> None:
        await self.hass.async_add_executor_job(self.device.set_values, values)
        await self.async_request_refresh()

    async def async_send_trans(self, payload_b64: str) -> None:
        await self.hass.async_add_executor_job(self.device.send_trans, payload_b64)

    async def async_start(self) -> None:
        await self.async_send_dps({str(DP_COMMAND): MODE_SMART, str(DP_ACTIVATE): True})

    async def async_pause(self) -> None:
        await self.async_send_dps({str(DP_PAUSE): True})

    async def async_return_to_base(self) -> None:
        await self.async_send_dps({str(DP_CHARGE): True})

    async def async_clean_rooms(
        self,
        room_ids: list[int],
        *,
        suction: int | None = None,
        water: int | None = None,
        passes: int | None = None,
    ) -> None:
        if not room_ids:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="no_rooms"
            )
        missing = sorted(
            str(room) for room in room_ids if str(room) not in self.templates
        )
        if missing:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="missing_room_templates",
                translation_placeholders={"rooms": ", ".join(missing)},
            )
        payloads = protocol.build_room_sequence(
            room_ids, self.templates, suction=suction, water=water, passes=passes
        )
        for payload in payloads:
            await self.async_send_trans(payload)
            await asyncio.sleep(0.3)
        await self.async_send_dps({str(DP_COMMAND): MODE_SELECT_ROOM, str(DP_ACTIVATE): True})

    async def async_capture_templates(self, seconds: float) -> dict[str, str]:
        """Poslouchá robota a uloží nové šablony místností."""
        self._capturing += 1
        try:
            found = await self.hass.async_add_executor_job(
                self.device.capture_templates, seconds
            )
        finally:
            self._capturing -= 1
            await self.async_request_refresh()
        if found:
            new_options = dict(self.entry.options)
            new_options[CONF_ROOM_TEMPLATES] = {**self.templates, **found}
            self.hass.config_entries.async_update_entry(self.entry, options=new_options)
        return found

    async def async_capture_frames(self, seconds: float) -> dict[str, list[str]]:
        """Poslouchá DP 15 a vrátí zachycené rámce (vývoj zón a místností)."""
        self._capturing += 1
        try:
            return await self.hass.async_add_executor_job(
                self.device.capture_frames, seconds
            )
        finally:
            self._capturing -= 1
            await self.async_request_refresh()

    # ── mapa ───────────────────────────────────────────────────────────────
    async def async_update_map(self) -> bool:
        if not self.cloud_configured:
            _LOGGER.debug("Cloud není nakonfigurovaný — mapa se nestahuje")
            return False
        try:
            png, updated_at, info, rooms = await self.hass.async_add_executor_job(
                self._fetch_map
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Stažení mapy selhalo: %s", err)
            return False
        if not png:
            return False
        self.map_png = png
        self.map_updated_at = updated_at
        self.map_info = info
        self.map_rooms = rooms
        self.async_update_listeners()
        return True

    def _fetch_map(
        self,
    ) -> tuple[bytes | None, float, dict[str, Any], dict[int, dict[str, Any]]]:
        import time

        raw_layout = map_helper.fetch_layout(
            device_id=self.entry.data[CONF_DEVICE_ID],
            client_id=self.entry.options[CONF_CLIENT_ID],
            client_secret=self.entry.options[CONF_CLIENT_SECRET],
            region=self.entry.options.get(CONF_REGION, DEFAULT_REGION),
        )
        if not raw_layout:
            return None, 0.0, {}, {}
        return (
            map_helper.render_map(raw_layout),
            time.time(),
            map_helper.map_info(raw_layout),
            map_helper.room_geometry(raw_layout),
        )

    @property
    def rooms_geometry(self) -> list[dict[str, Any]]:
        """Místnosti z mapy s názvy z options — podklad pro klikací mapu."""
        labels = self.rooms
        return [
            {
                **data,
                "id": room_id,
                "name": labels.get(str(room_id)) or data.get("name") or f"Místnost {room_id}",
            }
            for room_id, data in sorted(self.map_rooms.items())
        ]
