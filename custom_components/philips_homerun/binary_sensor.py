"""Diagnostika spojení — binární senzor dostupnosti robota."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import HomerunCoordinator
from .entity import HomerunEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Založí binární senzor spojení."""
    coordinator: HomerunCoordinator = entry.runtime_data
    async_add_entities([HomerunConnection(coordinator)])


class HomerunConnection(HomerunEntity, BinarySensorEntity):
    """``on`` = poslední lokální dotaz na robota prošel."""

    _attr_translation_key = "connection"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator: HomerunCoordinator) -> None:
        """Inicializace entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_connection"

    @property
    def is_on(self) -> bool:
        """Stav posledního pollu — stejná pravda, jakou vidí ostatní entity."""
        return self.coordinator.last_update_success
