# Capability map — what the Tenda CH7 can do locally

Consolidated from live probing (cameras .41/.42, firmware V21.5.2.12), the firmware
and app analysis, and the full config backup of .42 (2026-11-28, 18 tables).
This is the single reference for what the HA integration can and cannot reach.

## The local / cloud boundary

| Feature | Local? | How |
|---|---|---|
| Video (main + sub stream) | ✅ | RTSP, see below |
| All stored **settings** | ✅ | RPC2 `configManager.getConfig` / `setConfig` |
| PTZ pan/tilt | ✅ | RPC2 `ptz.start`/`ptz.stop` (shipped as buttons) |
| PTZ presets | ✅ | via ONVIF (shipped: recall select + save button); not via RPC2 |
| Siren / light **on detection** | ✅ | `AlertMode` table |
| Reboot | ✅ | RPC2 `magicBox.reboot` |
| Two-way audio / talk-back | ❌ | Tencent XP2P cloud relay, per-device token from cloud |
| Manual "one-key" alarm (siren now) | ❌ | Aliyun IoT cloud RPC `oneKeyAlarm` → `StartManualAlert` |
| Motion / person / vehicle **events** | ❌ | Only reported to the cloud; ONVIF PullPoint stays silent |

The cloud-bound three are *actions signalled through the vendor cloud*, not stored
config, so there is nothing to `setConfig`. Details and evidence: see
[firmware-findings.md](firmware-findings.md) and the memory `local-control-limits`.
For events, run motion detection on the RTSP stream in Frigate / Surveillance Station.

## Transport

- JSON-RPC over **HTTPS on /RPC2**, Dahua-style. Login `global.login`
  (base64 password), session cookie `SESSION`.
- Firmware TLS is broken for modern browsers: RSA-1024 self-signed cert, rejects
  TLS 1.3, no RFC 5746 secure renegotiation. `pytenda` caps at TLS 1.2 and allows
  legacy renegotiation (`legacy_tls_context`). **The web UI is practically
  unreachable from normal browsers** — the integration replaces it.
- Ports (`PortCfg`): https 443, rtsp 554, server 8000 (XP2P), webSockets 9002.

### Session fragility (important for polling)

The camera **drops the whole session** when `getConfig` is called with certain config
names (observed: `Onvif`, `VideoImageControl`, `Record`, `Snap`, `Ptz*`), not just
failing that one call. "Good" names (the ones below marked ✅) are safe to read in
sequence. Consequence for the integration: only read known-good tables per poll, and
re-login on session loss (already handled by `Session`, throttled to 60 s). When
adding a new table in Phase 2, verify it does not poison the session before shipping.
The backup script works around this by logging in fresh every 8 reads.

## Config tables (confirmed on .42)

✅ = safe to read, exists. Writable means the web UI writes it, so a read→write round
trip is lossless (verify each on a real camera before shipping a write entity).

| Table | Role | Writable fields of interest |
|---|---|---|
| `NightVision` ✅ | night mode, light | `Mode`, `WhiteBrightness`, `InfraredBrightness` |
| `MotionDetect` / `MotionDetectWeb` ✅ | detection | `enable`, `detectSettings.{sensitive,humanDetectEnable,carDetectEnable}` |
| `AlertMode` ✅ | siren + light alarm | `AuidoAlert.{Enable,AudioType,AlertTimes,AlertType}`, `LightAlert.*` |
| `BlindDetectWeb` ✅ | tamper detection | `enable`, sensitivity |
| `VideoColor` ✅ | image | list→`[0].table.{Brightness,Contrast,Saturation,Sharpeness}` + Night/NormalOptions |
| `VideoInOptions` ✅ | exposure / day-night | list; fill-light mode, day/night delay |
| `VideoWidget` ✅ | OSD overlay | list→`[0].{ChannelTitle,TimeTitle,...}` (on-screen title/time) |
| `Encode` ✅ | stream encode + audio | `MainFormat`/`ExtraFormat` lists with `Audio`,`AudioEnable`,`Video`,`VideoEnable` |
| `AudioOutputVolume` ✅ | speaker volume | `{AudioOutputVolume: [0..100]}` |
| `AudioInputVolume` ✅ | mic volume | `{AudioInputVolume: [0..100]}` |
| `NTP` ✅ | time sync | `Enable`, `Address`, `Port`, `TimeZone`, `UpdatePeriod` |
| `AutoMaintain` ✅ | auto reboot | schedule fields |
| `General` ✅ | device info (read) | `machineModel`, `softVersion`, `hardVersion`, `machineSN` |
| `SDCard` ✅ | storage state (read) | `StorageDeviceState`, `TotalSpace`, `FreeSpace` |
| `RTSP` ✅ | rtsp service | enable / port |
| `PortCfg`, `Security` ✅ | ports, service switches (read) | `SSHenable`, `onvif`, `rtsp` toggles |

