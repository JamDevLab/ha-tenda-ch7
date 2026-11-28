"""RTSP URL helper, kept free of Home Assistant imports so it is unit-testable."""

from __future__ import annotations

from urllib.parse import quote


def rtsp_url(host: str, username: str, password: str, subtype: int) -> str:
    """Build the camera's RTSP URL, percent-encoding the credentials."""
    user = quote(username, safe="")
    pw = quote(password, safe="")
    return f"rtsp://{user}:{pw}@{host}:554/H264?ch=1&subtype={subtype}"
