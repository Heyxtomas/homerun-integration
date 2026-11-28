"""Senzory stavu a spotřebního materiálu (vše lokálně z DP)."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfArea, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DOMAIN,
    DP_BATTERY,
    DP_CLEAN_AREA,
    DP_CLEAN_TIME,
    DP_DUST_CLOTH,
    DP_FAULT,
    DP_FILTER,
    DP_ROLL_BRUSH,
    DP_SIDE_BRUSH,
    DP_TOTAL_AREA,
    DP_TOTAL_COUNT,
    DP_TOTAL_TIME,
)
from .coordinator import HomerunCoordinator


@dataclass(frozen=True, kw_only=True)
class HomerunSensor(SensorEntityDescription):
    """Popis senzoru včetně DP."""

    dp: int = 0


SENSORS: tuple[HomerunSensor, ...] = (
    HomerunSensor(
        key="battery",
        name="Baterie",
        dp=DP_BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    HomerunSensor(
        key="cleaning_time",
        name="Doba úklidu",
        dp=DP_CLEAN_TIME,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    HomerunSensor(
        key="cleaning_area",
        name="Uklizená plocha",
        dp=DP_CLEAN_AREA,
        native_unit_of_measurement=UnitOfArea.SQUARE_METERS,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    HomerunSensor(
        key="total_area",
        name="Celková uklizená plocha",
        dp=DP_TOTAL_AREA,
        native_unit_of_measurement=UnitOfArea.SQUARE_METERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    HomerunSensor(
        key="total_count",
        name="Počet úklidů",
        dp=DP_TOTAL_COUNT,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:counter",
    ),
    HomerunSensor(
        key="total_time",
        name="Celkový čas úklidu",
        dp=DP_TOTAL_TIME,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    HomerunSensor(
        key="side_brush",
        name="Životnost bočního kartáče",
        dp=DP_SIDE_BRUSH,
        native_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:rotate-3d-variant",
    ),
    HomerunSensor(
        key="roll_brush",
        name="Životnost rotačního kartáče",
        dp=DP_ROLL_BRUSH,
        native_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:brush",
    ),
    HomerunSensor(
        key="filter",
        name="Životnost filtru",
        dp=DP_FILTER,
        native_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:air-filter",
    ),
    HomerunSensor(
        key="dust_cloth",
        name="Životnost mopu",
        dp=DP_DUST_CLOTH,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:water",
    ),
    HomerunSensor(
        key="fault",
        name="Chybový kód",
        dp=DP_FAULT,
        icon="mdi:alert-circle-outline",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: HomerunCoordinator = entry.runtime_data
    async_add_entities(HomerunSensorEntity(coordinator, description) for description in SENSORS)


class HomerunSensorEntity(CoordinatorEntity[HomerunCoordinator], SensorEntity):
    """Senzor čtoucí jeden DP."""

    entity_description: HomerunSensor

    def __init__(self, coordinator: HomerunCoordinator, description: HomerunSensor) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.entry.data['device_id']}_{description.key}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, coordinator.entry.data["device_id"])},
            "manufacturer": "Philips",
            "model": "HomeRun 2000 (XU2000)",
            "name": "Vysavač",
        }

    @property
    def native_value(self) -> int | float | None:
        value = (self.coordinator.data or {}).get(str(self.entity_description.dp))
        if isinstance(value, bool):
            return int(value)
        return value if isinstance(value, (int, float)) else None
