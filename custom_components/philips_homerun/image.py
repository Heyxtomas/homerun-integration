"""Mapová entita — po každém stažení se změní její stav, takže se karta obnoví."""

from __future__ import annotations

import logging

from homeassistant.components.image import ImageEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import HomerunCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: HomerunCoordinator = entry.runtime_data
    async_add_entities([HomerunMapImage(coordinator)])


class HomerunMapImage(CoordinatorEntity[HomerunCoordinator], ImageEntity):
    """Půdorys z Tuya cloudu jako PNG."""

    _attr_content_type = "image/png"

    def __init__(self, coordinator: HomerunCoordinator) -> None:
        CoordinatorEntity.__init__(self, coordinator)
        ImageEntity.__init__(self, coordinator.hass)
        self._attr_unique_id = f"{coordinator.entry.data['device_id']}_map"
        self._attr_name = "Mapa"
        self._last_map_ts: float | None = None
        self._attr_device_info = {
            "identifiers": {(DOMAIN, coordinator.entry.data["device_id"])},
            "manufacturer": "Philips",
            "model": "HomeRun 2000 (XU2000)",
            "name": "Vysavač",
        }

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self.coordinator.map_png is None and self.coordinator.cloud_configured:
            self.hass.async_create_task(self.coordinator.async_update_map())

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "stazeno": self.coordinator.map_updated_at,
            "cloud_nakonfigurovan": self.coordinator.cloud_configured,
        }

    async def async_image(self) -> bytes | None:
        if self.coordinator.map_png is None:
            await self.coordinator.async_update_map()
        return self.coordinator.map_png

    @callback
    def _handle_coordinator_update(self) -> None:
        """Nová mapa = nový stav entity = frontend si vyžádá obrázek znovu."""
        updated_at = self.coordinator.map_updated_at
        if updated_at and updated_at != self._last_map_ts:
            from homeassistant.util import dt as dt_util

            self._last_map_ts = updated_at
            self._attr_image_last_updated = dt_util.utc_from_timestamp(updated_at)
        self.async_write_ha_state()
