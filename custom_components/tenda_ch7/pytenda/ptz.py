"""PTZ movement over RPC2 (Dahua-style ptz.start / ptz.stop).

A move is a short nudge: start in a direction, wait, then stop with the same
code (ptz.start alone keeps moving). Confirmed on firmware V21.5.2.12 — the
camera answers result: true for Up/Down/Left/Right.
"""

from __future__ import annotations

import time

from .client import RpcError

# Pan/tilt directions the firmware accepts as ptz.start codes.
CODES = ("Up", "Down", "Left", "Right")


def _move(session, method: str, code: str, speed: int) -> None:
    answer = session.call(
        method, {"channel": 0, "code": code, "arg1": 0, "arg2": speed, "arg3": 0},
        allow_write=True)
    if answer.get("result") is not True:
        raise RpcError(f"{method} {code} failed: {answer.get('error')}")


def nudge(session, code: str, duration: float, speed: int) -> None:
    """Move in `code` direction for `duration` seconds, then stop.

    Always sends the stop, even if the wait is interrupted or the answer to the
    start got lost, so the camera does not keep panning.
    """
    if code not in CODES:
        raise ValueError(f"unknown PTZ code {code!r}")
    try:
        _move(session, "ptz.start", code, speed)
        time.sleep(duration)
    finally:
        _move(session, "ptz.stop", code, speed)
