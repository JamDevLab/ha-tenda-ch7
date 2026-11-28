"""Probe ONVIF PTZ presets on the camera, then clean up.

GetProfiles -> GetPresets -> SetPreset (test) -> GetPresets -> GotoPreset ->
RemovePreset -> GetPresets. Confirms the ONVIF preset flow and endpoints, and
leaves no test preset behind if RemovePreset works.

Run from the repo root:  python3 -I scripts/probe_onvif_presets.py [host] [port]
Default host 192.168.178.42, port 80. Credentials from .env; never printed.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "custom_components" / "tenda_ch7"))
from pytenda.onvif import OnvifClient  # noqa: E402

HOST = sys.argv[1] if len(sys.argv) > 1 else "192.168.178.42"
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 80

MEDIA = "http://www.onvif.org/ver10/media/wsdl"
PTZ = "http://www.onvif.org/ver20/ptz/wsdl"


def load_env() -> dict:
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.strip().split("=", 1)
            env[key] = value
    return env


def fault(xml: str) -> str | None:
    m = re.search(r"<(?:\w+:)?(?:Text|faultstring)[^>]*>(.*?)</", xml, re.S)
    return m.group(1).strip() if ("Fault" in xml and m) else None


def first_token(xml: str, tag: str) -> str | None:
    m = re.search(rf"<(?:\w+:)?{tag}\b[^>]*\btoken=\"([^\"]+)\"", xml)
    return m.group(1) if m else None


def presets(xml: str):
    out = []
    for m in re.finditer(r"<(?:\w+:)?Preset\b[^>]*\btoken=\"([^\"]+)\"[^>]*>(.*?)</(?:\w+:)?Preset>",
                         xml, re.S):
        name = re.search(r"<(?:\w+:)?Name[^>]*>(.*?)</", m.group(2), re.S)
        out.append((m.group(1), name.group(1) if name else "?"))
    return out


def main() -> None:
    env = load_env()
    c = OnvifClient(HOST, env["TENDA_USER"], env["TENDA_PASS"], port=PORT)
    media_url = c.device_url.replace("device_service", "media_service")
    ptz_url = c.device_url.replace("device_service", "ptz_service")

    prof = c.post(media_url, f'<trt:GetProfiles xmlns:trt="{MEDIA}"/>')
    token = first_token(prof, "Profiles")
    print("GetProfiles fault:", fault(prof), "| profile token:", token)
    if not token:
        print("no profile token; raw head:", prof[:300])
        return

    def get_presets(label):
        xml = c.post(ptz_url,
                     f'<tptz:GetPresets xmlns:tptz="{PTZ}"><tptz:ProfileToken>{token}'
                     f'</tptz:ProfileToken></tptz:GetPresets>')
        print(f"{label}: fault={fault(xml)} presets={presets(xml)}")
        return xml

    get_presets("GetPresets (before)")

    setxml = c.post(ptz_url,
                    f'<tptz:SetPreset xmlns:tptz="{PTZ}"><tptz:ProfileToken>{token}'
                    f'</tptz:ProfileToken><tptz:PresetName>hatest</tptz:PresetName></tptz:SetPreset>')
    new_token = first_token(setxml, "PresetToken") or \
        (re.search(r"<(?:\w+:)?PresetToken[^>]*>(.*?)</", setxml, re.S) or [None, None])[1] \
        if "PresetToken" in setxml else None
    m = re.search(r"<(?:\w+:)?PresetToken[^>]*>(.*?)</", setxml, re.S)
    new_token = m.group(1).strip() if m else new_token
    print("SetPreset fault:", fault(setxml), "| new preset token:", new_token)

    get_presets("GetPresets (after set)")

    if new_token:
        gx = c.post(ptz_url,
                    f'<tptz:GotoPreset xmlns:tptz="{PTZ}"><tptz:ProfileToken>{token}'
                    f'</tptz:ProfileToken><tptz:PresetToken>{new_token}</tptz:PresetToken>'
                    f'</tptz:GotoPreset>')
        print("GotoPreset fault:", fault(gx))

        rx = c.post(ptz_url,
                    f'<tptz:RemovePreset xmlns:tptz="{PTZ}"><tptz:ProfileToken>{token}'
                    f'</tptz:ProfileToken><tptz:PresetToken>{new_token}</tptz:PresetToken>'
                    f'</tptz:RemovePreset>')
        print("RemovePreset fault:", fault(rx))

    get_presets("GetPresets (after clear)")


if __name__ == "__main__":
    main()
