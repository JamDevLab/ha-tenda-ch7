"""Shared entity base."""

from __future__ import annotations

from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import TendaCoordinator
from .pytenda.settings import Setting


def build_device_info(coordinator: TendaCoordinator) -> DeviceInfo:
    """One device entry shared by every entity of a camera."""
    entry = coordinator.config_entry
    dev = coordinator.device
    return DeviceInfo(
        identifiers={(DOMAIN, entry.unique_id)},
        name=entry.title,
        manufacturer="Tenda",
        model=dev.model,
        sw_version=dev.sw_version,
        hw_version=dev.hw_version,
        serial_number=dev.serial,
        configuration_url=f"https://{coordinator.session.host}",
    )


class TendaEntity(CoordinatorEntity[TendaCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: TendaCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._key = key
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = build_device_info(coordinator)

    @property
    def value(self):
        return (self.coordinator.data or {}).get(self._key)

    @property
    def available(self) -> bool:
        return super().available and self.value is not None


class TendaSettingEntity(TendaEntity):
    def __init__(self, coordinator: TendaCoordinator, setting: Setting) -> None:
        super().__init__(coordinator, setting.key)
        self.setting = setting
        if setting.category != "primary":
            self._attr_entity_category = EntityCategory.CONFIG
