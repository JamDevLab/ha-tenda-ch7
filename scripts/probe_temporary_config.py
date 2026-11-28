"""Probe camera .41: read alert caps, then write AlertMode unchanged via setTemporaryConfig.

Run from the repo root: python3 -I scripts/probe_temporary_config.py
Reads credentials from .env and never prints them. The write is a no-op
(identical values), it only tells whether the camera accepts the method.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "custom_components" / "tenda_ch7"))
from pytenda.client import Session  # noqa: E402

HOST = "192.168.178.41"


def load_env() -> dict:
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.strip().split("=", 1)
            env[key] = value
    return env


def show(label: str, answer) -> None:
    print(label, json.dumps(answer, ensure_ascii=False)[:1500])


def main() -> None:
    env = load_env()
    s = Session(HOST, env["TENDA_USER"], env["TENDA_PASS"])
    try:
        show("alertmode.getCaps:", s.call("alertmode.getCaps", allow_write=True))
        show("ptz.getPTZAbility:", s.call("ptz.getPTZAbility", allow_write=True))
        before = s.get_table("AlertMode")
        show("AlertMode:", before)
        answer = s.call("configManager.setTemporaryConfig", {"table": before},
                        name="AlertMode", allow_write=True)
        show("setTemporaryConfig (no-op):", answer)
        print("unchanged:", s.get_table("AlertMode") == before)
    finally:
        s.logout()


if __name__ == "__main__":
    main()
