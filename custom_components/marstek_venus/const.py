"""Konstanten für die Marstek Venus Integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "marstek_venus"
MANUFACTURER: Final = "Marstek"

DEFAULT_PORT: Final = 30000
DEFAULT_TIMEOUT: Final = 5.0
DEFAULT_SCAN_INTERVAL: Final = 30

CONF_TIMEOUT: Final = "timeout"

MODE_AUTO: Final = "Auto"
MODE_AI: Final = "AI"
MODE_MANUAL: Final = "Manual"
MODE_PASSIVE: Final = "Passive"
MODE_UPS: Final = "UPS"

MODES: Final = [MODE_AUTO, MODE_AI, MODE_MANUAL, MODE_PASSIVE, MODE_UPS]

MODE_CONFIG_KEY: Final = {
    MODE_AUTO: "auto_cfg",
    MODE_AI: "ai_cfg",
    MODE_UPS: "ups_cfg",
}

MIN_POWER: Final = -2500
MAX_POWER: Final = 2500
MIN_DOD: Final = 30
MAX_DOD: Final = 88

SERVICE_SET_PASSIVE_MODE: Final = "set_passive_mode"
SERVICE_SET_MANUAL_SCHEDULE: Final = "set_manual_schedule"
