"""Marstek Venus Integration für Home Assistant (Local API Rev 3.1.2)."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, ServiceCall
import homeassistant.helpers.config_validation as cv
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
import voluptuous as vol

from .api import MarstekApiClient, MarstekApiError
from .const import (
    CONF_TIMEOUT,
    DEFAULT_TIMEOUT,
    DOMAIN,
    MAX_POWER,
    MIN_POWER,
    MODE_MANUAL,
    MODE_PASSIVE,
    SERVICE_SET_MANUAL_SCHEDULE,
    SERVICE_SET_PASSIVE_MODE,
)
from .coordinator import MarstekDataUpdateCoordinator

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
]

_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _validate_hhmm(value: Any) -> str:
    """Zeitwert im Format hh:mm prüfen."""
    value = str(value)
    if not _HHMM.match(value):
        raise vol.Invalid("Zeit muss im Format hh:mm angegeben werden")
    return value


SET_PASSIVE_MODE_SCHEMA = cv.make_entity_service_schema(
    {
        vol.Required("power"): vol.All(
            vol.Coerce(float), vol.Range(min=MIN_POWER, max=MAX_POWER)
        ),
        vol.Optional("duration", default=300): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=86400)
        ),
    }
)

SET_MANUAL_SCHEDULE_SCHEMA = cv.make_entity_service_schema(
    {
        vol.Required("time_num"): vol.All(vol.Coerce(int), vol.Range(min=0, max=9)),
        vol.Required("start_time"): _validate_hhmm,
        vol.Required("end_time"): _validate_hhmm,
        vol.Optional("week_set", default=127): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=127)
        ),
        vol.Required("power"): vol.All(
            vol.Coerce(float), vol.Range(min=MIN_POWER, max=MAX_POWER)
        ),
        vol.Optional("enable", default=True): bool,
    }
)


@dataclass
class MarstekRuntime:
    """Laufzeitdaten eines Config Entries."""

    api: MarstekApiClient
    coordinator: MarstekDataUpdateCoordinator
    passive_power: float = 0.0
    passive_duration: int = 300
    extra: dict[str, Any] = field(default_factory=dict)


def _runtimes_for_device_ids(
    hass: HomeAssistant, device_ids: list[str]
) -> list[MarstekRuntime]:
    """Runtimes über die Geräte-IDs der Service-Ziele auflösen."""
    dev_reg = dr.async_get(hass)
    runtimes: list[MarstekRuntime] = []
    for device_id in device_ids:
        device = dev_reg.async_get(device_id)
        if device is None:
            continue
        for entry_id in device.config_entries:
            runtime = hass.data.get(DOMAIN, {}).get(entry_id)
            if isinstance(runtime, MarstekRuntime) and runtime not in runtimes:
                runtimes.append(runtime)
    return runtimes


async def _async_apply_mode(runtime: MarstekRuntime, config: dict[str, Any]) -> None:
    try:
        ok = await runtime.api.async_set_mode(config)
    except MarstekApiError as err:
        raise ServiceValidationError(f"Marstek-Anfrage fehlgeschlagen: {err}") from err
    if not ok:
        raise ServiceValidationError(
            "Das Gerät hat die Modus-Änderung abgelehnt (set_result=false)"
        )
    await runtime.coordinator.async_request_refresh()


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Services registrieren."""
    hass.data.setdefault(DOMAIN, {})

    async def handle_set_passive_mode(call: ServiceCall) -> None:
        runtimes = _runtimes_for_device_ids(hass, call.data.get("device_id", []))
        if not runtimes:
            raise ServiceValidationError("Kein Marstek-Gerät als Ziel angegeben")
        power = call.data["power"]
        duration = call.data["duration"]
        for runtime in runtimes:
            await _async_apply_mode(
                runtime,
                {
                    "mode": MODE_PASSIVE,
                    "passive_cfg": {"power": power, "cd_time": duration},
                },
            )

    async def handle_set_manual_schedule(call: ServiceCall) -> None:
        runtimes = _runtimes_for_device_ids(hass, call.data.get("device_id", []))
        if not runtimes:
            raise ServiceValidationError("Kein Marstek-Gerät als Ziel angegeben")
        manual_cfg = {
            "time_num": call.data["time_num"],
            "start_time": call.data["start_time"],
            "end_time": call.data["end_time"],
            "week_set": call.data["week_set"],
            "power": call.data["power"],
            "enable": 1 if call.data["enable"] else 0,
        }
        for runtime in runtimes:
            await _async_apply_mode(
                runtime, {"mode": MODE_MANUAL, "manual_cfg": manual_cfg}
            )

    hass.services.async_register(
        DOMAIN, SERVICE_SET_PASSIVE_MODE, handle_set_passive_mode,
        schema=SET_PASSIVE_MODE_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_MANUAL_SCHEDULE, handle_set_manual_schedule,
        schema=SET_MANUAL_SCHEDULE_SCHEMA,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Config Entry einrichten."""
    api = MarstekApiClient(
        entry.data[CONF_HOST],
        entry.data[CONF_PORT],
        timeout=entry.options.get(CONF_TIMEOUT, DEFAULT_TIMEOUT),
    )
    coordinator = MarstekDataUpdateCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()
    hass.data[DOMAIN][entry.entry_id] = MarstekRuntime(
        api=api,
        coordinator=coordinator,
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Bei Options-Änderungen neu laden."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Config Entry entladen."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        runtime = hass.data[DOMAIN].pop(entry.entry_id)
        await runtime.api.async_close()
    return unload_ok
