"""Numeric settings (brightness, sensitivity, volume, repeat count)."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import TendaSettingEntity
from .pytenda.settings import NUMBER, SETTINGS


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback):
    coordinator = entry.runtime_data
    async_add_entities(TendaNumber(coordinator, s) for s in SETTINGS if s.kind == NUMBER)


class TendaNumber(TendaSettingEntity, NumberEntity):
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator, setting) -> None:
        super().__init__(coordinator, setting)
        self._attr_native_min_value = setting.minimum
        self._attr_native_max_value = setting.maximum
        if setting.maximum == 100 and setting.minimum == 0:
            self._attr_native_unit_of_measurement = "%"

    @property
    def native_value(self) -> float | None:
        return self.value

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_write(self._key, int(value))
