"""Read-only backup of a Tenda CH7 camera's config tables.

Dumps every known configManager table to a timestamped JSON file so the
current state can be restored by hand if a later write test goes wrong.
It only calls read methods (configManager.getConfig); it changes nothing.

Run from the repo root:  python3 -I scripts/backup_settings.py [host]
Default host is 192.168.178.42. Credentials come from .env; never printed.
Output: backups/<host>-settings-<UTC timestamp>.json
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Pause between reads so the camera does not drop the session mid-run.
READ_DELAY = 0.7

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "custom_components" / "tenda_ch7"))
from pytenda.client import RpcError, Session  # noqa: E402

HOST = sys.argv[1] if len(sys.argv) > 1 else "192.168.178.42"

# Every config table the web UI / RPC2 is known to expose, plus likely extras.
# Unknown names simply fail with RpcError and are recorded as unavailable.
# Ordered most-important-first: the camera drops a session after ~11 reads, so
# we read in batches with a fresh login per batch (see BATCH_SIZE).
TABLES = (
    "General", "SDCard", "PortCfg", "Security", "NTP", "AutoMaintain",
    "AlertMode", "NightVision", "MotionDetect", "MotionDetectWeb", "BlindDetectWeb",
    "Encode", "AudioOutputVolume", "AudioInputVolume", "VideoColor", "VideoInOptions",
    "VideoWidget", "VideoImageControl", "Record", "RecordMode", "Storage",
    "Locales", "DST", "Network", "WLan", "RTSP", "Onvif", "Snap",
    "PtzPreset", "PtzAutoMovement",
)

# The camera closes a session after a handful of reads; log in fresh per batch.
BATCH_SIZE = 8


def load_env() -> dict:
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.strip().split("=", 1)
            env[key] = value
    return env


def read_batch(env: dict, names: list[str], tables: dict, unavailable: list[str]) -> None:
    """Read a batch of tables on one fresh login (the camera drops long sessions)."""
    session = Session(HOST, env["TENDA_USER"], env["TENDA_PASS"])
    try:
        for name in names:
            time.sleep(READ_DELAY)
            try:
                answer = session.call("configManager.getConfig", name=name)
            except (RpcError, OSError) as exc:
                unavailable.append(name)
                print(f"  - {name}: unavailable ({type(exc).__name__})")
                continue
            if answer.get("result") is not True:
                unavailable.append(name)
                print(f"  - {name}: not present")
                continue
            params = answer.get("params")
            # params.table is a dict for most tables, a list for some (e.g. VideoColor).
            table = params.get("table") if isinstance(params, dict) else params
            tables[name] = table
            print(f"  + {name}: saved")
    finally:
        session.logout()


def main() -> None:
    env = load_env()
    tables: dict = {}
    unavailable: list[str] = []
    batches = [TABLES[i:i + BATCH_SIZE] for i in range(0, len(TABLES), BATCH_SIZE)]
    for num, batch in enumerate(batches, 1):
        print(f"-- batch {num}/{len(batches)} (fresh login) --")
        read_batch(env, list(batch), tables, unavailable)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = ROOT / "backups"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / f"{HOST}-settings-{stamp}.json"
    payload = {
        "host": HOST,
        "taken_utc": stamp,
        "available_tables": sorted(tables),
        "unavailable_tables": unavailable,
        "tables": tables,
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nBackup written: {out_path}")
    print(f"  {len(tables)} tables saved, {len(unavailable)} unavailable")


if __name__ == "__main__":
    main()
