"""Constants for the Philips HomeRun 2000 integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "philips_homerun"
MANUFACTURER: Final = "Philips"
MODEL: Final = "HomeRun 2000 (XU2000)"

CONF_DEVICE_ID: Final = "device_id"
CONF_LOCAL_KEY: Final = "local_key"
CONF_HOST: Final = "host"
CONF_VERSION: Final = "version"
CONF_ROOMS: Final = "rooms"
CONF_ROOM_TEMPLATES: Final = "room_templates"
CONF_CLIENT_ID: Final = "cloud_client_id"
CONF_CLIENT_SECRET: Final = "cloud_client_secret"
CONF_REGION: Final = "cloud_region"

DEFAULT_VERSION: Final = 3.5
DEFAULT_PORT: Final = 6668
DEFAULT_REGION: Final = "eu"

REGIONS: Final = {
    "eu": "https://openapi.tuyaeu.com",
    "us": "https://openapi.tuyaus.com",
    "cn": "https://openapi.tuyacn.com",
    "in": "https://openapi.tuyain.com",
}

UPDATE_INTERVAL: Final = 15
CAPTURE_TIMEOUT: Final = 300

# ── Data points (z profilu tuya_local, produkt pwsggeyanmt3c41o) ──
DP_ACTIVATE: Final = 1
DP_PAUSE: Final = 2
DP_CHARGE: Final = 3
DP_COMMAND: Final = 4
DP_STATUS: Final = 5
DP_CLEAN_TIME: Final = 6
DP_CLEAN_AREA: Final = 7
DP_BATTERY: Final = 8
DP_FAN_SPEED: Final = 9
DP_WATER: Final = 10
DP_LOCATE: Final = 11
DP_PATH_DATA: Final = 14
DP_COMMAND_TRANS: Final = 15
DP_FETCH_REQUEST: Final = 16
DP_FAULT: Final = 28
DP_TOTAL_AREA: Final = 29
DP_TOTAL_COUNT: Final = 30
DP_TOTAL_TIME: Final = 31
DP_SIDE_BRUSH: Final = 17
DP_ROLL_BRUSH: Final = 19
DP_FILTER: Final = 21
DP_DUST_CLOTH: Final = 23
DP_CUSTOM_ROOM: Final = 39
DP_MOP_INSTALLED: Final = 40
DP_CLEANING_MODE: Final = 41

MODE_SMART: Final = "smart"
MODE_SELECT_ROOM: Final = "selectroom"
MODE_CHARGE_GO: Final = "chargego"

# DP hodnoty, které znamenají „právě uklízí"
STATUS_CLEANING: Final = ("smart", "cleaning", "zone_clean", "part_clean", "select_room", "goto_pos")
STATUS_PAUSED: Final = ("paused", "sleep", "standby")
STATUS_RETURNING: Final = ("goto_charge",)
STATUS_DOCKED: Final = ("charging", "charge_done")

FAN_SPEEDS: Final = {"low": "gentle", "medium": "normal", "high": "strong"}
FAN_SPEEDS_REVERSE: Final = {v: k for k, v in FAN_SPEEDS.items()}

# Hodnoty DP 5, které integrace zná — používají se jako options senzoru stavu.
STATUS_VALUES: Final = (
    "standby",
    "smart",
    "cleaning",
    "select_room",
    "zone_clean",
    "part_clean",
    "paused",
    "goto_pos",
    "pos_arrived",
    "pos_unarrive",
    "goto_charge",
    "charging",
    "charge_done",
    "sleep",
)
