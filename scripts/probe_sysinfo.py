"""Read-only probe for system/diagnostic data we might expose as sensors.

Looks for an uptime / boot time source and prints SD and device fields. It only
calls read methods and changes nothing.

Run from the repo root:  python3 -I scripts/probe_sysinfo.py [host]
Default host 192.168.178.42. Credentials from .env; never printed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "custom_components" / "tenda_ch7"))
from pytenda.client import Session  # noqa: E402

HOST = sys.argv[1] if len(sys.argv) > 1 else "192.168.178.42"


def load_env() -> dict:
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.strip().split("=", 1)
            env[key] = value
    return env


def show(session, method, **kw):
    try:
        ans = session.call(method, kw or None)
        print(f"{method}: result={ans.get('result')} params={json.dumps(ans.get('params'), ensure_ascii=False)[:300]}")
    except Exception as exc:  # noqa: BLE001
        print(f"{method}: EXC {type(exc).__name__}: {exc}")


def main() -> None:
    env = load_env()
    s = Session(HOST, env["TENDA_USER"], env["TENDA_PASS"])
    try:
        # Candidate uptime / system-info read methods (Dahua-style).
        for m in ("magicBox.getSystemInfo", "magicBox.getUptime", "magicBox.getDeviceType",
                  "magicBox.getMemoryInfo", "Magicbox.getBootTime", "global.getCurrentTime"):
            show(s, m)
        print("--- tables ---")
        for t in ("General", "SDCard"):
            try:
                print(f"{t}:", json.dumps(s.get_table(t), ensure_ascii=False)[:400])
            except Exception as exc:  # noqa: BLE001
                print(f"{t}: EXC {type(exc).__name__}: {exc}")
    finally:
        s.logout()


if __name__ == "__main__":
    main()
