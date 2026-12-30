"""Restore VideoColor on the camera from the first backup, using the inner-dict
setConfig format (table = the channel's inner dict, not the [{channel,table}] list).

A write test wrote VideoColor with the list envelope and the camera zeroed all
values, which points to setConfig wanting the inner table dict. This restores the
known-good values and confirms the correct write format at the same time.

Run from the repo root:  python3 -I scripts/restore_videocolor.py [host]
Default host 192.168.178.42. Credentials from .env; never printed.
"""

from __future__ import annotations

import glob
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


def main() -> None:
    env = load_env()
    # Only backups of this camera: another one has other values.
    backups = sorted(glob.glob(str(ROOT / "backups" / f"{HOST}-settings-*.json")))
    if not backups:
        sys.exit(f"no backup for {HOST} in backups/")
    first_backup = backups[0]
    good = json.load(open(first_backup, encoding="utf-8"))["tables"]["VideoColor"]
    inner = good[0]["table"]  # the {Brightness, Contrast, Night/NormalOptions, ...} dict
    print("restoring VideoColor inner table:", json.dumps(inner))

    session = Session(HOST, env["TENDA_USER"], env["TENDA_PASS"])
    try:
        # setConfig with params.table = inner dict (not the [{channel,table}] list)
        session.set_table("VideoColor", inner)
        after = session.get_table("VideoColor")
        print("read back:", json.dumps(after)[:300])
    finally:
        session.logout()


if __name__ == "__main__":
    main()
