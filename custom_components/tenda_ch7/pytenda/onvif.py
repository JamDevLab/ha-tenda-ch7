"""Tiny ONVIF SOAP helper (WS-Security UsernameToken digest), stdlib only.

Only what is needed to inspect and pull events from the Tenda CH7.
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import os
import re
import urllib.error
import urllib.request
from xml.sax.saxutils import escape

SOAP_ENV = "http://www.w3.org/2003/05/soap-envelope"
MEDIA_WSDL = "http://www.onvif.org/ver10/media/wsdl"
PTZ_WSDL = "http://www.onvif.org/ver20/ptz/wsdl"


class OnvifError(RuntimeError):
    """An ONVIF request returned a SOAP fault."""
WSSE = ("http://docs.oasis-open.org/wss/2004/01/"
        "oasis-200401-wss-wssecurity-secext-1.0.xsd")
WSU = ("http://docs.oasis-open.org/wss/2004/01/"
       "oasis-200401-wss-wssecurity-utility-1.0.xsd")
PW_DIGEST = ("http://docs.oasis-open.org/wss/2004/01/"
             "oasis-200401-wss-username-token-profile-1.0#PasswordDigest")


def password_digest(nonce: bytes, created: str, password: str) -> str:
    """Base64(SHA1(nonce + created + password)) as defined by WS-Security."""
    raw = nonce + created.encode() + password.encode()
    return base64.b64encode(hashlib.sha1(raw).digest()).decode()


def security_header(user: str, password: str, nonce: bytes | None = None,
                    created: str | None = None) -> str:
    nonce = nonce if nonce is not None else os.urandom(16)
    created = created or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return (
        f'<wsse:Security xmlns:wsse="{WSSE}" xmlns:wsu="{WSU}"><wsse:UsernameToken>'
        f"<wsse:Username>{escape(user)}</wsse:Username>"
        f'<wsse:Password Type="{PW_DIGEST}">{password_digest(nonce, created, password)}</wsse:Password>'
        f"<wsse:Nonce>{base64.b64encode(nonce).decode()}</wsse:Nonce>"
        f"<wsu:Created>{created}</wsu:Created>"
        "</wsse:UsernameToken></wsse:Security>"
    )


def envelope(body: str, header: str = "", extra_ns: str = "") -> str:
    return (f'<?xml version="1.0" encoding="UTF-8"?><s:Envelope xmlns:s="{SOAP_ENV}" {extra_ns}>'
            f"<s:Header>{header}</s:Header><s:Body>{body}</s:Body></s:Envelope>")


def find_all(tag: str, xml: str) -> list[str]:
    """Return text of all elements with the given local name (namespace-agnostic)."""
    return re.findall(rf"<(?:\w+:)?{tag}\b[^>]*>(.*?)</(?:\w+:)?{tag}>", xml, re.S)


def first_text(tag: str, xml: str) -> str | None:
    m = re.search(rf"<(?:\w+:)?{tag}\b[^>]*>(.*?)</(?:\w+:)?{tag}>", xml, re.S)
    return m.group(1).strip() if m else None


def fault_text(xml: str) -> str | None:
    """SOAP fault reason, or None if the response is not a fault."""
    if "Fault" not in xml:
        return None
    return first_text("Text", xml) or first_text("faultstring", xml) or "ONVIF fault"


def parse_presets(xml: str) -> list[tuple[str, str]]:
    """(token, name) for each ptz:Preset element; name falls back to the token."""
    out = []
    for m in re.finditer(
            r'<(?:\w+:)?Preset\b[^>]*\btoken="([^"]+)"[^>]*>(.*?)</(?:\w+:)?Preset>', xml, re.S):
        name = first_text("Name", m.group(2))
        out.append((m.group(1), name or m.group(1)))
    return out


class OnvifClient:
    def __init__(self, host: str, user: str, password: str, port: int = 80, timeout: float = 15):
        self.device_url = f"http://{host}:{port}/onvif/device_service"
        self.user, self.password, self.timeout = user, password, timeout

    def post(self, url: str, body: str, header_extra: str = "", extra_ns: str = "") -> str:
        xml = envelope(body, security_header(self.user, self.password) + header_extra, extra_ns)
        req = urllib.request.Request(
            url, data=xml.encode(), method="POST",
            headers={"Content-Type": "application/soap+xml; charset=utf-8"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as err:
            answer = err.read().decode("utf-8", "replace")
            if fault_text(answer) is None:  # e.g. a plain 401 page; it must not pass as success
                raise OnvifError(f"HTTP {err.code}") from err
            return answer

    # --- PTZ presets -----------------------------------------------------
    @property
    def media_url(self) -> str:
        return self.device_url.replace("device_service", "media_service")

    @property
    def ptz_url(self) -> str:
        return self.device_url.replace("device_service", "ptz_service")

    def _ptz(self, body: str) -> str:
        xml = self.post(self.ptz_url, body)
        fault = fault_text(xml)
        if fault:
            raise OnvifError(fault)
        return xml

    def get_profile_token(self) -> str | None:
        """Token of the first media profile (needed by every PTZ call)."""
        xml = self.post(self.media_url, f'<trt:GetProfiles xmlns:trt="{MEDIA_WSDL}"/>')
        if fault_text(xml):
            raise OnvifError(fault_text(xml))
        m = re.search(r'<(?:\w+:)?Profiles\b[^>]*\btoken="([^"]+)"', xml)
        return m.group(1) if m else None

    def get_presets(self, profile_token: str) -> list[tuple[str, str]]:
        xml = self._ptz(f'<tptz:GetPresets xmlns:tptz="{PTZ_WSDL}">'
                        f"<tptz:ProfileToken>{profile_token}</tptz:ProfileToken></tptz:GetPresets>")
        return parse_presets(xml)

    def goto_preset(self, profile_token: str, preset_token: str) -> None:
        self._ptz(f'<tptz:GotoPreset xmlns:tptz="{PTZ_WSDL}">'
                  f"<tptz:ProfileToken>{profile_token}</tptz:ProfileToken>"
                  f"<tptz:PresetToken>{preset_token}</tptz:PresetToken></tptz:GotoPreset>")

    def set_preset(self, profile_token: str, name: str | None = None) -> str | None:
        """Save the current position as a (new) preset; returns its token."""
        name_el = f"<tptz:PresetName>{escape(name)}</tptz:PresetName>" if name else ""
        xml = self._ptz(f'<tptz:SetPreset xmlns:tptz="{PTZ_WSDL}">'
                        f"<tptz:ProfileToken>{profile_token}</tptz:ProfileToken>{name_el}"
                        "</tptz:SetPreset>")
        return first_text("PresetToken", xml)

    def remove_preset(self, profile_token: str, preset_token: str) -> None:
        self._ptz(f'<tptz:RemovePreset xmlns:tptz="{PTZ_WSDL}">'
                  f"<tptz:ProfileToken>{profile_token}</tptz:ProfileToken>"
                  f"<tptz:PresetToken>{preset_token}</tptz:PresetToken></tptz:RemovePreset>")
