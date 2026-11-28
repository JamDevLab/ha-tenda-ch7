"""Tenda CH7 local integration (no cloud)."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady

from .const import CONF_ENABLE_CAMERA, DEFAULT_ENABLE_CAMERA, PLATFORMS
from .coordinator import TendaCoordinator
from .pytenda.client import AuthError, RpcError, Session
from .pytenda.device import get_device_info

type TendaConfigEntry = ConfigEntry[TendaCoordinator]


def _platforms(entry: TendaConfigEntry) -> list[str]:
    """Platforms to set up; the camera platform only when its option is on.

    This keeps the Home Assistant camera stack unloaded (and untested-against)
    when no stream entity is wanted.
    """
    platforms = list(PLATFORMS)
    if entry.options.get(CONF_ENABLE_CAMERA, DEFAULT_ENABLE_CAMERA):
        platforms.append("camera")
    return platforms


async def async_setup_entry(hass: HomeAssistant, entry: TendaConfigEntry) -> bool:
    session = Session(entry.data[CONF_HOST], entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD])
    try:
        device = await hass.async_add_executor_job(get_device_info, session)
    except AuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except (RpcError, OSError) as err:
        raise ConfigEntryNotReady(str(err)) from err

    coordinator = TendaCoordinator(hass, entry, session, device)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, _platforms(entry))
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: TendaConfigEntry) -> None:
    """Reload when options change, so the camera entity appears/disappears."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: TendaConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, _platforms(entry))
    if unloaded:
        await entry.runtime_data.async_shutdown()
    return unloaded
