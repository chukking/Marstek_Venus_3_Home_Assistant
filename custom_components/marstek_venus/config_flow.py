"""Config Flow für die Marstek Venus Integration."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import callback
from homeassistant.helpers import selector
import voluptuous as vol

from .api import DEFAULT_PORT, DEFAULT_TIMEOUT, MarstekApiClient, MarstekApiError
from .const import CONF_TIMEOUT, DEFAULT_SCAN_INTERVAL, DOMAIN

SOURCE_DISCOVER = "discover"
SOURCE_MANUAL = "manual"

MANUAL_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=65535)
        ),
    }
)


class MarstekVenusConfigFlow(ConfigFlow, domain=DOMAIN):
    """Config Flow: Geräte per UDP-Broadcast finden oder manuell eintragen."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialisieren."""
        self._discovered: dict[str, dict[str, Any]] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Menü: Discovery oder manuelle Konfiguration."""
        return self.async_show_menu(
            step_id="user", menu_options=[SOURCE_DISCOVER, SOURCE_MANUAL]
        )

    async def async_step_discover(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """UDP-Broadcast ausführen und gefundene Geräte zur Auswahl anbieten."""
        if user_input is not None:
            device = self._discovered[user_input["device"]]
            return self._create_entry_from_device(device)

        devices = await MarstekApiClient.async_discover(port=DEFAULT_PORT, timeout=3.0)
        if not devices:
            return self.async_abort(reason="no_devices_found")
        self._discovered = {device["src"]: device for device in devices}
        options = [
            selector.SelectSelectorOption(
                value=src,
                label=f"{d.get('device') or 'Marstek'} – {d.get('ip')} ({src})",
            )
            for src, d in self._discovered.items()
        ]
        return self.async_show_form(
            step_id=SOURCE_DISCOVER,
            data_schema=vol.Schema(
                {
                    vol.Required("device"): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=options,
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
        )

    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manuelle Konfiguration per Host/Port, Verifikation via Marstek.GetDevice."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST]
            port = user_input[CONF_PORT]
            client = MarstekApiClient(host, port, timeout=DEFAULT_TIMEOUT)
            try:
                result = await client.async_get_device()
            except MarstekApiError:
                errors["base"] = "cannot_connect"
            else:
                if not result:
                    errors["base"] = "cannot_connect"
                else:
                    return self._create_entry_from_device(
                        {
                            "src": f"{result.get('device', 'Marstek')}-{result.get('ble_mac', '')}",
                            "ip": host,
                            "device": result.get("device"),
                            "ver": result.get("ver"),
                            "ble_mac": result.get("ble_mac"),
                            "wifi_mac": result.get("wifi_mac"),
                            "wifi_name": result.get("wifi_name"),
                        },
                        port=port,
                    )
            finally:
                await client.async_close()
        return self.async_show_form(
            step_id=SOURCE_MANUAL, data_schema=MANUAL_SCHEMA, errors=errors
        )

    def _create_entry_from_device(
        self, device: dict[str, Any], port: int = DEFAULT_PORT
    ) -> ConfigFlowResult:
        """Config Entry aus den Geräteinformationen erstellen."""
        unique_id = device.get("wifi_mac") or device.get("ble_mac") or device["ip"]
        self.async_set_unique_id(str(unique_id))
        self._abort_if_unique_id_configured()
        name = device.get("device") or "Marstek"
        return self.async_create_entry(
            title=device.get("src") or name,
            data={
                CONF_HOST: device["ip"],
                CONF_PORT: port,
                CONF_NAME: name,
                "device": device.get("device"),
                "ver": device.get("ver"),
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> MarstekVenusOptionsFlow:
        """Options Flow zurückgeben."""
        return MarstekVenusOptionsFlow()


class MarstekVenusOptionsFlow(OptionsFlow):
    """Optionen: Aktualisierungsintervall und Antwort-Timeout."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Optionsformular anzeigen bzw. speichern."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        options = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_SCAN_INTERVAL,
                        default=options.get(
                            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                        ),
                    ): vol.All(vol.Coerce(int), vol.Range(min=5, max=3600)),
                    vol.Optional(
                        CONF_TIMEOUT, default=options.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)
                    ): vol.All(vol.Coerce(float), vol.Range(min=1, max=60)),
                }
            ),
        )
