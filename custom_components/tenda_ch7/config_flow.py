"""Config flow: host + credentials, validated with one login."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (ConfigEntry, ConfigFlow, ConfigFlowResult,
                                          OptionsFlow, OptionsFlowWithReload)
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback

from .const import (CONF_ENABLE_CAMERA, CONF_SUBSTREAM, DEFAULT_ENABLE_CAMERA,
                    DEFAULT_SUBSTREAM, DOMAIN)
from .pytenda.client import AuthError, RpcError, Session
from .pytenda.device import get_device_info

USER_SCHEMA = vol.Schema({
    vol.Optional(CONF_NAME): str,
    vol.Required(CONF_HOST): str,
    vol.Required(CONF_USERNAME, default="admin"): str,
    vol.Required(CONF_PASSWORD): str,
    vol.Required(CONF_ENABLE_CAMERA, default=DEFAULT_ENABLE_CAMERA): bool,
    vol.Required(CONF_SUBSTREAM, default=DEFAULT_SUBSTREAM):
        vol.In({"main": "Main stream", "sub": "Sub stream"}),
})


def _probe(host: str, username: str, password: str):
    session = Session(host, username, password)
    try:
        return get_device_info(session)
    finally:
        session.logout()


class TendaConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return TendaOptionsFlow()

    async def _validate(self, data: dict) -> tuple[Any, dict]:
        errors: dict[str, str] = {}
        info = None
        try:
            info = await self.hass.async_add_executor_job(
                _probe, data[CONF_HOST], data[CONF_USERNAME], data[CONF_PASSWORD])
        except AuthError:
            errors["base"] = "invalid_auth"
        except (RpcError, OSError):
            errors["base"] = "cannot_connect"
        return info, errors

    async def async_step_user(self, user_input: dict | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            info, errors = await self._validate(user_input)
            if not errors:
                await self.async_set_unique_id(info.serial or user_input[CONF_HOST])
                self._abort_if_unique_id_configured(updates={CONF_HOST: user_input[CONF_HOST]})
                data = {k: user_input[k] for k in (CONF_HOST, CONF_USERNAME, CONF_PASSWORD)}
                options = {CONF_ENABLE_CAMERA: user_input[CONF_ENABLE_CAMERA],
                           CONF_SUBSTREAM: user_input[CONF_SUBSTREAM]}
                name = (user_input.get(CONF_NAME) or "").strip()
                title = name or f"Tenda {info.model} ({user_input[CONF_HOST]})"
                return self.async_create_entry(title=title, data=data, options=options)
        return self.async_show_form(step_id="user",
                                    data_schema=self.add_suggested_values_to_schema(
                                        USER_SCHEMA, user_input),
                                    errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict | None = None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, CONF_PASSWORD: user_input[CONF_PASSWORD]}
            _, errors = await self._validate(data)
            if not errors:
                return self.async_update_reload_and_abort(entry, data=data)
        return self.async_show_form(step_id="reauth_confirm",
                                    data_schema=vol.Schema({vol.Required(CONF_PASSWORD): str}),
                                    errors=errors)


class TendaOptionsFlow(OptionsFlowWithReload):
    """Options: enable the optional RTSP camera entity and pick the stream.

    Saving reloads the entry, so the camera entity appears/disappears.
    """

    async def async_step_init(self, user_input: dict | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        opts = self.config_entry.options
        schema = vol.Schema({
            vol.Required(CONF_ENABLE_CAMERA,
                         default=opts.get(CONF_ENABLE_CAMERA, DEFAULT_ENABLE_CAMERA)): bool,
            vol.Required(CONF_SUBSTREAM,
                         default=opts.get(CONF_SUBSTREAM, DEFAULT_SUBSTREAM)):
                vol.In({"main": "Main stream", "sub": "Sub stream"}),
        })
        return self.async_show_form(step_id="init", data_schema=schema)
