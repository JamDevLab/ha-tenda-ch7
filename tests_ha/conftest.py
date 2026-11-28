"""Home Assistant tests with a fake camera (no network)."""

import copy
from unittest.mock import patch

import pytest

from custom_components.tenda_ch7.pytenda.device import DeviceInfo

DEVICE = DeviceInfo(model="CH7", sw_version="V21.5.2.12", hw_version="V1.0",
                    serial="TESTSERIAL", sd_state=1, sd_total_mb=0, sd_free_mb=0)

TABLES = {
    "NightVision": {"AlertType": ["VideoMotion"], "InfraredBrightness": 100,
                    "Mode": "Infrared", "WhiteBrightness": 100},
    "MotionDetectWeb": {"detectSettings": {"carDetectEnable": True, "humanDetectEnable": True,
                                           "sensitive": 60},
                        "enable": True, "event": {"message": True, "record": True}},
    "AlertMode": {"AuidoAlert": {"AlertTimes": 1, "AlertType": [], "AudioType": 0,
                                 "Enable": True, "TimeSection": []},
                  "LightAlert": {"AlertTimes": 10, "AlertType": [], "Enable": True,
                                 "TimeSection": []}},
    "AudioOutputVolume": {"AudioOutputVolume": [50]},
    "VideoColor": [{"channel": 0, "table": {
        "Brightness": 50, "Contrast": 50, "Saturation": 50, "Sharpeness": 50,
        "NightOptions": {"Brightness": 50, "Contrast": 50, "Saturation": 50, "Sharpeness": 50},
        "NormalOptions": {"Brightness": 50, "Contrast": 50, "Saturation": 50, "Sharpeness": 50}}}],
    "VideoWidget": [{"ChannelTitle": {"EncodeBlend": False, "Name": "cam", "PreviewBlend": True},
                     "TimeTitle": {"EncodeBlend": True, "PreviewBlend": True}}],
    "Encode": {"MainFormat": [{"Audio": {"AudioOutputVolume": 100, "AudioInputVolume": 100},
                               "Video": {"FPS": 20, "BitRate": 3072}, "AudioEnable": True}],
               "ExtraFormat": [{"Audio": {"AudioOutputVolume": 100, "AudioInputVolume": 100},
                                "Video": {"FPS": 20, "BitRate": 1024}, "AudioEnable": True}]},
    "NTP": {"Enable": True, "Address": "pool.ntp.org", "Port": 123},
    "VideoInOptions": [{"AntiFlicker": 0, "WideDynamicRange": 0, "GlareInhibition": 0,
                        "Mirror": False, "Flip": False}],
    "AutoMaintain": {"AutoRebootEnable": False, "AutoRebootHour": 2, "AutoRebootDay": 4,
                     "AutoRebootMinute": 0},
}


class FakeSession:
    instances = []

    def __init__(self, host, username, password, **kwargs):
        self.host = host
        self.username = username
        self.password = password
        self.tables = copy.deepcopy(TABLES)
        self.writes = []
        self.calls = []
        self.rebooted = False
        FakeSession.instances.append(self)

    def get_table(self, name):
        return copy.deepcopy(self.tables[name])

    def set_table(self, name, table):
        self.writes.append((name, table))
        prev = self.tables.get(name)
        # A per-channel config is read as [{channel, table}] but written as the
        # inner dict; the real camera still reads it back as the list, so keep that
        # shape here too (otherwise the next refresh can't parse it).
        if isinstance(prev, list) and prev and isinstance(prev[0], dict) and isinstance(table, dict):
            # VideoColor writes the inner [0]["table"]; VideoWidget writes [0] itself.
            self.tables[name] = [{**prev[0], "table": table}] if "table" in prev[0] else [table]
        else:
            self.tables[name] = table

    def call(self, method, params=None, name=None, allow_write=False):
        self.calls.append((method, params))
        if method == "magicBox.reboot":
            self.rebooted = True
        if method == "global.getCurrentTime":
            return {"result": True, "params": {"time": "2026-11-28 20:00:00"}}
        return {"result": True}

    def logout(self):
        pass


class FakeOnvif:
    """Stand-in for OnvifClient so tests never touch the network."""

    instances: list = []

    def __init__(self, host, user, password, **kwargs):
        self.presets = [("1", "Mitte"), ("2", "Links")]
        self.saved: list = []
        self.removed: list = []
        self.gotos: list = []
        FakeOnvif.instances.append(self)

    def get_profile_token(self):
        return "PT"

    def get_presets(self, profile_token):
        return list(self.presets)

    def goto_preset(self, profile_token, token):
        self.gotos.append(token)

    def set_preset(self, profile_token, name=None):
        token = str(len(self.presets) + 1)
        self.presets.append((token, name or token))
        self.saved.append(name)
        return token

    def remove_preset(self, profile_token, token):
        self.presets = [p for p in self.presets if p[0] != token]
        self.removed.append(token)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def fake_camera():
    FakeSession.instances = []
    FakeOnvif.instances = []
    with patch("custom_components.tenda_ch7.Session", FakeSession), \
         patch("custom_components.tenda_ch7.get_device_info", return_value=DEVICE), \
         patch("custom_components.tenda_ch7.coordinator.get_device_info", return_value=DEVICE), \
         patch("custom_components.tenda_ch7.coordinator.OnvifClient", FakeOnvif):
        yield FakeSession
