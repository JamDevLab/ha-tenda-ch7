import ssl
import unittest

from pytenda.client import (TendaClient, WriteBlockedError, build_request,
                              encode_password, is_read_only, legacy_tls_context)


class BuildRequestTest(unittest.TestCase):
    def test_name_goes_into_params(self):
        body = build_request("configManager.getConfig", name="NightVision", req_id=3)
        self.assertEqual(body, {"method": "configManager.getConfig",
                                "params": {"name": "NightVision"}, "id": 3})

    def test_params_are_copied(self):
        params = {"a": 1}
        build_request("x.y", params, name="N")
        self.assertEqual(params, {"a": 1})

    def test_password_is_base64(self):
        self.assertEqual(encode_password("admin123456"), "YWRtaW4xMjM0NTY=")


class ReadOnlyGuardTest(unittest.TestCase):
    def test_read_methods_allowed(self):
        for m in ("configManager.getConfig", "magicBox.getDeviceType", "ptz.getPresets",
                  "global.login", "eventManager.getEventTypes"):
            self.assertTrue(is_read_only(m), m)

    def test_write_methods_blocked(self):
        for m in ("configManager.setConfig", "configManager.restore", "magicBox.reboot",
                  "ptz.start", "ptz.gotoPreset", "userManager.modifyUser",
                  "global.setCurrentTime", "eventManager.attach"):
            self.assertFalse(is_read_only(m), m)

    def test_client_refuses_write_without_flag(self):
        client = TendaClient("192.0.2.1")  # TEST-NET, never contacted
        with self.assertRaises(WriteBlockedError):
            client.call("configManager.setConfig", name="NightVision")


class TlsContextTest(unittest.TestCase):
    def test_legacy_settings(self):
        ctx = legacy_tls_context()
        self.assertEqual(ctx.maximum_version, ssl.TLSVersion.TLSv1_2)
        self.assertTrue(ctx.options & ssl.OP_LEGACY_SERVER_CONNECT)
        self.assertEqual(ctx.verify_mode, ssl.CERT_NONE)


if __name__ == "__main__":
    unittest.main()
