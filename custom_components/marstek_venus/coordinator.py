"""DataUpdateCoordinator für Marstek Venus Geräte."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    METHOD_BAT_GET_STATUS,
    METHOD_EM_GET_STATUS,
    METHOD_ES_GET_MODE,
    METHOD_ES_GET_STATUS,
    METHOD_WIFI_GET_STATUS,
    MarstekApiClient,
    MarstekApiError,
)
from .const import DEFAULT_SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)


class MarstekDataUpdateCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Koordiniert das Polling aller dokumentierten Status-Komponenten."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, api: MarstekApiClient
    ) -> None:
        """Initialisieren."""
        super().__init__(
            hass,
            _LOGGER,
            name=f"marstek_venus_{entry.entry_id}",
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
            config_entry=entry,
        )
        self.api = api

    async def _async_update_data(self) -> dict[str, Any]:
        """Alle Status-Abfragen parallel ausführen (Kapitel 3 der Doku)."""
        try:
            bat, es, es_mode, em, wifi = await asyncio.gather(
                self.api.async_request(METHOD_BAT_GET_STATUS, {"id": 0}),
                self.api.async_request(METHOD_ES_GET_STATUS, {"id": 0}),
                self.api.async_request(METHOD_ES_GET_MODE, {"id": 0}),
                self.api.async_request(METHOD_EM_GET_STATUS, {"id": 0}),
                self.api.async_request(METHOD_WIFI_GET_STATUS, {"id": 0}),
            )
        except MarstekApiError as err:
            raise UpdateFailed(f"Fehler bei der Marstek-Abfrage: {err}") from err
        return {
            "bat": bat,
            "es": es,
            "es_mode": es_mode,
            "em": em,
            "wifi": wifi,
        }
