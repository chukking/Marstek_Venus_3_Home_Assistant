"""Standalone-Test für den Marstek-UDP-Client gegen einen Loopback-Fake-Server.

Aufruf: python3 tests/test_api.py
Nur Loopback (127.0.0.1) wird verwendet.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os

_API_PATH = os.path.join(
    os.path.dirname(__file__), "..", "custom_components", "marstek_venus", "api.py"
)
_spec = importlib.util.spec_from_file_location("marstek_venus_api", _API_PATH)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)

MarstekApiClient = _module.MarstekApiClient
MarstekApiError = _module.MarstekApiError
MarstekConnectionError = _module.MarstekConnectionError

RESULTS = {
    "Marstek.GetDevice": {
        "device": "VenusE",
        "ver": 154,
        "ble_mac": "24215edb178f",
        "wifi_mac": "24215edb1780",
        "wifi_name": "MY_HOME",
        "ip": "127.0.0.1",
    },
    "Bat.GetStatus": {
        "id": 0,
        "soc": 98,
        "charg_flag": True,
        "dischrg_flag": True,
        "bat_temp": 25.0,
        "bat_capacity": 2508.0,
        "rated_capacity": 2560.0,
    },
    "ES.SetMode": {"id": 0, "set_result": True},
    "DOD.SET": {"id": 0, "set_result": True},
}


class FakeDevice(asyncio.DatagramProtocol):
    """Simuliert ein Marstek-Gerät auf 127.0.0.1."""

    def connection_made(self, transport) -> None:
        self.transport = transport

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        try:
            request = json.loads(data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return
        method = request.get("method", "")
        if method == "No.Reply":
            return
        if method == "Error.Test":
            response = {
                "id": request.get("id"),
                "src": "VenusE-24215edb178f",
                "error": {"code": -32601, "message": "Method not found"},
            }
        else:
            response = {
                "id": request.get("id"),
                "src": "VenusE-24215edb178f",
                "result": RESULTS.get(method, {"id": 0}),
            }
        self.transport.sendto(json.dumps(response).encode("utf-8"), addr)


async def start_fake_device() -> tuple[asyncio.DatagramTransport, int]:
    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(
        FakeDevice, local_addr=("127.0.0.1", 0)
    )
    port = transport.get_extra_info("sockname")[1]
    return transport, port


async def main() -> None:
    device_transport, port = await start_fake_device()
    try:
        client = MarstekApiClient("127.0.0.1", port, timeout=1.0)

        device = await client.async_get_device()
        assert device["device"] == "VenusE", device
        assert device["ver"] == 154, device

        bat = await client.async_request("Bat.GetStatus", {"id": 0})
        assert bat["soc"] == 98 and bat["charg_flag"] is True, bat

        assert await client.async_set_mode(
            {"mode": "Passive", "passive_cfg": {"power": -100, "cd_time": 300}}
        )
        assert await client.async_set_dod(36)

        try:
            await client.async_request("Error.Test", {"id": 0})
        except MarstekApiError as err:
            assert err.code == -32601, err
        else:
            raise AssertionError("Error.Test hätte MarstekApiError werfen müssen")

        try:
            await client.async_request("No.Reply", {"id": 0})
        except MarstekConnectionError:
            pass
        else:
            raise AssertionError("No.Reply hätte MarstekConnectionError werfen müssen")

        await client.async_close()

        devices = await MarstekApiClient.async_discover(
            port=port, timeout=1.0, broadcast_addr="127.0.0.1"
        )
        assert len(devices) == 1, devices
        assert devices[0]["src"] == "VenusE-24215edb178f", devices
        assert devices[0]["device"] == "VenusE", devices
    finally:
        device_transport.close()

    print("OK: alle API-Client-Tests bestanden")


if __name__ == "__main__":
    asyncio.run(main())
