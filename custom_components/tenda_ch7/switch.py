"""On/off settings."""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import TendaSettingEntity
from .pytenda.settings import BOOL, LINKAGE, SETTINGS


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback):
    coordinator = entry.runtime_data
    async_add_entities(TendaSwitch(coordinator, s) for s in SETTINGS if s.kind in (BOOL, LINKAGE))


class TendaSwitch(TendaSettingEntity, SwitchEntity):
    @property
    def is_on(self) -> bool | None:
        return self.value

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_write(self._key, True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_write(self._key, False)
