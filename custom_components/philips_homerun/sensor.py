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
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfArea, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DP_BATTERY,
    DP_CLEAN_AREA,
    DP_CLEAN_TIME,
    DP_DUST_CLOTH,
    DP_FAULT,
    DP_FILTER,
    DP_ROLL_BRUSH,
    DP_SIDE_BRUSH,
    DP_STATUS,
    DP_TOTAL_AREA,
    DP_TOTAL_COUNT,
    DP_TOTAL_TIME,
    STATUS_VALUES,
)
from .coordinator import HomerunCoordinator
from .entity import HomerunEntity


@dataclass(frozen=True, kw_only=True)
class HomerunSensorDescription(SensorEntityDescription):
    """Popis senzoru včetně DP, ze kterého se čte."""

    dp: int = 0


@dataclass(frozen=True, kw_only=True)
class HomerunDiagDescription(SensorEntityDescription):
    """Diagnostický senzor — čte atribut koordinátora, ne DP."""

    attr: str = ""


SENSORS: tuple[HomerunSensorDescription, ...] = (
    HomerunSensorDescription(
        key="status",
        dp=DP_STATUS,
        device_class=SensorDeviceClass.ENUM,
        options=list(STATUS_VALUES),
    ),
    HomerunSensorDescription(
        key="battery",
        dp=DP_BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    HomerunSensorDescription(
        key="cleaning_time",
        dp=DP_CLEAN_TIME,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    HomerunSensorDescription(
        key="cleaning_area",
        dp=DP_CLEAN_AREA,
        native_unit_of_measurement=UnitOfArea.SQUARE_METERS,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    HomerunSensorDescription(
        key="total_area",
        dp=DP_TOTAL_AREA,
        native_unit_of_measurement=UnitOfArea.SQUARE_METERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    HomerunSensorDescription(
        key="total_count",
        dp=DP_TOTAL_COUNT,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    HomerunSensorDescription(
        key="total_time",
        dp=DP_TOTAL_TIME,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    HomerunSensorDescription(
        key="side_brush",
        dp=DP_SIDE_BRUSH,
        native_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    HomerunSensorDescription(
        key="roll_brush",
        dp=DP_ROLL_BRUSH,
        native_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    HomerunSensorDescription(
        key="filter",
        dp=DP_FILTER,
        native_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    HomerunSensorDescription(
        key="dust_cloth",
        dp=DP_DUST_CLOTH,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    HomerunSensorDescription(
        key="fault",
        dp=DP_FAULT,
    ),
)


# Diagnostika spojení: ve výchozím stavu vypnutá, ať UI nezaplavují technické
# entity — zapínají se v nastavení entity, když je potřeba ladit.
DIAGNOSTIC_SENSORS: tuple[HomerunDiagDescription, ...] = (
    HomerunDiagDescription(
        key="last_error",
        attr="last_error",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        icon="mdi:alert-circle-outline",
    ),
    HomerunDiagDescription(
        key="connection_failures",
        attr="connection_failures",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:lan-disconnect",
    ),
    HomerunDiagDescription(
        key="last_success",
        attr="last_success",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        icon="mdi:clock-check-outline",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Založí senzory robota."""
    coordinator: HomerunCoordinator = entry.runtime_data
    async_add_entities(
        [
            *(HomerunSensor(coordinator, description) for description in SENSORS),
            *(HomerunDiagnosticSensor(coordinator, description) for description in DIAGNOSTIC_SENSORS),
        ]
    )


class HomerunSensor(HomerunEntity, SensorEntity):
    """Senzor čtoucí jeden DP robota."""

    entity_description: HomerunSensorDescription

    def __init__(
        self, coordinator: HomerunCoordinator, description: HomerunSensorDescription
    ) -> None:
        """Inicializace senzoru."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.device_id}_{description.key}"
        self._attr_translation_key = description.key

    @property
    def native_value(self) -> int | float | str | None:
        """Hodnota DP; čísla i texty (stav robota)."""
        value = (self.coordinator.data or {}).get(str(self.entity_description.dp))
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, (int, float, str)):
            return value
        return None


class HomerunDiagnosticSensor(HomerunEntity, SensorEntity):
    """Senzor, který čte stav spojení z koordinátora (ne z DP robota)."""

    entity_description: HomerunDiagDescription

    def __init__(
        self, coordinator: HomerunCoordinator, description: HomerunDiagDescription
    ) -> None:
        """Inicializace senzoru."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.device_id}_{description.key}"
        self._attr_translation_key = description.key

    @property
    def native_value(self) -> int | float | str | None:
        """Hodnota atributu koordinátora (čas, počet chyb, text chyby)."""
        return getattr(self.coordinator, self.entity_description.attr, None)
