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
    MarstekConnectionError,
)
from .const import DEFAULT_SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)

COMPONENTS: tuple[tuple[str, str], ...] = (
    ("bat", METHOD_BAT_GET_STATUS),
    ("es", METHOD_ES_GET_STATUS),
    ("es_mode", METHOD_ES_GET_MODE),
    ("em", METHOD_EM_GET_STATUS),
    ("wifi", METHOD_WIFI_GET_STATUS),
)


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

    async def _async_request_with_retry(
        self, method: str, retries: int = 2
    ) -> tuple[dict[str, Any] | None, MarstekApiError | None]:
        """Einzelne Abfrage mit Wiederholung bei Zeitüberschreitung.

        Rückgabe (None, err) = Komponente nicht erreichbar;
        ({}, None) = Komponente antwortet, unterstützt die Methode aber nicht
        (z. B. modellabhängig, Doku Kap. 4).
        """
        last_err: MarstekApiError | None = None
        for attempt in range(retries + 1):
            try:
                return await self.api.async_request(method, {"id": 0}), None
            except MarstekConnectionError as err:
                last_err = err
                if attempt < retries:
                    _LOGGER.debug(
                        "%s: Zeitüberschreitung (Versuch %s/%s), versuche erneut",
                        method,
                        attempt + 1,
                        retries + 1,
                    )
                    await asyncio.sleep(0.5 * (attempt + 1))
            except MarstekApiError as err:
                _LOGGER.debug("%s wird vom Gerät nicht unterstützt: %s", method, err)
                return {}, None
        _LOGGER.debug("%s: nach %s Versuchen aufgegeben: %s", method, retries + 1, last_err)
        return None, last_err

    async def _async_update_data(self) -> dict[str, Any]:
        """Alle Status-Abfragen sequenziell ausführen (Kapitel 3 der Doku).

        Einzelne Komponenten dürfen ausfallen (modellabhängige Unterstützung,
        Doku Kap. 4); nur wenn keine einzige antwortet, schlägt das Update fehl.
        """
        data: dict[str, Any] = {}
        failed: list[str] = []
        last_err: MarstekApiError | None = None
        for key, method in COMPONENTS:
            result, err = await self._async_request_with_retry(method)
            if result is None:
                failed.append(method)
                last_err = err
                data[key] = {}
            else:
                data[key] = result
            await asyncio.sleep(0.1)
        if len(failed) == len(COMPONENTS):
            raise UpdateFailed(
                f"Alle Marstek-Abfragen fehlgeschlagen ({self.api.host}): {last_err}"
            )
        if failed:
            _LOGGER.warning(
                "Einige Marstek-Komponenten nicht erreichbar (%s): %s",
                self.api.host,
                ", ".join(failed),
            )
        return data
