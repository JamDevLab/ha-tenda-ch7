import copy
import unittest

from pytenda.client import AuthError, RpcError, Session
from pytenda.settings import (BY_KEY, SETTINGS, apply_value, linkage_types, read_all,
                              read_value, write_setting)

# Shapes copied from a real camera (values anonymised where irrelevant).
TABLES = {
    "NightVision": {"AlertType": ["VideoMotion", "VideoHuman", "VideoVehicle"],
                    "InfraredBrightness": 100, "Mode": "Infrared", "WhiteBrightness": 100},
    "MotionDetectWeb": {"detectSettings": {"carDetectEnable": True, "humanDetectEnable": True,
                                           "sensitive": 60, "region": [[1, 1], [1, 1]]},
                        "enable": True,
                        "event": {"humanDetect": False, "message": True, "record": True}},
    "AlertMode": {"AuidoAlert": {"AlertTimes": 1, "AlertType": [], "AudioType": 0,
                                 "DIYAudioEnable": False, "DIYability": False, "Enable": True,
                                 "TimeSection": [["1 00:00:00-24:00:00"]]},
                  "LightAlert": {"AlertTimes": 10, "AlertType": [], "Enable": True,
                                 "TimeSection": [["1 00:00:00-24:00:00"]]}},
    # Per-channel config: read as [{channel, table}], written as the inner dict.
    "VideoColor": [{"channel": 0, "table": {
        "Brightness": 50, "Contrast": 50, "Saturation": 50, "Sharpeness": 50,
        "NightOptions": {"Brightness": 50, "Contrast": 50, "Saturation": 50, "Sharpeness": 50},
        "NormalOptions": {"Brightness": 50, "Contrast": 50, "Saturation": 50, "Sharpeness": 50}}}],
    "VideoWidget": [{"ChannelTitle": {"EncodeBlend": False, "Name": "cam"},
                     "TimeTitle": {"EncodeBlend": True}}],
    "Encode": {"MainFormat": [{"Audio": {"AudioOutputVolume": 100, "AudioInputVolume": 100},
                               "Video": {"FPS": 20, "BitRate": 3072}},
                              {"Audio": {"AudioOutputVolume": 100, "AudioInputVolume": 100},
                               "Video": {"FPS": 20, "BitRate": 3072}}],
               "ExtraFormat": [{"Audio": {"AudioOutputVolume": 100, "AudioInputVolume": 100},
                                "Video": {"FPS": 20, "BitRate": 1024}}]},
    "NTP": {"Enable": True, "Address": "pool.ntp.org"},
    "VideoInOptions": [{"AntiFlicker": 0, "WideDynamicRange": 0, "GlareInhibition": 0,
                        "Mirror": False, "Flip": False}],
    "AutoMaintain": {"AutoRebootEnable": False, "AutoRebootHour": 2, "AutoRebootDay": 4},
}


class FakeSession:
    def __init__(self, tables):
        self.tables = copy.deepcopy(tables)
        self.writes = []

    def get_table(self, name):
        if name not in self.tables:
            raise RpcError("missing")
        return copy.deepcopy(self.tables[name])

    def set_table(self, name, table):
        self.writes.append(name)
        self.tables[name] = table


class ReadTest(unittest.TestCase):
    def test_read_all_values(self):
        values = read_all(FakeSession(TABLES))
        self.assertEqual(values["night_vision_mode"], "Infrared")
        self.assertEqual(values["motion_sensitivity"], 60)
        self.assertIs(values["sound_alarm_on_detection"], False)
        self.assertEqual(values["image_brightness"], 50)  # read from [0]["table"]
        self.assertEqual(values["img_night_brightness"], 50)  # NightOptions
        self.assertEqual(values["anti_flicker"], 0)  # VideoInOptions per-channel
        self.assertEqual(values["stream_fps"], 20)  # Encode MainFormat[0].Video
        self.assertIs(values["auto_reboot"], False)
        self.assertEqual(set(values), {s.key for s in SETTINGS})

    def test_missing_table_gives_none(self):
        tables = dict(TABLES)
        del tables["NightVision"]
        values = read_all(FakeSession(tables))
        self.assertIsNone(values["night_vision_mode"])
        self.assertEqual(values["motion_sensitivity"], 60)

    def test_all_tables_failing_raises(self):
        with self.assertRaises(RpcError):
            read_all(FakeSession({}))

    def test_auth_error_is_not_swallowed(self):
        class AuthFail(FakeSession):
            def get_table(self, name):
                raise AuthError("bad password")
        with self.assertRaises(AuthError):
            read_all(AuthFail(TABLES))

    def test_bad_path_gives_none(self):
        self.assertIsNone(read_value(BY_KEY["night_vision_mode"], {"NightVision": {}}))


