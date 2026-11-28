"""Polling coordinator: one camera session, serialized access."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SCAN_INTERVAL
from .pytenda.client import AuthError, RpcError, Session
from .pytenda.device import DeviceInfo, get_device_info, reboot
from .pytenda.onvif import OnvifClient, OnvifError
from .pytenda.ptz import nudge as ptz_nudge
from .pytenda.settings import read_all, write_setting

_LOGGER = logging.getLogger(__name__)


class TendaCoordinator(DataUpdateCoordinator[dict]):
    """Fetches all settings; every camera call runs in the executor under a lock."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, session: Session,
                 device: DeviceInfo) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN,
                         update_interval=SCAN_INTERVAL)
        self.session = session
        self.device = device
        self._lock = asyncio.Lock()
        # PTZ presets ride ONVIF (RPC2 has no working preset API). Best-effort:
        # if ONVIF is unreachable the rest of the integration still works.
        self.onvif = OnvifClient(session.host, session.username, session.password)
        self._profile_token: str | None = None
        self.presets: list[tuple[str, str]] = []
        # The camera reports no uptime, but it does report its clock.
        self.device_time: datetime | None = None  # naive, camera-local
        self.last_restart: datetime | None = None  # when HA last triggered a reboot

    async def _run(self, func, *args):
        async with self._lock:
            return await self.hass.async_add_executor_job(func, *args)

    async def _async_update_data(self) -> dict:
        try:
            values = await self._run(read_all, self.session)
            self.device = await self._run(get_device_info, self.session)
        except AuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except (RpcError, OSError) as err:
            raise UpdateFailed(str(err)) from err
        values["sd_state"] = self.device.sd_state
        try:
            self.device_time = await self._run(self._fetch_time)
        except (RpcError, OSError):
            pass  # clock is a nice-to-have, never fail the update over it
        try:
            self.presets = await self.hass.async_add_executor_job(self._fetch_presets)
        except (OnvifError, OSError):
            pass  # keep the last known presets on a transient ONVIF hiccup
        return values

    def _fetch_time(self) -> datetime | None:
        answer = self.session.call("global.getCurrentTime")
        text = (answer.get("params") or {}).get("time") if answer.get("result") is True else None
        if not text:
            return self.device_time
        try:
            return datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
        except (ValueError, TypeError):
            return self.device_time

    def _fetch_presets(self) -> list[tuple[str, str]]:
        if self._profile_token is None:
            self._profile_token = self.onvif.get_profile_token()
        if not self._profile_token:
            return self.presets
        return self.onvif.get_presets(self._profile_token)

    def _ensure_profile(self) -> str:
        if self._profile_token is None:
            self._profile_token = self.onvif.get_profile_token()
        if not self._profile_token:
            raise OnvifError("no ONVIF media profile")
        return self._profile_token

    async def async_write(self, key: str, value) -> None:
        try:
            await self._run(write_setting, self.session, key, value)
        except AuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except (RpcError, OSError, ValueError) as err:
            raise HomeAssistantError(f"Could not set {key}: {err}") from err
        await self.async_request_refresh()

    async def async_reboot(self) -> None:
        try:
            await self._run(reboot, self.session)
        except (RpcError, OSError) as err:
            raise HomeAssistantError(f"Reboot failed: {err}") from err
        self.last_restart = dt_util.utcnow()

    async def async_ptz(self, code: str, duration: float, speed: int) -> None:
        try:
            await self._run(ptz_nudge, self.session, code, duration, speed)
        except (RpcError, OSError, ValueError) as err:
            raise HomeAssistantError(f"PTZ {code} failed: {err}") from err

    async def async_goto_preset(self, token: str) -> None:
        try:
            await self.hass.async_add_executor_job(
                lambda: self.onvif.goto_preset(self._ensure_profile(), token))
        except (OnvifError, OSError) as err:
            raise HomeAssistantError(f"Go to preset failed: {err}") from err

    async def async_save_preset(self, name: str | None = None) -> None:
        try:
            await self.hass.async_add_executor_job(
                lambda: self.onvif.set_preset(self._ensure_profile(), name))
        except (OnvifError, OSError) as err:
            raise HomeAssistantError(f"Save preset failed: {err}") from err
        await self.async_request_refresh()

    async def async_remove_preset(self, token: str) -> None:
        try:
            await self.hass.async_add_executor_job(
                lambda: self.onvif.remove_preset(self._ensure_profile(), token))
        except (OnvifError, OSError) as err:
            raise HomeAssistantError(f"Remove preset failed: {err}") from err
        await self.async_request_refresh()

    async def async_shutdown(self) -> None:
        await super().async_shutdown()
        await self._run(self.session.logout)
