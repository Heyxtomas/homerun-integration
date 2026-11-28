"""Mapová entita — po každém stažení se změní její stav, takže se karta obnoví."""

from __future__ import annotations

import logging

from homeassistant.components.image import ImageEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .coordinator import HomerunCoordinator
from .entity import device_info
from .floorplan import floorplan_info
from .map_view import MAP_URL

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Založí mapovou entitu."""
    coordinator: HomerunCoordinator = entry.runtime_data
    async_add_entities([HomerunMapImage(coordinator)])


class HomerunMapImage(ImageEntity, CoordinatorEntity[HomerunCoordinator]):
    """Půdorys z Tuya cloudu jako PNG."""

    _attr_content_type = "image/png"
    _attr_has_entity_name = True
    _attr_translation_key = "map"

    def __init__(self, coordinator: HomerunCoordinator) -> None:
        """Inicializace entity.

        ``ImageEntity`` má vlastní ``__init__`` (HTTP klient, tokeny) a nedědí dál,
        proto se obě báze inicializují explicitně a v tomto pořadí.
        """
        ImageEntity.__init__(self, coordinator.hass)
        CoordinatorEntity.__init__(self, coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_map"
        self._attr_device_info = device_info(coordinator)
        self._last_map_ts: float | None = None

    async def async_added_to_hass(self) -> None:
        """Při přidání zkusí stáhnout mapu, pokud je cloud nastavený."""
        await super().async_added_to_hass()
        if self.coordinator.map_png is None and self.coordinator.cloud_configured:
            self.hass.async_create_task(self.coordinator.async_update_map())

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Kdy byla mapa stažena, geometrie místností a stav šablon.

        Dashboard nemá vlastní entitu pro „jsou šablony zachycené?“, takže to
        nese tenhle atribut: karta podle něj pozná, jestli dlaždice místnosti
        může spustit úklid, nebo má jen otevřít more-info s vysvětlením.
        """
        labels = self.coordinator.rooms
        missing = [
            labels.get(str(room_id), f"Místnost {room_id}")
            for room_id in self.coordinator.missing_templates
        ]
        return {
            "downloaded_at": self.coordinator.map_updated_at,
            "cloud_configured": self.coordinator.cloud_configured,
            # Stálá URL bez tokenu a bez cache — na ni míří picture-elements karta.
            "image_url": MAP_URL,
            "map_info": self.coordinator.map_info,
            # Geometrie místností (střed a rámeček v %) pro klikací mapu.
            "rooms": self.coordinator.rooms_geometry,
            # Zachycené šablony místností: ID místností, pro které robot poslal
            # rámce 0x51. Pro ně umí clean_rooms spustit úklid.
            "templates": sorted(self.coordinator.templates),
            "templates_missing": missing,
            "templates_badge": "šablony chybí" if missing else None,
            # Vlastní podklad mapy (nahraný screenshot půdorysu): None, když
            # karta kreslí PNG z robota. Jinak URL obrázku a kalibrace.
            "floorplan": floorplan_info(self.hass),
            "templates_hint": (
                "Pro tuhle místnost zatím nejsou zachycené šablony, takže ji "
                "robot neumí uklidit samostatně. Otevři v aplikaci Tuya výběr "
                "místnosti, nech robota poslat rámce a pak v Home Assistant "
                "stiskni „Zachytit šablony“."
                if missing
                else None
            ),
        }

    async def async_image(self) -> bytes | None:
        """Vrátí PNG; když chybí, zkusí ho stáhnout."""
        if self.coordinator.map_png is None:
            await self.coordinator.async_update_map()
        return self.coordinator.map_png

    @callback
    def _handle_coordinator_update(self) -> None:
        """Nová mapa = nový ``image_last_updated`` = frontend si obrázek vyžádá znovu."""
        updated_at = self.coordinator.map_updated_at
        if updated_at and updated_at != self._last_map_ts:
            self._last_map_ts = updated_at
            self._attr_image_last_updated = dt_util.utc_from_timestamp(updated_at)
        self.async_write_ha_state()