class WriteTest(unittest.TestCase):
    def test_write_keeps_rest_of_table(self):
        s = FakeSession(TABLES)
        write_setting(s, "night_vision_mode", "Color")
        self.assertEqual(s.tables["NightVision"]["Mode"], "Color")
        self.assertEqual(s.tables["NightVision"]["AlertType"], TABLES["NightVision"]["AlertType"])
        self.assertEqual(s.writes, ["NightVision"])

    def test_per_channel_write_sends_inner_dict(self):
        # VideoColor must be written as the inner dict, not the [{channel,table}] list,
        # or the camera zeros every value.
        s = FakeSession(TABLES)
        write_setting(s, "image_brightness", 40)
        payload = s.tables["VideoColor"]
        self.assertIsInstance(payload, dict)  # inner dict, not a list
        self.assertEqual(payload["Brightness"], 40)
        self.assertEqual(payload["Contrast"], 50)  # siblings preserved
        self.assertEqual(payload["NightOptions"]["Saturation"], 50)
        self.assertEqual(s.writes, ["VideoColor"])

    def test_volume_mirrors_to_all_stream_formats(self):
        s = FakeSession(TABLES)
        write_setting(s, "speaker_volume", 40)
        enc = s.tables["Encode"]
        vols = [e["Audio"]["AudioOutputVolume"]
                for fmt in ("MainFormat", "ExtraFormat") for e in enc[fmt]]
        self.assertEqual(vols, [40, 40, 40])  # every format updated
        # the other volume field is untouched
        self.assertEqual(enc["MainFormat"][0]["Audio"]["AudioInputVolume"], 100)

    def test_osd_write_is_inner_dict(self):
        s = FakeSession(TABLES)
        write_setting(s, "osd_show_name", True)
        payload = s.tables["VideoWidget"]
        self.assertIsInstance(payload, dict)  # inner [0], not the list
        self.assertTrue(payload["ChannelTitle"]["EncodeBlend"])
        self.assertEqual(payload["ChannelTitle"]["Name"], "cam")  # untouched

    def test_day_night_write_targets_the_right_profile(self):
        s = FakeSession(TABLES)
        write_setting(s, "img_night_brightness", 30)
        inner = s.tables["VideoColor"]  # per-channel: inner dict
        self.assertEqual(inner["NightOptions"]["Brightness"], 30)
        self.assertEqual(inner["NormalOptions"]["Brightness"], 50)  # day untouched

    def test_disabling_motion_sets_sensitivity_zero_like_web_ui(self):
        s = FakeSession(TABLES)
        write_setting(s, "motion_detection", False)
        self.assertEqual(s.tables["MotionDetectWeb"]["detectSettings"]["sensitive"], 0)
        self.assertEqual(s.tables["MotionDetectWeb"]["detectSettings"]["region"],
                         TABLES["MotionDetectWeb"]["detectSettings"]["region"])

    def test_sound_type_clears_custom_audio(self):
        tables = copy.deepcopy(TABLES)
        tables["AlertMode"]["AuidoAlert"]["DIYAudioEnable"] = True
        s = FakeSession(tables)
        write_setting(s, "sound_alarm_type", 2)
        self.assertEqual(s.tables["AlertMode"]["AuidoAlert"]["AudioType"], 2)
        self.assertFalse(s.tables["AlertMode"]["AuidoAlert"]["DIYAudioEnable"])

    def test_active_linkage_follows_detection_filters(self):
        s = FakeSession(TABLES)
        write_setting(s, "light_alarm_on_detection", True)
        write_setting(s, "vehicle_detection", False)
        self.assertEqual(s.tables["AlertMode"]["LightAlert"]["AlertType"], ["VideoHuman"])
        self.assertEqual(s.tables["AlertMode"]["AuidoAlert"]["AlertType"], [])  # stays off

    def test_inactive_linkage_not_written(self):
        s = FakeSession(TABLES)
        write_setting(s, "human_detection", False)
        self.assertEqual(s.writes, ["MotionDetectWeb"])

    def test_schedule_round_trip_untouched(self):
        s = FakeSession(TABLES)
        write_setting(s, "sound_alarm", False)
        self.assertEqual(s.tables["AlertMode"]["AuidoAlert"]["TimeSection"],
                         TABLES["AlertMode"]["AuidoAlert"]["TimeSection"])

    def test_linkage_follows_web_ui_rules(self):
        s = FakeSession(TABLES)
        write_setting(s, "sound_alarm_on_detection", True)
        self.assertEqual(s.tables["AlertMode"]["AuidoAlert"]["AlertType"],
                         ["VideoHuman", "VideoVehicle"])
        self.assertEqual(s.tables["AlertMode"]["LightAlert"]["AlertType"], [])
        write_setting(s, "sound_alarm_on_detection", False)
        self.assertEqual(s.tables["AlertMode"]["AuidoAlert"]["AlertType"], [])

    def test_linkage_without_filters_uses_motion(self):
        self.assertEqual(linkage_types({"detectSettings": {}}), ["VideoMotion"])

    def test_original_table_not_mutated(self):
        table = copy.deepcopy(TABLES["NightVision"])
        apply_value(BY_KEY["white_light_brightness"], table, 10)
        self.assertEqual(table["WhiteBrightness"], 100)

    def test_validation(self):
        with self.assertRaises(ValueError):
            apply_value(BY_KEY["night_vision_mode"], TABLES["NightVision"], "Disco")
        with self.assertRaises(ValueError):
            apply_value(BY_KEY["motion_sensitivity"], TABLES["MotionDetectWeb"], 101)
        with self.assertRaises(ValueError):
            apply_value(BY_KEY["sound_alarm_repeat"], TABLES["AlertMode"], 0)
        with self.assertRaises(ValueError):
            apply_value(BY_KEY["motion_detection"], TABLES["MotionDetectWeb"], "yes")


