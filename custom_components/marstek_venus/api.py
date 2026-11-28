"""Asyncio-UDP-Client für die Marstek Device Local API (Rev 3.1.2).

Das Protokoll ist JSON-RPC über UDP (Standard-Port 30000). Dieser Client
ist bewusst unabhängig von Home Assistant, damit er isoliert testbar ist.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

_LOGGER = logging.getLogger(__name__)

DEFAULT_PORT = 30000
DEFAULT_TIMEOUT = 5.0
DISCOVERY_BROADCAST_ADDR = "255.255.255.255"
DISCOVERY_METHOD = "Marstek.GetDevice"

METHOD_GET_DEVICE = "Marstek.GetDevice"
METHOD_WIFI_GET_STATUS = "Wifi.GetStatus"
METHOD_BLE_GET_STATUS = "BLE.GetStatus"
METHOD_BAT_GET_STATUS = "Bat.GetStatus"
METHOD_PV_GET_STATUS = "PV.GetStatus"
METHOD_ES_GET_STATUS = "ES.GetStatus"
METHOD_ES_SET_MODE = "ES.SetMode"
METHOD_ES_GET_MODE = "ES.GetMode"
METHOD_EM_GET_STATUS = "EM.GetStatus"
METHOD_DOD_SET = "DOD.SET"


class MarstekApiError(Exception):
    """Das Gerät hat mit einem JSON-RPC-Fehler geantwortet."""

    def __init__(self, code: int | None, message: str) -> None:
        """Initialisieren."""
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message


class MarstekConnectionError(MarstekApiError):
    """Das Gerät hat innerhalb des Zeitlimits nicht geantwortet."""


class _RequestProtocol(asyncio.DatagramProtocol):
    """Leitet empfangene Datagramme an den Client zurück."""

    def __init__(self, client: MarstekApiClient) -> None:
        """Initialisieren."""
        self._client = client

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        """Antwort des Geräts verarbeiten."""
        self._client._handle_datagram(data, addr)

    def error_received(self, exc: Exception) -> None:
        """UDP-Fehler protokollieren."""
        _LOGGER.debug("UDP-Fehler: %s", exc)


class MarstekApiClient:
    """Minimaler JSON-RPC-over-UDP-Client für ein Marstek-Gerät."""

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_PORT,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        """Initialisieren."""
        self.host = host
        self.port = port
        self.timeout = timeout
        self._transport: asyncio.DatagramTransport | None = None
        self._pending: dict[int, asyncio.Future[dict[str, Any]]] = {}
        self._request_id = 0

    async def _ensure_transport(self) -> None:
        if self._transport is not None:
            return
        loop = asyncio.get_running_loop()
        try:
            transport, _ = await loop.create_datagram_endpoint(
                lambda: _RequestProtocol(self),
                local_addr=("0.0.0.0", self.port),
                allow_broadcast=True,
            )
        except OSError:
            _LOGGER.debug(
                "Lokaler UDP-Port %s nicht verfügbar, nutze ephemeralen Port",
                self.port,
            )
            transport, _ = await loop.create_datagram_endpoint(
                lambda: _RequestProtocol(self),
                local_addr=("0.0.0.0", 0),
                allow_broadcast=True,
            )
        self._transport = transport

    def _handle_datagram(self, data: bytes, addr: tuple[str, int]) -> None:
        if addr[0] != self.host:
            _LOGGER.debug("Antwort von unerwarteter Adresse %s verworfen", addr[0])
            return
        try:
            message = json.loads(data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            _LOGGER.debug("Ungültige Antwort von %s: %r", addr[0], data[:200])
            return
        if not isinstance(message, dict):
            return
        future = self._pending.pop(message.get("id"), None)
        if future is None or future.done():
            _LOGGER.debug("Antwort mit unbekannter id %r verworfen", message.get("id"))
            return
        if "error" in message:
            error = message["error"] or {}
            future.set_exception(
                MarstekApiError(
                    error.get("code"), error.get("message", "Unbekannter Fehler")
                )
            )
        else:
            future.set_result(message)

    async def async_request(
        self, method: str, params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Sende eine Anfrage und liefere das ``result``-Objekt zurück."""
        await self._ensure_transport()
        assert self._transport is not None
        self._request_id += 1
        request_id = self._request_id
        loop = asyncio.get_running_loop()
        future: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending[request_id] = future
        payload = json.dumps(
            {
                "id": request_id,
                "method": method,
                "params": params if params is not None else {},
            }
        ).encode("utf-8")
        try:
            self._transport.sendto(payload, (self.host, self.port))
            message = await asyncio.wait_for(future, self.timeout)
        except asyncio.TimeoutError as err:
            self._pending.pop(request_id, None)
            raise MarstekConnectionError(
                None, f"Zeitüberschreitung bei {method} von {self.host}"
            ) from err
        return message.get("result") or {}

    async def async_get_device(self, ble_mac: str = "0") -> dict[str, Any]:
        """Marstek.GetDevice – Geräteinformation abfragen."""
        return await self.async_request(METHOD_GET_DEVICE, {"ble_mac": ble_mac})

    async def async_set_mode(self, config: dict[str, Any]) -> bool:
        """ES.SetMode – Betriebsmodus setzen, True bei set_result."""
        result = await self.async_request(
            METHOD_ES_SET_MODE, {"id": 0, "config": config}
        )
        return bool(result.get("set_result"))

    async def async_set_dod(self, value: int) -> bool:
        """DOD.SET – Entladetiefe (Depth of Discharge) setzen."""
        result = await self.async_request(METHOD_DOD_SET, {"value": value})
        return bool(result.get("set_result"))

    async def async_close(self) -> None:
        """Transport schließen und offene Anfragen abbrechen."""
        if self._transport is not None:
            self._transport.close()
            self._transport = None
        for future in self._pending.values():
            if not future.done():
                future.set_exception(
                    MarstekConnectionError(None, "Verbindung geschlossen")
                )
        self._pending.clear()

    @staticmethod
    async def async_discover(
        port: int = DEFAULT_PORT,
        timeout: float = 3.0,
        broadcast_addr: str = DISCOVERY_BROADCAST_ADDR,
    ) -> list[dict[str, Any]]:
        """UDP-Broadcast senden und gefundene Marstek-Geräte zurückgeben."""
        loop = asyncio.get_running_loop()
        received: asyncio.Queue[tuple[tuple[str, int], dict[str, Any]]] = (
            asyncio.Queue()
        )

        class _DiscoveryProtocol(asyncio.DatagramProtocol):
            def datagram_received(
                self, data: bytes, addr: tuple[str, int]
            ) -> None:
                try:
                    message = json.loads(data.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    return
                if isinstance(message, dict) and "result" in message:
                    received.put_nowait((addr, message))

        transport, _ = await loop.create_datagram_endpoint(
            _DiscoveryProtocol,
            local_addr=("0.0.0.0", 0),
            allow_broadcast=True,
        )
        devices: dict[str, dict[str, Any]] = {}
        try:
            payload = json.dumps(
                {
                    "id": 0,
                    "method": DISCOVERY_METHOD,
                    "params": {"ble_mac": "0"},
                }
            ).encode("utf-8")
            transport.sendto(payload, (broadcast_addr, port))
            deadline = loop.time() + timeout
            while True:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    break
                try:
                    addr, message = await asyncio.wait_for(
                        received.get(), remaining
                    )
                except asyncio.TimeoutError:
                    break
                src = message.get("src")
                result = message.get("result") or {}
                if not src or src in devices:
                    continue
                devices[src] = {
                    "src": src,
                    "ip": result.get("ip") or addr[0],
                    "device": result.get("device"),
                    "ver": result.get("ver"),
                    "ble_mac": result.get("ble_mac"),
                    "wifi_mac": result.get("wifi_mac"),
                    "wifi_name": result.get("wifi_name"),
                }
        finally:
            transport.close()
        return list(devices.values())
