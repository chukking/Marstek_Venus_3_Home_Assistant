"""Binary Sensoren für Marstek Venus Geräte."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import MarstekDataUpdateCoordinator
from .entity import MarstekEntity


@dataclass(frozen=True, kw_only=True)
class MarstekBinarySensorEntityDescription(BinarySensorEntityDescription):
    """Beschreibt einen Marstek-Binary-Sensor."""

    is_on_fn: Callable[[dict[str, Any]], bool | None]


def _ct_connected(data: dict[str, Any]) -> bool | None:
    """CT-Status aus EM.GetStatus, Fallback auf ES.GetMode.ct_state."""
    value = data["em"].get("ct_state")
    if value is None:
        value = data["es_mode"].get("ct_state")
    return None if value is None else value == 1


SENSORS: tuple[MarstekBinarySensorEntityDescription, ...] = (
    MarstekBinarySensorEntityDescription(
        key="charging",
        translation_key="charging",
        device_class=BinarySensorDeviceClass.BATTERY_CHARGING,
        is_on_fn=lambda d: (
            None if d["bat"].get("charg_flag") is None
            else bool(d["bat"].get("charg_flag"))
        ),
    ),
    MarstekBinarySensorEntityDescription(
        key="discharging",
        translation_key="discharging",
        icon="mdi:battery-arrow-down",
        is_on_fn=lambda d: (
            None if d["bat"].get("dischrg_flag") is None
            else bool(d["bat"].get("dischrg_flag"))
        ),
    ),
    MarstekBinarySensorEntityDescription(
        key="ct_connected",
        translation_key="ct_connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        is_on_fn=_ct_connected,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Binary Sensoren anlegen."""
    coordinator: MarstekDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id].coordinator
    async_add_entities(
        MarstekBinarySensor(coordinator, entry, description)
        for description in SENSORS
    )


class MarstekBinarySensor(MarstekEntity, BinarySensorEntity):
    """Einzelner Marstek-Binary-Sensor."""

    entity_description: MarstekBinarySensorEntityDescription

    def __init__(
        self,
        coordinator: MarstekDataUpdateCoordinator,
        entry: ConfigEntry,
        description: MarstekBinarySensorEntityDescription,
    ) -> None:
        """Initialisieren."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.unique_id}_{description.key}"

    @property
    def is_on(self) -> bool | None:
        """Zustand aus den Coordinator-Daten lesen."""
        return self.entity_description.is_on_fn(self.coordinator.data)
