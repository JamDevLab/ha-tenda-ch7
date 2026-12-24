import base64
import hashlib
import io
import unittest
import urllib.error
from unittest import mock

from pytenda.onvif import (OnvifClient, OnvifError, envelope, fault_text, find_all,
                           parse_presets, password_digest, security_header)


class DigestTest(unittest.TestCase):
    def test_digest_matches_ws_security_formula(self):
        nonce = bytes(range(16))
        created = "2026-11-22T13:00:00Z"
        expected = base64.b64encode(
            hashlib.sha1(nonce + created.encode() + b"secret").digest()).decode()
        self.assertEqual(password_digest(nonce, created, "secret"), expected)

    def test_header_contains_token_parts(self):
        nonce = b"\x00" * 16
        hdr = security_header("admin", "pw", nonce=nonce, created="2026-11-22T13:00:00Z")
        self.assertIn("<wsse:Username>admin</wsse:Username>", hdr)
        self.assertIn(base64.b64encode(nonce).decode(), hdr)
        self.assertIn("<wsu:Created>2026-11-22T13:00:00Z</wsu:Created>", hdr)
        self.assertNotIn(">pw<", hdr)  # plain password must never be sent


class XmlHelperTest(unittest.TestCase):
    def test_find_all_ignores_namespace_prefix(self):
        xml = "<a:XAddr>http://x/1</a:XAddr><XAddr>http://x/2</XAddr>"
        self.assertEqual(find_all("XAddr", xml), ["http://x/1", "http://x/2"])

    def test_envelope_wraps_body(self):
        xml = envelope("<B/>", "<H/>")
        self.assertIn("<s:Header><H/></s:Header><s:Body><B/></s:Body>", xml)


class PresetParseTest(unittest.TestCase):
    def test_parse_presets(self):
        xml = ('<tptz:Preset token="1"><tt:Name>Mitte</tt:Name></tptz:Preset>'
               '<tptz:Preset token="2"><tt:Name>Links</tt:Name></tptz:Preset>')
        self.assertEqual(parse_presets(xml), [("1", "Mitte"), ("2", "Links")])

    def test_preset_name_falls_back_to_token(self):
        self.assertEqual(parse_presets('<Preset token="3"></Preset>'), [("3", "3")])

    def test_fault_text(self):
        self.assertIsNone(fault_text("<ok/>"))
        self.assertEqual(
            fault_text("<s:Fault><s:Reason><s:Text>bad</s:Text></s:Reason></s:Fault>"), "bad")


class _FakePostClient(OnvifClient):
    def __init__(self, response):
        super().__init__("h", "u", "p")
        self._response = response
        self.posts = []

    def post(self, url, body, header_extra="", extra_ns=""):
        self.posts.append((url, body))
        return self._response


class PresetClientTest(unittest.TestCase):
    def test_get_profile_token(self):
        c = _FakePostClient('<trt:Profiles token="ProfileToken_MainStream" fixed="true"/>')
        self.assertEqual(c.get_profile_token(), "ProfileToken_MainStream")

    def test_get_presets_builds_request_and_parses(self):
        c = _FakePostClient('<Preset token="1"><Name>Mitte</Name></Preset>')
        self.assertEqual(c.get_presets("PT"), [("1", "Mitte")])
        url, body = c.posts[-1]
        self.assertIn("ptz_service", url)
        self.assertIn("<tptz:ProfileToken>PT</tptz:ProfileToken>", body)

    def test_set_preset_returns_token_and_sends_name(self):
        c = _FakePostClient("<tptz:SetPresetResponse>"
                            "<tptz:PresetToken>5</tptz:PresetToken></tptz:SetPresetResponse>")
        self.assertEqual(c.set_preset("PT", "Mitte"), "5")
        self.assertIn("<tptz:PresetName>Mitte</tptz:PresetName>", c.posts[-1][1])

    def test_goto_preset_builds_request(self):
        c = _FakePostClient("<ok/>")
        c.goto_preset("PT", "2")
        body = c.posts[-1][1]
        self.assertIn("GotoPreset", body)
        self.assertIn("<tptz:PresetToken>2</tptz:PresetToken>", body)

    def test_fault_raises(self):
        c = _FakePostClient("<s:Fault><s:Reason><s:Text>no</s:Text></s:Reason></s:Fault>")
        with self.assertRaises(OnvifError):
            c.goto_preset("PT", "2")

    def test_http_error_without_fault_is_not_success(self):
        for body, message in ((b"<html>Unauthorized</html>", "HTTP 401"),
                              (b"<s:Fault><s:Text>no such preset</s:Text></s:Fault>", "no such preset")):
            err = urllib.error.HTTPError("http://x", 401, "x", {}, io.BytesIO(body))
            with mock.patch("urllib.request.urlopen", side_effect=err), \
                    self.assertRaisesRegex(OnvifError, message):
                OnvifClient("host", "admin", "pw").goto_preset("p", "1")

    def test_special_characters_are_escaped(self):
        self.assertIn(">a&amp;b&lt;c<", security_header("a&b<c", "pw"))


if __name__ == "__main__":
    unittest.main()
