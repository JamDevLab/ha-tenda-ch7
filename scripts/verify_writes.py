"""Verify that candidate settings can be written on a real camera — safely.

For each candidate field it: reads the table, writes a *different* test value,
reads it back to confirm the change, then **restores the original value** and
confirms the restore. One fresh login per candidate (the camera drops long
sessions). It changes a value only momentarily and always puts it back; the
full backup from scripts/backup_settings.py is the ultimate safety net.

Run from the repo root:  python3 -I scripts/verify_writes.py [host]
Default host is 192.168.178.42. Credentials come from .env; never printed.
"""

from __future__ import annotations

import copy
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "custom_components" / "tenda_ch7"))
from pytenda.client import RpcError, Session  # noqa: E402
from pytenda.settings import get_path, set_path  # noqa: E402

HOST = sys.argv[1] if len(sys.argv) > 1 else "192.168.178.42"

# key, config, path into the read table, kind, write_root.
# write_root: the sub-tree to send to setConfig. Per-channel configs (VideoColor,
# VideoInOptions, ...) are READ as [{channel, ...}] but must be WRITTEN as the
# inner dict only — sending the list envelope makes the camera zero the values.
#   VideoColor      read [0]["table"] -> write that inner dict        write_root=(0,"table")
#   VideoInOptions  read [0]           -> write that channel dict      write_root=(0,)
#   plain dict tables                   -> write the whole table        write_root=None
# key, config, path, kind, write_root, test_override (None = auto 40/60 or bool toggle)
CANDIDATES = (
    # Round 3b: remaining VideoInOptions fields (the table is field-by-field writable).
    ("vio_wdr", "VideoInOptions", (0, "WideDynamicRange"), "number", (0,), 1),
    ("vio_backlight", "VideoInOptions", (0, "Backlight"), "number", (0,), 1),
    ("vio_filllight", "VideoInOptions", (0, "FillLightMode"), "number", (0,), 1),
    ("vio_exposure", "VideoInOptions", (0, "ExposureMode"), "number", (0,), 1),
    ("vio_glare", "VideoInOptions", (0, "GlareInhibition"), "number", (0,), 1),
)


def load_env() -> dict:
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.strip().split("=", 1)
            env[key] = value
    return env


def test_value(original, kind):
    if kind == "bool":
        return not bool(original)
    # number: a clearly different value inside the 0..100 range
    return 40 if original != 40 else 60


def _payload(table, write_root):
    """The sub-tree to send to setConfig (the inner dict for per-channel configs)."""
    return table if write_root is None else get_path(table, write_root)


def verify_one(env: dict, key: str, config: str, path, kind: str, write_root,
               override=None) -> str:
    session = Session(HOST, env["TENDA_USER"], env["TENDA_PASS"])
    original_table = None
    try:
        original_table = session.get_table(config)
        original = get_path(original_table, path)
        target = override if override is not None else test_value(original, kind)

        changed = copy.deepcopy(original_table)
        set_path(changed, path, target)
        session.set_table(config, _payload(changed, write_root))
        readback = get_path(session.get_table(config), path)

        # restore no matter what we read back
        session.set_table(config, _payload(original_table, write_root))
        restored = get_path(session.get_table(config), path)

        ok_write = readback == target
        ok_restore = restored == original
        status = "PASS" if (ok_write and ok_restore) else "FAIL"
        detail = f"orig={original} wrote={target} readback={readback} restored_to={restored}"
        return f"{status:5} {key:18} {config:18} {detail}"
    except (RpcError, OSError, AttributeError, KeyError, IndexError) as exc:
        # best effort: try to put the original back if we had it
        if original_table is not None:
            try:
                session.set_table(config, _payload(original_table, write_root))
            except Exception:  # noqa: BLE001
                pass
        return f"ERROR {key:18} {config:18} {type(exc).__name__}: {exc}"
    finally:
        session.logout()


def main() -> None:
    env = load_env()
    print(f"Verifying writes on {HOST} (each value is restored):\n")
    for key, config, path, kind, write_root, override in CANDIDATES:
        print(verify_one(env, key, config, path, kind, write_root, override))
        time.sleep(1.0)  # breathe between fresh logins


if __name__ == "__main__":
    main()
