"""Unit tests that do not need the Home Assistant camera stack (no turbojpeg)."""

from types import SimpleNamespace

from custom_components.tenda_ch7 import _platforms
from custom_components.tenda_ch7.stream import rtsp_url


def test_rtsp_url_encodes_credentials():
    assert rtsp_url("192.0.2.10", "admin", "pw", 0) == \
        "rtsp://admin:pw@192.0.2.10:554/H264?ch=1&subtype=0"
    # special characters in user/password are percent-encoded
    assert rtsp_url("h", "a b", "p@s/s", 1) == "rtsp://a%20b:p%40s%2Fs@h:554/H264?ch=1&subtype=1"


def test_platforms_add_camera_only_when_enabled():
    assert "camera" not in _platforms(SimpleNamespace(options={}))
    assert "camera" not in _platforms(SimpleNamespace(options={"enable_camera": False}))
    assert "camera" in _platforms(SimpleNamespace(options={"enable_camera": True}))
