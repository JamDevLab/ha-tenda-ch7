"""Clock-drift health sensor: camera time vs Home Assistant time."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (BinarySensorDeviceClass,
                                                    BinarySensorEntity)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .entity import TendaEntity

# Tolerated difference between the camera clock and HA before flagging a problem.
DRIFT_THRESHOLD_SECONDS = 120


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback):
    async_add_entities([TendaClockDriftSensor(entry.runtime_data, "clock_drift")])


class TendaClockDriftSensor(TendaEntity, BinarySensorEntity):
    """On when the camera clock differs from HA by more than the threshold.

    Assumes the camera is configured for Home Assistant's time zone. Useful to
    spot a stopped clock or NTP that is not working.
    """

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and self.coordinator.device_time is not None

    @property
    def is_on(self) -> bool | None:
        camera = self.coordinator.device_time
        if camera is None:
            return None
        ha_local = dt_util.now().replace(tzinfo=None)
        return abs((camera - ha_local).total_seconds()) > DRIFT_THRESHOLD_SECONDS
