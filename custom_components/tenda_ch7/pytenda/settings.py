"""Declarative list of camera settings and read-modify-write helpers.

Every setting points into one config table (`configManager.getConfig:<name>`).
Paths, value ranges and enum values are taken from the camera's own web UI
(firmware V21.5.2.12), not guessed. Writes always send the complete table back.

Why sending the raw table back is safe: the web UI converts `TimeSection` /
`timeSection` schedules into an editor format on read and converts them back
exactly on save, and maps `event` booleans to checkboxes and back. A read ->
write round trip therefore yields the raw table. The UI side rules that do change
data are mirrored here (see `_ui_rules` and `write_setting`).
"""

from __future__ import annotations

import copy

from .client import AuthError, RpcError
from dataclasses import dataclass, field

BOOL, NUMBER, SELECT, LINKAGE = "bool", "number", "select", "linkage"


@dataclass(frozen=True)
class Setting:
    key: str
    config: str
    path: tuple
    kind: str
    minimum: int = 0
    maximum: int = 100
    options: dict = field(default_factory=dict)  # raw value -> label
    category: str = "config"  # "config" entities are hidden from the main card in HA
    # Per-channel configs (e.g. VideoColor) are READ as [{channel, table:{...}}]
    # but must be WRITTEN as the inner dict only; write_root points at that inner
    # sub-tree inside the full table. None means write the whole table back.
    write_root: tuple | None = None


