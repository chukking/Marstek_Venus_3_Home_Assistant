"""Gemeinsame Basisklasse für alle Marstek-Entitäten."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import MarstekDataUpdateCoordinator


def device_info(entry: ConfigEntry) -> DeviceInfo:
    """DeviceInfo aus den bei der Einrichtung ermittelten Daten bauen."""
    sw_version = entry.data.get("ver")
    return DeviceInfo(
        identifiers={(DOMAIN, str(entry.unique_id))},
        name=entry.title,
        manufacturer=MANUFACTURER,
        model=entry.data.get("device"),
        sw_version=str(sw_version) if sw_version is not None else None,
    )


class MarstekEntity(CoordinatorEntity[MarstekDataUpdateCoordinator]):
    """Basisklasse mit gemeinsamem Device-Info."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: MarstekDataUpdateCoordinator) -> None:
        """Initialisieren."""
        super().__init__(coordinator)
        self._attr_device_info = device_info(coordinator.config_entry)
