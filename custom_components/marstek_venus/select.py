"""Select-Entität für den Betriebsmodus (ES.SetMode lt. Doku 3.6.2)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import MarstekApiError
from .const import (
    DOMAIN,
    MODE_MANUAL,
    MODE_PASSIVE,
    MODE_UPS,
    MODES,
    MODE_CONFIG_KEY,
)
from .coordinator import MarstekDataUpdateCoordinator
from .entity import MarstekEntity


def _normalize_mode(mode: str | None) -> str | None:
    """Modus aus ES.GetMode normalisieren (Doku nennt teils 'Ups')."""
    if mode is None:
        return None
    if mode.lower() == "ups":
        return MODE_UPS
    return mode if mode in MODES else None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Select-Entität anlegen."""
    coordinator: MarstekDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id].coordinator
    async_add_entities([MarstekModeSelect(coordinator, entry)])


class MarstekModeSelect(MarstekEntity, SelectEntity):
    """Betriebsmodus-Auswahl (Auto / AI / Manual / Passive / UPS)."""

    _attr_translation_key = "operating_mode"
    _attr_options = MODES

    def __init__(
        self, coordinator: MarstekDataUpdateCoordinator, entry: ConfigEntry
    ) -> None:
        """Initialisieren."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.unique_id}_operating_mode"

    @property
    def current_option(self) -> str | None:
        """Aktuellen Modus aus ES.GetMode lesen."""
        return _normalize_mode(self.coordinator.data["es_mode"].get("mode"))

    async def async_select_option(self, option: str) -> None:
        """Gewählten Modus per ES.SetMode an das Gerät senden."""
        runtime = self.hass.data[DOMAIN][self.coordinator.config_entry.entry_id]
        if option == MODE_PASSIVE:
            config = {
                "mode": MODE_PASSIVE,
                "passive_cfg": {
                    "power": runtime.passive_power,
                    "cd_time": runtime.passive_duration,
                },
            }
        elif option == MODE_MANUAL:
            config = {
                "mode": MODE_MANUAL,
                "manual_cfg": {
                    "time_num": 0,
                    "start_time": "00:00",
                    "end_time": "23:59",
                    "week_set": 127,
                    "power": 0,
                    "enable": 0,
                },
            }
        else:
            config = {"mode": option, MODE_CONFIG_KEY[option]: {"enable": 1}}
        try:
            ok = await runtime.api.async_set_mode(config)
        except MarstekApiError as err:
            raise HomeAssistantError(f"ES.SetMode fehlgeschlagen: {err}") from err
        if not ok:
            raise HomeAssistantError(
                "Das Gerät hat die Modus-Änderung abgelehnt (set_result=false)"
            )
        await self.coordinator.async_request_refresh()
