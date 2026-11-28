"""Constants for the Tenda CH7 integration."""

from datetime import timedelta

DOMAIN = "tenda_ch7"
SCAN_INTERVAL = timedelta(seconds=30)
PLATFORMS = ["switch", "select", "number", "sensor", "binary_sensor", "button"]

# Options (set via the integration's options flow)
CONF_ENABLE_CAMERA = "enable_camera"
CONF_SUBSTREAM = "substream"
DEFAULT_ENABLE_CAMERA = False
DEFAULT_SUBSTREAM = "main"
SUBSTREAMS = {"main": 0, "sub": 1}

# PTZ: one button press nudges this long at this speed (1..8).
PTZ_STEP_SECONDS = 0.3
PTZ_SPEED = 4