SETTINGS: tuple[Setting, ...] = (
    # Night vision page
    Setting("night_vision_mode", "NightVision", ("Mode",), SELECT,
            options={"Infrared": "Infrared", "Color": "Full color", "Intelligent": "Smart"},
            category="primary"),
    Setting("white_light_brightness", "NightVision", ("WhiteBrightness",), NUMBER),
    Setting("infrared_brightness", "NightVision", ("InfraredBrightness",), NUMBER),
    # Motion detection page (the web UI writes MotionDetectWeb, not MotionDetect)
    Setting("motion_detection", "MotionDetectWeb", ("enable",), BOOL, category="primary"),
    Setting("human_detection", "MotionDetectWeb", ("detectSettings", "humanDetectEnable"), BOOL),
    Setting("vehicle_detection", "MotionDetectWeb", ("detectSettings", "carDetectEnable"), BOOL),
    Setting("motion_sensitivity", "MotionDetectWeb", ("detectSettings", "sensitive"), NUMBER),
    # Sound / light alarm page
    Setting("sound_alarm", "AlertMode", ("AuidoAlert", "Enable"), BOOL),
    Setting("sound_alarm_type", "AlertMode", ("AuidoAlert", "AudioType"), SELECT,
            options={0: "Alarm tone",
                     1: "Area under surveillance, please leave",
                     2: "You have entered the monitoring area",
                     3: "Welcome"}),
    Setting("sound_alarm_repeat", "AlertMode", ("AuidoAlert", "AlertTimes"), NUMBER,
            minimum=1, maximum=5),
    Setting("light_alarm", "AlertMode", ("LightAlert", "Enable"), BOOL),
    # "Sound linkage" / "Light linkage" checkboxes of the motion page
    Setting("sound_alarm_on_detection", "AlertMode", ("AuidoAlert", "AlertType"), LINKAGE,
            category="primary"),
    Setting("light_alarm_on_detection", "AlertMode", ("LightAlert", "AlertType"), LINKAGE,
            category="primary"),
    # Image page (VideoColor is per-channel: read [0]["table"], write that inner dict).
    # Verified writable on a real camera (2026-11-28); sending the list envelope
    # instead of the inner dict makes the camera zero every value.
    Setting("image_brightness", "VideoColor", (0, "table", "Brightness"), NUMBER,
            write_root=(0, "table")),
    Setting("image_contrast", "VideoColor", (0, "table", "Contrast"), NUMBER,
            write_root=(0, "table")),
    Setting("image_saturation", "VideoColor", (0, "table", "Saturation"), NUMBER,
            write_root=(0, "table")),
    Setting("image_sharpness", "VideoColor", (0, "table", "Sharpeness"), NUMBER,
            write_root=(0, "table")),
    # OSD overlays burned into the video stream (VideoWidget is per-channel:
    # read [0], write that inner dict). Verified writable on a real camera.
    Setting("osd_show_name", "VideoWidget", (0, "ChannelTitle", "EncodeBlend"), BOOL,
            write_root=(0,)),
    Setting("osd_show_time", "VideoWidget", (0, "TimeTitle", "EncodeBlend"), BOOL,
            write_root=(0,)),
    # Audio volume lives in Encode (the standalone *Volume tables are ignored).
    # Shown from MainFormat[0]; _ui_rules mirrors the value to every stream format.
    Setting("speaker_volume", "Encode", ("MainFormat", 0, "Audio", "AudioOutputVolume"), NUMBER),
    Setting("mic_volume", "Encode", ("MainFormat", 0, "Audio", "AudioInputVolume"), NUMBER),
    # Time sync on/off.
    Setting("ntp_enable", "NTP", ("Enable",), BOOL),
    # Day / night image, tuned separately (VideoColor NormalOptions / NightOptions).
    Setting("img_day_brightness", "VideoColor", (0, "table", "NormalOptions", "Brightness"),
            NUMBER, write_root=(0, "table")),
    Setting("img_day_contrast", "VideoColor", (0, "table", "NormalOptions", "Contrast"),
            NUMBER, write_root=(0, "table")),
    Setting("img_night_brightness", "VideoColor", (0, "table", "NightOptions", "Brightness"),
            NUMBER, write_root=(0, "table")),
    Setting("img_night_contrast", "VideoColor", (0, "table", "NightOptions", "Contrast"),
            NUMBER, write_root=(0, "table")),
    # Exposure / image sensor options (VideoInOptions is per-channel: write [0]).
    # Only fields verified writable are exposed (Mirror/Flip/day-night delay are ignored).
    Setting("anti_flicker", "VideoInOptions", (0, "AntiFlicker"), SELECT,
            options={0: "Outdoor", 1: "50 Hz", 2: "60 Hz"}, write_root=(0,)),
    Setting("wide_dynamic_range", "VideoInOptions", (0, "WideDynamicRange"), BOOL, write_root=(0,)),
    Setting("glare_inhibition", "VideoInOptions", (0, "GlareInhibition"), BOOL, write_root=(0,)),
    # Main-stream encoding (affects the RTSP main stream).
    Setting("stream_fps", "Encode", ("MainFormat", 0, "Video", "FPS"), NUMBER,
            minimum=1, maximum=25),
    Setting("stream_bitrate", "Encode", ("MainFormat", 0, "Video", "BitRate"), NUMBER,
            minimum=256, maximum=8192),
    # Scheduled auto-reboot.
    Setting("auto_reboot", "AutoMaintain", ("AutoRebootEnable",), BOOL),
    Setting("auto_reboot_hour", "AutoMaintain", ("AutoRebootHour",), NUMBER, minimum=0, maximum=23),
)
# Speaker volume is intentionally missing: the web UI writes it inside the
# complex `Encode` table; the separate `AudioOutputVolume` config was found by
# probing and disagrees with `Encode`, so it is not used until verified.

BY_KEY = {s.key: s for s in SETTINGS}
CONFIG_NAMES = tuple(dict.fromkeys(s.config for s in SETTINGS))


def get_path(table, path):
    node = table
    for part in path:
        node = node[part]
    return node


def set_path(table, path, value):
    node = table
    for part in path[:-1]:
        node = node[part]
    node[path[-1]] = value


def linkage_types(motion_table: dict) -> list[str]:
    """AlertType list the web UI writes when a linkage checkbox is ticked."""
    ds = motion_table.get("detectSettings", {})
    types = []
    if ds.get("humanDetectEnable"):
        types.append("VideoHuman")
    if ds.get("carDetectEnable"):
        types.append("VideoVehicle")
    if not types:
        types.append("VideoMotion")
    return types


