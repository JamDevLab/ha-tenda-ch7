"""Probe PTZ presets on the camera, then clean up.

Lists presets, sets a test preset at the current position, lists again, goes to
it, then clears it and lists once more to confirm removal. Tries the common
Dahua RPC2 forms and reports which the firmware accepts. It leaves no preset
behind if the clear works (verify the final list is empty).

Run from the repo root:  python3 -I scripts/probe_ptz_presets.py [host] [index]
Default host 192.168.178.42, index 1. Credentials from .env; never printed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "custom_components" / "tenda_ch7"))
from pytenda.client import Session  # noqa: E402

HOST = sys.argv[1] if len(sys.argv) > 1 else "192.168.178.42"
INDEX = int(sys.argv[2]) if len(sys.argv) > 2 else 1


def load_env() -> dict:
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.strip().split("=", 1)
            env[key] = value
    return env


def result(answer):
    return answer.get("result"), answer.get("error")


def try_methods(session, attempts):
    """Return the first attempt whose result is True, else the last answer."""
    last = None
    for method, params in attempts:
        try:
            answer = session.call(method, params, allow_write=True)
        except Exception as exc:  # noqa: BLE001
            last = (method, f"EXC {type(exc).__name__}: {exc}")
            continue
        last = (method, result(answer))
        if answer.get("result") is True:
            return last
    return last


def show_list(session, label):
    answer = session.call("ptz.getPresetsList")
    print(f"{label}:", json.dumps(answer.get("params"), ensure_ascii=False)[:400])


def main() -> None:
    env = load_env()
    session = Session(HOST, env["TENDA_USER"], env["TENDA_PASS"])
    try:
        # Does ptz.start validate codes, or accept anything? If a bogus code also
        # returns True, then "True" for SetPreset proves nothing.
        bogus = session.call("ptz.start",
                             {"channel": 0, "code": "NotARealCode", "arg1": 0, "arg2": 1, "arg3": 0},
                             allow_write=True)
        print("ptz.start bogus code ->", result(bogus))
        print("ptz.getPresets ->", result(session.call("ptz.getPresets")))
        show_list(session, "presets (before)")

        name = f"test{INDEX}"
        print("set  ->", try_methods(session, [
            ("ptz.setPreset", {"channel": 0, "index": INDEX, "name": name}),
            ("ptz.start", {"channel": 0, "code": "SetPreset", "arg1": 0, "arg2": INDEX, "arg3": 0}),
        ]))
        show_list(session, "presets (after set)")

        print("goto ->", try_methods(session, [
            ("ptz.gotoPreset", {"channel": 0, "index": INDEX}),
            ("ptz.start", {"channel": 0, "code": "GotoPreset", "arg1": 0, "arg2": INDEX, "arg3": 0}),
        ]))

        print("clear->", try_methods(session, [
            ("ptz.clearPreset", {"channel": 0, "index": INDEX}),
            ("ptz.removePreset", {"channel": 0, "index": INDEX}),
            ("ptz.start", {"channel": 0, "code": "ClearPreset", "arg1": 0, "arg2": INDEX, "arg3": 0}),
        ]))
        show_list(session, "presets (after clear)")
    finally:
        session.logout()


if __name__ == "__main__":
    main()
