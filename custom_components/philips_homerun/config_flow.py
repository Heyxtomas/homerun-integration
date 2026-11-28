"""Config, reauth, reconfigure a options flow pro Philips HomeRun 2000."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

import tinytuya
import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback

from .const import (
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_DEVICE_ID,
    CONF_HOST,
    CONF_LOCAL_KEY,
    CONF_REGION,
    CONF_ROOMS,
    CONF_VERSION,
    DEFAULT_REGION,
    DEFAULT_VERSION,
    DOMAIN,
    REGIONS,
)

_LOGGER = logging.getLogger(__name__)

STEP_USER = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_DEVICE_ID): str,
        vol.Required(CONF_LOCAL_KEY): str,
        vol.Optional(CONF_VERSION, default=DEFAULT_VERSION): vol.Coerce(float),
    }
)

STEP_OPTIONS = vol.Schema(
    {
        vol.Optional(CONF_ROOMS, default=""): str,
        vol.Optional(CONF_CLIENT_ID, default=""): str,
        vol.Optional(CONF_CLIENT_SECRET, default=""): str,
        vol.Optional(CONF_REGION, default=DEFAULT_REGION): vol.In(list(REGIONS)),
    }
)


def parse_rooms(text: str) -> dict[str, str]:
    """``0=Obývák, 1=Kuchyně`` → ``{"0": "Obývák", "1": "Kuchyně"}``."""
    rooms: dict[str, str] = {}
    for chunk in re.split(r"[,;\n]+", text or ""):
        if "=" not in chunk:
            continue
        key, _, value = chunk.partition("=")
        key, value = key.strip(), value.strip()
        if key.isdigit() and value:
            rooms[key] = value
    return rooms


def format_rooms(rooms: dict[str, str]) -> str:
    """Opak ``parse_rooms`` — seřazené podle čísla místnosti."""
    return ", ".join(
        f"{key}={value}"
        for key, value in sorted(rooms.items(), key=lambda item: int(item[0]))
    )


class HomerunConfigFlow(ConfigFlow, domain=DOMAIN):
    """Průvodce přidáním robota."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Zadání IP, device ID a local key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_DEVICE_ID])
            self._abort_if_unique_id_configured()
            errors = await self._async_validate(user_input)
            if not errors:
                return self.async_create_entry(
                    title=f"HomeRun {user_input[CONF_HOST]}", data=user_input
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER, user_input or {}
            ),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Robot přestal přijímat local key — vyžádá nový."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Znovu ověří spojení s novým klíčem."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, **user_input}
            errors = await self._async_validate(data)
            if not errors:
                self.hass.config_entries.async_update_entry(entry, data=data)
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason="reauth_successful")
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER, {**entry.data, **(user_input or {})}
            ),
            errors=errors,
            description_placeholders={"host": entry.data.get(CONF_HOST, "")},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Změna IP adresy, klíče nebo verze protokolu (např. po výměně routeru)."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(
                user_input[CONF_DEVICE_ID], raise_on_progress=False
            )
            self._abort_if_unique_id_mismatch()
            errors = await self._async_validate(user_input)
            if not errors:
                self.hass.config_entries.async_update_entry(entry, data=user_input)
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason="reconfigure_successful")
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER, {**entry.data, **(user_input or {})}
            ),
            errors=errors,
        )

    async def _async_validate(self, data: dict[str, Any]) -> dict[str, str]:
        """Zkusí se k robotovi připojit; vrací chyby pro formulář."""
        try:
            await self._async_probe(data)
        except (asyncio.TimeoutError, TimeoutError):
            return {"base": "timeout"}
        except Exception as err:  # noqa: BLE001 — tinytuya hází kde co
            _LOGGER.debug("Ověření spojení selhalo: %s", err)
            return {"base": "cannot_connect"}
        return {}

    async def _async_probe(self, data: dict[str, Any]) -> None:
        """Přečte stav robota — tím ověří IP, klíč i verzi protokolu."""

        def _probe() -> None:
            device = tinytuya.OutletDevice(
                data[CONF_DEVICE_ID], data[CONF_HOST], data[CONF_LOCAL_KEY]
            )
            device.set_version(float(data.get(CONF_VERSION, DEFAULT_VERSION)))
            device.set_socketTimeout(5)
            device.set_socketPersistent(False)
            result = device.status()
            if not isinstance(result, dict) or "dps" not in result:
                raise RuntimeError(f"Robot neodpověděl: {result}")

        await asyncio.wait_for(self.hass.async_add_executor_job(_probe), timeout=20)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Options flow pro místnosti a cloudové klíče."""
        return HomerunOptionsFlow()


class HomerunOptionsFlow(OptionsFlow):
    """Místnosti a volitelné cloudové klíče pro mapu."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Formulář nastavení."""
        errors: dict[str, str] = {}
        if user_input is not None:
            rooms = parse_rooms(user_input[CONF_ROOMS])
            if user_input[CONF_ROOMS].strip() and not rooms:
                errors["base"] = "invalid_rooms"
            else:
                options = dict(self.config_entry.options)
                options[CONF_ROOMS] = rooms
                options[CONF_CLIENT_ID] = user_input[CONF_CLIENT_ID].strip()
                options[CONF_CLIENT_SECRET] = user_input[CONF_CLIENT_SECRET].strip()
                options[CONF_REGION] = user_input[CONF_REGION]
                return self.async_create_entry(title="", data=options)

        current = self.config_entry.options
        suggested = {
            CONF_ROOMS: format_rooms(current.get(CONF_ROOMS, {})),
            CONF_CLIENT_ID: current.get(CONF_CLIENT_ID, ""),
            CONF_CLIENT_SECRET: current.get(CONF_CLIENT_SECRET, ""),
            CONF_REGION: current.get(CONF_REGION, DEFAULT_REGION),
        }
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(STEP_OPTIONS, suggested),
            errors=errors,
        )
