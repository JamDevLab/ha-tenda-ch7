"""Device information and actions."""

from __future__ import annotations

from dataclasses import dataclass

from .client import RpcError


@dataclass(frozen=True)
class DeviceInfo:
    model: str
    sw_version: str | None
    hw_version: str | None
    serial: str | None
    sd_state: int | None
    sd_total_mb: int | None
    sd_free_mb: int | None


def get_device_info(session) -> DeviceInfo:
    general = session.get_table("General") or {}
    try:
        sd = session.get_table("SDCard") or {}
    except RpcError:
        sd = {}
    return DeviceInfo(
        model=str(general.get("machineModel") or "CH7"),
        sw_version=general.get("softVersion"),
        hw_version=general.get("hardVersion"),
        serial=general.get("machineSN"),
        sd_state=sd.get("StorageDeviceState"),
        sd_total_mb=sd.get("TotalSpace"),
        sd_free_mb=sd.get("FreeSpace"),
    )


def reboot(session) -> None:
    answer = session.call("magicBox.reboot", allow_write=True)
    if answer.get("result") is not True:
        raise RpcError(f"reboot failed: {answer.get('error')}")