class FakeClient:
    logins = 0
    fail_login = False
    answers: list = []

    def __init__(self, host, timeout=8):
        pass

    def login(self, user, password):
        FakeClient.logins += 1
        if FakeClient.fail_login:
            raise AuthError("bad")

    def call(self, method, params=None, name=None, allow_write=False):
        return FakeClient.answers.pop(0)


class SessionTest(unittest.TestCase):
    def setUp(self):
        FakeClient.logins, FakeClient.fail_login, FakeClient.answers = 0, False, []
        self.now = 1000.0

    def session(self):
        return Session("h", "u", "p", min_login_interval=60, client_factory=FakeClient,
                       clock=lambda: self.now)

    def test_login_once_and_reuse(self):
        FakeClient.answers = [{"result": True}, {"result": True}]
        s = self.session()
        s.call("magicBox.getDeviceType")
        s.call("magicBox.getDeviceType")
        self.assertEqual(FakeClient.logins, 1)

    def test_relogin_on_session_error_is_throttled(self):
        FakeClient.answers = [{"result": True}, {"error": {"code": 401}}]
        s = self.session()
        s.call("x.get")
        with self.assertRaises(RpcError):  # second login within 60 s is refused
            s.call("x.get")
        self.assertEqual(FakeClient.logins, 1)

    def test_relogin_after_interval(self):
        FakeClient.answers = [{"result": True}, {"error": {"code": 401}}, {"result": True}]
        s = self.session()
        s.call("x.get")
        self.now += 61
        self.assertEqual(s.call("x.get"), {"result": True})
        self.assertEqual(FakeClient.logins, 2)

    def test_auth_failure_stops_further_logins(self):
        FakeClient.fail_login = True
        s = self.session()
        with self.assertRaises(AuthError):
            s.call("x.get")
        self.now += 3600
        with self.assertRaises(AuthError):
            s.call("x.get")
        self.assertEqual(FakeClient.logins, 1)


if __name__ == "__main__":
    unittest.main()
