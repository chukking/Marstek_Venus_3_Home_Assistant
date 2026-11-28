"""Number-Entitäten: Passiv-Leistung/-Dauer und DOD (Doku 3.6.2 / 3.8.1)."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfPower, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import MarstekApiError
from .const import (
    DOMAIN,
    MAX_DOD,
    MAX_POWER,
    MIN_DOD,
    MIN_POWER,
    MODE_PASSIVE,
)
from .coordinator import MarstekDataUpdateCoordinator
from .entity import MarstekEntity
from .select import _normalize_mode

NUMBERS: tuple[NumberEntityDescription, ...] = (
    NumberEntityDescription(
        key="passive_power",
        translation_key="passive_power",
        device_class=NumberDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        native_min_value=MIN_POWER,
        native_max_value=MAX_POWER,
        native_step=1,
        mode=NumberMode.SLIDER,
    ),
    NumberEntityDescription(
        key="passive_duration",
        translation_key="passive_duration",
        icon="mdi:timer-outline",
        native_unit_of_measurement=UnitOfTime.SECONDS,
        native_min_value=0,
        native_max_value=86400,
        native_step=30,
        mode=NumberMode.BOX,
    ),
    NumberEntityDescription(
        key="dod",
        translation_key="dod",
        icon="mdi:battery-heart-variant",
        native_unit_of_measurement=PERCENTAGE,
        native_min_value=MIN_DOD,
        native_max_value=MAX_DOD,
        native_step=1,
        mode=NumberMode.BOX,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Number-Entitäten anlegen."""
    coordinator: MarstekDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id].coordinator
    async_add_entities(
        MarstekNumber(coordinator, entry, description) for description in NUMBERS
    )


class MarstekNumber(MarstekEntity, NumberEntity):
    """Number-Entität für Passiv-Parameter und DOD."""

    entity_description: NumberEntityDescription

    def __init__(
        self,
        coordinator: MarstekDataUpdateCoordinator,
        entry: ConfigEntry,
        description: NumberEntityDescription,
    ) -> None:
        """Initialisieren."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.unique_id}_{description.key}"

    @property
    def native_value(self) -> float | None:
        """Aktuellen Wert liefern (DOD hat laut Doku keinen Getter)."""
        runtime = self.hass.data[DOMAIN][self.coordinator.config_entry.entry_id]
        if self.entity_description.key == "passive_power":
            return runtime.passive_power
        if self.entity_description.key == "passive_duration":
            return float(runtime.passive_duration)
        return None

    async def async_set_native_value(self, value: float) -> None:
        """Wert setzen und bei aktivem Passive-Modus sofort anwenden."""
        runtime = self.hass.data[DOMAIN][self.coordinator.config_entry.entry_id]
        key = self.entity_description.key
        if key == "passive_power":
            runtime.passive_power = value
        elif key == "passive_duration":
            runtime.passive_duration = int(value)
        elif key == "dod":
            try:
                ok = await runtime.api.async_set_dod(int(value))
            except MarstekApiError as err:
                raise HomeAssistantError(f"DOD.SET fehlgeschlagen: {err}") from err
            if not ok:
                raise HomeAssistantError(
                    "Das Gerät hat DOD.SET abgelehnt (set_result=false)"
                )
            await self.coordinator.async_request_refresh()
            return
        if _normalize_mode(self.coordinator.data["es_mode"].get("mode")) == MODE_PASSIVE:
            try:
                ok = await runtime.api.async_set_mode(
                    {
                        "mode": MODE_PASSIVE,
                        "passive_cfg": {
                            "power": runtime.passive_power,
                            "cd_time": runtime.passive_duration,
                        },
                    }
                )
            except MarstekApiError as err:
                raise HomeAssistantError(
                    f"ES.SetMode fehlgeschlagen: {err}"
                ) from err
            if not ok:
                raise HomeAssistantError(
                    "Das Gerät hat die Modus-Änderung abgelehnt (set_result=false)"
                )
        await self.coordinator.async_request_refresh()
