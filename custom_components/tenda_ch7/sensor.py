"""Diagnostic sensors: SD card, device clock, last restart."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.sensor import (SensorDeviceClass, SensorEntity,
                                             SensorStateClass)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfInformation
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .entity import TendaEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback):
    c = entry.runtime_data
    async_add_entities([
        TendaSdStatusSensor(c, "sd_status"),
        TendaSdSpaceSensor(c, "sd_total", "sd_total_mb"),
        TendaSdSpaceSensor(c, "sd_free", "sd_free_mb"),
        TendaSdUsageSensor(c, "sd_usage"),
        TendaDeviceTimeSensor(c, "device_time"),
        TendaLastRestartSensor(c, "last_restart"),
    ])


class _DiagSensor(TendaEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success


class TendaSdStatusSensor(_DiagSensor):
    """SD card status, derived from the reported capacity (codes are opaque)."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["ok", "no_card", "unknown"]

    @property
    def native_value(self) -> str:
        total = self.coordinator.device.sd_total_mb
        if total is None:
            return "unknown"
        return "ok" if total > 0 else "no_card"


class TendaSdSpaceSensor(_DiagSensor):
    _attr_device_class = SensorDeviceClass.DATA_SIZE
    _attr_native_unit_of_measurement = UnitOfInformation.MEGABYTES
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, key: str, attr: str) -> None:
        super().__init__(coordinator, key)
        self._attr = attr

    @property
    def native_value(self):
        return getattr(self.coordinator.device, self._attr)


class TendaSdUsageSensor(_DiagSensor):
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        dev = self.coordinator.device
        total, free = dev.sd_total_mb, dev.sd_free_mb
        if not total or free is None:
            return None
        return round((total - free) / total * 100, 1)


class TendaDeviceTimeSensor(_DiagSensor):
    """The camera's own clock (assumed to be in Home Assistant's time zone)."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        naive = self.coordinator.device_time
        if naive is None:
            return None
        return naive.replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)


class TendaLastRestartSensor(_DiagSensor):
    """When Home Assistant last triggered a reboot (the camera reports no uptime)."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.last_restart
