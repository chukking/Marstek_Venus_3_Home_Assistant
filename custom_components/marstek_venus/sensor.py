"""Sensoren für Marstek Venus Geräte (Bat/ES/EM/Wifi lt. Doku Kapitel 3)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MODES
from .coordinator import MarstekDataUpdateCoordinator
from .entity import MarstekEntity


def _num(value: Any) -> float | None:
    """Wert robust in float umwandeln (soc kann laut Doku auch string sein)."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _energy_kwh(value: Any, divisor: float) -> float | None:
    """Rohwert nach kWh umrechnen (Einheiten laut Doku: 0.01 kWh, Wh, 0.1 Wh)."""
    number = _num(value)
    return None if number is None else number / divisor


def _soc(data: dict[str, Any]) -> float | None:
    """SOC aus Bat.GetStatus, Fallback auf ES.GetStatus.bat_soc."""
    value = _num(data["bat"].get("soc"))
    return value if value is not None else _num(data["es"].get("bat_soc"))


def _bat_capacity(data: dict[str, Any]) -> float | None:
    """Restkapazität aus Bat.GetStatus, Fallback auf ES.GetStatus.bat_cap."""
    value = _num(data["bat"].get("bat_capacity"))
    return value if value is not None else _num(data["es"].get("bat_cap"))


@dataclass(frozen=True, kw_only=True)
class MarstekSensorEntityDescription(SensorEntityDescription):
    """Beschreibt einen Marstek-Sensor."""

    value_fn: Callable[[dict[str, Any]], Any]


SENSORS: tuple[MarstekSensorEntityDescription, ...] = (
    MarstekSensorEntityDescription(
        key="soc",
        translation_key="soc",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_soc,
    ),
    MarstekSensorEntityDescription(
        key="bat_power",
        translation_key="bat_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _num(d["es"].get("bat_power")),
    ),
    MarstekSensorEntityDescription(
        key="pv_power",
        translation_key="pv_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _num(d["es"].get("pv_power")),
    ),
    MarstekSensorEntityDescription(
        key="ongrid_power",
        translation_key="ongrid_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _num(d["es"].get("ongrid_power")),
    ),
    MarstekSensorEntityDescription(
        key="offgrid_power",
        translation_key="offgrid_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _num(d["es"].get("offgrid_power")),
    ),
    MarstekSensorEntityDescription(
        key="bat_temp",
        translation_key="bat_temp",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _num(d["bat"].get("bat_temp")),
    ),
    MarstekSensorEntityDescription(
        key="bat_capacity",
        translation_key="bat_capacity",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        value_fn=_bat_capacity,
    ),
    MarstekSensorEntityDescription(
        key="rated_capacity",
        translation_key="rated_capacity",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        value_fn=lambda d: _num(d["bat"].get("rated_capacity")),
    ),
    MarstekSensorEntityDescription(
        key="total_pv_energy",
        translation_key="total_pv_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: _energy_kwh(d["es"].get("total_pv_energy"), 100),
    ),
    MarstekSensorEntityDescription(
        key="total_grid_output_energy",
        translation_key="total_grid_output_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: _energy_kwh(d["es"].get("total_grid_output_energy"), 1000),
    ),
    MarstekSensorEntityDescription(
        key="total_grid_input_energy",
        translation_key="total_grid_input_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: _energy_kwh(d["es"].get("total_grid_input_energy"), 1000),
    ),
    MarstekSensorEntityDescription(
        key="total_load_energy",
        translation_key="total_load_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: _energy_kwh(d["es"].get("total_load_energy"), 1000),
    ),
    MarstekSensorEntityDescription(
        key="em_total_power",
        translation_key="em_total_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _num(d["em"].get("total_power")),
    ),
    MarstekSensorEntityDescription(
        key="em_a_power",
        translation_key="em_a_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _num(d["em"].get("a_power")),
    ),
    MarstekSensorEntityDescription(
        key="em_b_power",
        translation_key="em_b_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _num(d["em"].get("b_power")),
    ),
    MarstekSensorEntityDescription(
        key="em_c_power",
        translation_key="em_c_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _num(d["em"].get("c_power")),
    ),
    MarstekSensorEntityDescription(
        key="em_input_energy",
        translation_key="em_input_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: _energy_kwh(d["em"].get("input_energy"), 10000),
    ),
    MarstekSensorEntityDescription(
        key="em_output_energy",
        translation_key="em_output_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: _energy_kwh(d["em"].get("output_energy"), 10000),
    ),
    MarstekSensorEntityDescription(
        key="wifi_rssi",
        translation_key="wifi_rssi",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _num(d["wifi"].get("rssi")),
    ),
    MarstekSensorEntityDescription(
        key="mode",
        translation_key="mode",
        device_class=SensorDeviceClass.ENUM,
        options=MODES,
        value_fn=lambda d: d["es_mode"].get("mode"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Sensoren anlegen."""
    coordinator: MarstekDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id].coordinator
    async_add_entities(
        MarstekSensor(coordinator, entry, description) for description in SENSORS
    )


class MarstekSensor(MarstekEntity, SensorEntity):
    """Einzelner Marstek-Sensor."""

    entity_description: MarstekSensorEntityDescription

    def __init__(
        self,
        coordinator: MarstekDataUpdateCoordinator,
        entry: ConfigEntry,
        description: MarstekSensorEntityDescription,
    ) -> None:
        """Initialisieren."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.unique_id}_{description.key}"

    @property
    def native_value(self):
        """Aktuellen Wert aus den Coordinator-Daten lesen."""
        return self.entity_description.value_fn(self.coordinator.data)
