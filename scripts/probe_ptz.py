"""Probe PTZ on the camera: confirm ptz.start/stop and read presets.

Does a minimal, self-cancelling move (a short Left nudge, then an equal Right
nudge back) so the camera returns roughly to where it started. Reads the PTZ
ability and preset list (read-only). Reports the result codes.

Run from the repo root:  python3 -I scripts/probe_ptz.py [host]
Default host 192.168.178.42. Credentials from .env; never printed.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "custom_components" / "tenda_ch7"))
from pytenda.client import Session  # noqa: E402

HOST = sys.argv[1] if len(sys.argv) > 1 else "192.168.178.42"
NUDGE_SECONDS = 0.4
SPEED = 4


def load_env() -> dict:
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.strip().split("=", 1)
            env[key] = value
    return env


def ptz(session, method: str, code: str):
    params = {"channel": 0, "code": code, "arg1": 0, "arg2": SPEED, "arg3": 0}
    answer = session.call(method, params, allow_write=True)
    return answer.get("result"), answer.get("error")


def nudge(session, code: str) -> None:
    print(f"  start {code}:", ptz(session, "ptz.start", code))
    time.sleep(NUDGE_SECONDS)
    print(f"  stop  {code}:", ptz(session, "ptz.stop", code))


def main() -> None:
    env = load_env()
    session = Session(HOST, env["TENDA_USER"], env["TENDA_PASS"])
    try:
        ability = session.call("ptz.getPTZAbility")
        print("getPTZAbility:", json.dumps(ability.get("params"), ensure_ascii=False)[:400])
        presets = session.call("ptz.getPresetsList")
        print("getPresetsList:", json.dumps(presets.get("params"), ensure_ascii=False)[:400])

        print("\nnudge Left then back Right (should return near origin):")
        nudge(session, "Left")
        time.sleep(0.3)
        nudge(session, "Right")
    finally:
        session.logout()


if __name__ == "__main__":
    main()
