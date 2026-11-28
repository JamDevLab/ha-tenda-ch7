"""Downloadable diagnostics for a config entry (credentials redacted)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from . import TendaConfigEntry

TO_REDACT = {CONF_USERNAME, CONF_PASSWORD, "machineSN", "serial", "uuid"}


async def async_get_config_entry_diagnostics(
        hass: HomeAssistant, entry: TendaConfigEntry) -> dict[str, Any]:
    coordinator = entry.runtime_data
    device = coordinator.device
    return async_redact_data(
        {
            "entry": {"data": dict(entry.data), "options": dict(entry.options)},
            "device": {
                "model": device.model,
                "sw_version": device.sw_version,
                "hw_version": device.hw_version,
                "serial": device.serial,
                "sd_state": device.sd_state,
                "sd_total_mb": device.sd_total_mb,
                "sd_free_mb": device.sd_free_mb,
            },
            "device_time": coordinator.device_time.isoformat() if coordinator.device_time else None,
            "last_restart": (coordinator.last_restart.isoformat()
                             if coordinator.last_restart else None),
            "presets": coordinator.presets,
            "values": coordinator.data,
        },
        TO_REDACT,
    )
