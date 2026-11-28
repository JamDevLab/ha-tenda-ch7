"""Enum settings. HA options are strings, the camera may use ints."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_platform
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import TendaEntity, TendaSettingEntity
from .pytenda.settings import SELECT, SETTINGS


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback):
    coordinator = entry.runtime_data
    entities = [TendaSelect(coordinator, s) for s in SETTINGS if s.kind == SELECT]
    entities.append(TendaPresetSelect(coordinator))
    async_add_entities(entities)

    # Service to delete a PTZ preset, targeted at the preset select entity.
    entity_platform.async_get_current_platform().async_register_entity_service(
        "remove_preset", {vol.Required("preset"): str}, "async_remove_preset")


class TendaSelect(TendaSettingEntity, SelectEntity):
    def __init__(self, coordinator, setting) -> None:
        super().__init__(coordinator, setting)
        # option strings are lower-case translation keys, e.g. "infrared" or "0"
        self._to_raw = {str(raw).lower(): raw for raw in setting.options}
        self._attr_options = list(self._to_raw)

    @property
    def current_option(self) -> str | None:
        return None if self.value is None else str(self.value).lower()

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_write(self._key, self._to_raw[option])


class TendaPresetSelect(TendaEntity, SelectEntity):
    """Recall a PTZ preset (ONVIF). Options follow the camera's preset list."""

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "ptz_preset")
        self._selected: str | None = None

    @property
    def options(self) -> list[str]:
        return [name for _token, name in self.coordinator.presets]

    @property
    def current_option(self) -> str | None:
        return self._selected if self._selected in self.options else None

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    async def async_select_option(self, option: str) -> None:
        token = next((t for t, name in self.coordinator.presets if name == option), None)
        if token is None:
            return
        await self.coordinator.async_goto_preset(token)
        self._selected = option
        self.async_write_ha_state()

    async def async_remove_preset(self, preset: str) -> None:
        """Entity service tenda_ch7.remove_preset: delete a preset by name."""
        token = next((t for t, name in self.coordinator.presets if name == preset), preset)
        await self.coordinator.async_remove_preset(token)
