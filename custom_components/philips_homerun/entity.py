"""Společný základ entit robota HomeRun."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import HomerunCoordinator


def device_info(coordinator: HomerunCoordinator) -> DeviceInfo:
    """DeviceInfo, který sdílí všechny entity jednoho robota."""
    return DeviceInfo(
        identifiers={(DOMAIN, coordinator.device_id)},
        manufacturer=MANUFACTURER,
        model=MODEL,
        name=coordinator.entry.title,
    )


class HomerunEntity(CoordinatorEntity[HomerunCoordinator]):
    """Entita navázaná na koordinátora a zařízení robota."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: HomerunCoordinator) -> None:
        """Inicializace entity."""
        super().__init__(coordinator)
        self._attr_device_info = device_info(coordinator)
