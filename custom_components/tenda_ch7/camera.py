"""Optional RTSP camera entity.

Off by default: many setups already pull the camera's RTSP stream through an NVR
(e.g. Synology Surveillance Station), and the camera has few connection slots, so a
second consumer can cause trouble. Enable it in the integration's options.
"""

from __future__ import annotations

from homeassistant.components.camera import Camera, CameraEntityFeature
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (CONF_ENABLE_CAMERA, CONF_SUBSTREAM, DEFAULT_ENABLE_CAMERA,
                    DEFAULT_SUBSTREAM, SUBSTREAMS)
from .coordinator import TendaCoordinator
from .entity import build_device_info
from .stream import rtsp_url


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback):
    if not entry.options.get(CONF_ENABLE_CAMERA, DEFAULT_ENABLE_CAMERA):
        return
    coordinator = entry.runtime_data
    substream = entry.options.get(CONF_SUBSTREAM, DEFAULT_SUBSTREAM)
    async_add_entities([TendaCamera(coordinator, substream)])


class TendaCamera(CoordinatorEntity[TendaCoordinator], Camera):
    """Live view via the camera's RTSP stream (H.264 + G.711 audio)."""

    _attr_has_entity_name = True
    _attr_translation_key = "stream"
    _attr_supported_features = CameraEntityFeature.STREAM

    def __init__(self, coordinator: TendaCoordinator, substream: str) -> None:
        CoordinatorEntity.__init__(self, coordinator)
        Camera.__init__(self)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.unique_id}_camera"
        self._attr_device_info = build_device_info(coordinator)
        self._url = rtsp_url(
            entry.data[CONF_HOST], entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD],
            SUBSTREAMS.get(substream, 0))

    async def stream_source(self) -> str:
        return self._url