Names that exist but **poison the session** (read in isolation only): `Onvif`,
`VideoImageControl`, `Record`, `RecordMode`, `Storage`, `Snap`, `PtzPreset`,
`PtzAutoMovement`, `Locales`, `DST`, `Network`. `WLan` returns a clean "not present".

## Write findings (verified on .42, 2026-11-28)

Live read→write→restore tests, each value put back afterwards:

| Field(s) | Table | Result |
|---|---|---|
| Brightness, Contrast, Saturation, Sharpeness | `VideoColor` | ✅ writable — **shipped** |
| Name / time overlay (`EncodeBlend`) | `VideoWidget` | ✅ writable — **shipped** |
| Speaker + mic volume | `Encode` → `MainFormat/ExtraFormat[*].Audio` | ✅ writable — **shipped** (mirrored to all stream formats) |
| Time sync on/off | `NTP.Enable` | ✅ writable — **shipped** |
| Day/night brightness + contrast | `VideoColor` `NormalOptions`/`NightOptions` | ✅ writable — **shipped** |
| Frame rate, bit rate (main stream) | `Encode.MainFormat[0].Video` | ✅ writable — **shipped** |
| Anti-flicker, WDR, glare inhibition, backlight, exposure | `VideoInOptions` | ✅ writable (field-by-field) — **shipped** the first three |
| Scheduled auto-reboot (enable, hour) | `AutoMaintain` | ✅ writable — **shipped** |
| Mirror, Flip, day/night switch delay | `VideoInOptions` | ❌ these specific fields ignored (other fields in the table do write) |
| Speaker/mic volume | `AudioOutputVolume` / `AudioInputVolume` | ❌ standalone tables ignored — use `Encode` (above) |

**Per-channel write format (important).** `VideoColor` / `VideoInOptions` /
`VideoWidget` are *read* as `[{"channel": 0, "table": {...}}]` but must be *written*
as the inner dict only (`setConfig` with `table = {...}`). Sending the list envelope
makes the camera **zero every value** (observed: it blanked all `VideoColor` values;
restored from backup). The integration encodes this via `Setting.write_root`, and
`scripts/verify_writes.py` reproduces the check. Always run `scripts/backup_settings.py`
before testing writes.

## PTZ findings (verified on .42, 2026-11-28)

- **Pan/tilt works** via RPC2 `ptz.start` then `ptz.stop` with the same
  `{channel, code, arg1, arg2(speed), arg3}`. Codes `Up/Down/Left/Right` confirmed.
  Shipped as four direction buttons (`scripts/probe_ptz.py`).
- **`ptz.start` does not validate codes** — a bogus code (`NotARealCode`) also
  returns `result: true`. So a true result never confirms a code did anything.
- **Presets are not reachable over RPC2.** `ptz.getPresets` → `result: 0`
  (unavailable); `ptz.getPresetsList` → `null` (empty) even after sending
  `SetPreset`; dedicated `ptz.setPreset/gotoPreset/clearPreset` are rejected, and
  the `ptz.start` preset codes are accepted-but-ignored no-ops
  (`scripts/probe_ptz_presets.py`). Presets exist only through the firmware's
  **ONVIF** PTZ service (`SetPreset`/`GotoPreset`/`GotoHomePosition`), which the
  Home Assistant ONVIF integration already drives via the `onvif.ptz` service.

## RTSP

```
rtsp://<user>:<pass>@<ip>:554/H264?ch=1&subtype=0   # main stream
rtsp://<user>:<pass>@<ip>:554/H264?ch=1&subtype=1   # sub stream
```

Video H264, audio G.711. Already works; the integration offers an optional camera
entity (default off) so it does not double-connect when an NVR already pulls the stream.

## Integration coverage plan

- **Phase 1:** optional RTSP camera entity + options flow (enable/disable, stream pick).
- **Phase 2:** expand settings from the curated set to image (`VideoColor`), audio
  volume, OSD (`VideoWidget`), time (`NTP`), auto-maintain — each live-verified on .42.
- **PTZ:** native pan/tilt + presets via RPC2 `ptz.*` (HA has no native PTZ yet;
  ONVIF exposes only limited control).
- Out of scope (cloud-bound): talk-back, manual alarm, push events.