def read_value(setting: Setting, tables: dict):
    """Value of a setting from already fetched tables, or None if unavailable."""
    table = tables.get(setting.config)
    if table is None:
        return None
    try:
        raw = get_path(table, setting.path)
    except (KeyError, IndexError, TypeError):
        return None
    if setting.kind == LINKAGE:
        return bool(raw)
    return raw


def validate(setting: Setting, value):
    if setting.kind in (BOOL, LINKAGE):
        if not isinstance(value, bool):
            raise ValueError(f"{setting.key}: expected bool")
        return value
    if setting.kind == NUMBER:
        number = int(value)
        if not setting.minimum <= number <= setting.maximum:
            raise ValueError(f"{setting.key}: {number} outside {setting.minimum}..{setting.maximum}")
        return number
    if setting.kind == SELECT:
        if value not in setting.options:
            raise ValueError(f"{setting.key}: {value!r} not in {list(setting.options)}")
        return value
    raise ValueError(f"unknown kind {setting.kind}")


def apply_value(setting: Setting, table, value, motion_table: dict | None = None):
    """Return a modified deep copy of `table` with the new value set."""
    value = validate(setting, value)
    new = copy.deepcopy(table)
    if setting.kind == LINKAGE:
        if value and motion_table is None:
            raise ValueError("linkage needs the MotionDetectWeb table")
        set_path(new, setting.path, linkage_types(motion_table) if value else [])
    else:
        set_path(new, setting.path, value)
    _ui_rules(setting, new, value)
    return new


VOLUME_FIELDS = {"speaker_volume": "AudioOutputVolume", "mic_volume": "AudioInputVolume"}


def _ui_rules(setting: Setting, table, value) -> None:
    """Side effects the web UI applies when saving the same field."""
    if setting.key == "motion_detection" and value is False:
        table["detectSettings"]["sensitive"] = 0  # MotionDetectWeb formatSetData
    if setting.key == "sound_alarm_type":
        table["AuidoAlert"]["DIYAudioEnable"] = False  # only custom audio sets it True
    if setting.key in VOLUME_FIELDS:
        # One volume value applies to every stream format (Main + Extra).
        field = VOLUME_FIELDS[setting.key]
        for fmt in ("MainFormat", "ExtraFormat"):
            for entry in table.get(fmt, []):
                audio = entry.get("Audio") if isinstance(entry, dict) else None
                if isinstance(audio, dict) and field in audio:
                    audio[field] = value


LINKAGE_KEYS = ("sound_alarm_on_detection", "light_alarm_on_detection")
DETECTION_KEYS = ("human_detection", "vehicle_detection", "motion_detection")


def write_setting(session, key: str, value) -> None:
    """Read-modify-write one setting through a pytenda.client.Session."""
    setting = BY_KEY[key]
    table = session.get_table(setting.config)
    motion = session.get_table("MotionDetectWeb") if setting.kind == LINKAGE else None
    new = apply_value(setting, table, value, motion)
    payload = new if setting.write_root is None else get_path(new, setting.write_root)
    session.set_table(setting.config, payload)
    if key in DETECTION_KEYS:
        # The motion page recomputes active sound/light linkages on every save.
        alert = session.get_table("AlertMode")
        updated = copy.deepcopy(alert)
        for lk in LINKAGE_KEYS:
            path = BY_KEY[lk].path
            if get_path(alert, path):
                set_path(updated, path, linkage_types(new))
        if updated != alert:
            session.set_table("AlertMode", updated)


def read_all(session) -> dict:
    """Fetch every table the settings use. Missing tables map to None."""
    tables = {}
    errors = []
    for name in CONFIG_NAMES:
        try:
            tables[name] = session.get_table(name)
        except AuthError:
            raise  # wrong credentials must surface, never be hidden
        except (RpcError, OSError, ValueError) as err:
            tables[name] = None  # one missing table must not hide the rest
            errors.append(f"{name}: {err}")
    if len(errors) == len(CONFIG_NAMES):
        raise RpcError("camera unreachable or no table readable: " + "; ".join(errors))
    return {s.key: read_value(s, tables) for s in SETTINGS}
