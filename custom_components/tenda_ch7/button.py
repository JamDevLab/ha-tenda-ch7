"""Reboot button and PTZ direction buttons."""

from __future__ import annotations

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import PTZ_SPEED, PTZ_STEP_SECONDS
from .entity import TendaEntity
from .pytenda.ptz import CODES

# PTZ direction code -> entity translation key
PTZ_KEYS = {"Up": "ptz_up", "Down": "ptz_down", "Left": "ptz_left", "Right": "ptz_right"}


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback):
    coordinator = entry.runtime_data
    entities = [TendaRebootButton(coordinator, "reboot"), TendaSavePresetButton(coordinator)]
    entities += [TendaPtzButton(coordinator, code) for code in CODES]
    async_add_entities(entities)


class TendaRebootButton(TendaEntity, ButtonEntity):
    _attr_device_class = ButtonDeviceClass.RESTART
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = None  # device class supplies the name

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    async def async_press(self) -> None:
        await self.coordinator.async_reboot()


class TendaPtzButton(TendaEntity, ButtonEntity):
    """One press nudges the camera a step in one direction."""

    def __init__(self, coordinator, code: str) -> None:
        super().__init__(coordinator, PTZ_KEYS[code])
        self._code = code

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    async def async_press(self) -> None:
        await self.coordinator.async_ptz(self._code, PTZ_STEP_SECONDS, PTZ_SPEED)


class TendaSavePresetButton(TendaEntity, ButtonEntity):
    """Save the camera's current position as a new PTZ preset (ONVIF)."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "save_preset")

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    async def async_press(self) -> None:
        await self.coordinator.async_save_preset()
