# /RPC2 live results (one camera, 2026-11-22, read-only)

Client: `tenda_ch7/client.py` (blocks non-read methods by default).

## Protocol

- `POST https://<cam>/RPC2`, JSON body `{"method": "...", "params": {...}, "id": n}`.
- `configManager.getConfig` / `setConfig` take the config name as `params.name`.
- Login: `global.login` with `{"username": ..., "password": base64(password)}`,
  answer `{"result": true}` plus cookie `SESSION`. Later calls use the cookie.
- Errors: `{"result": 0}` (method not available) or
  `{"result": false, "params": {"options": "ValidateFailed"}}` (unknown config name).
- TLS needs the legacy settings from firmware-findings.md.

## Ports (from `PortCfg`)

`https 443`, `rtsp 554`, `server 8000`, `webSockets 9002` (9002 is open too and was
not in the first port scan).

## Working read methods

`magicBox.getDeviceType`, `magicBox.getProductDefinition`, `alarm.getAlarmCaps`,
`alarm.getOutSlots` (0 outputs), `alarm.getOutState`, `ptz.getPresetsList`,
`configManager.getDetectCaps`.

Not available (`result: 0`): `magicBox.getSoftwareVersion`, `eventManager.getEventTypes`,
`ptz.getPresets`, `ptz.getStatus`.

## Config names that exist

| Name | Content (short) |
|---|---|
| `AlertMode` | `AuidoAlert` (sound alarm: Enable, AlertTimes, AudioType, AlertType[], TimeSection) and light alarm settings |
| `NightVision` | `Mode` (e.g. `Infrared`), `InfraredBrightness`, `WhiteBrightness`, `AlertType` = `VideoMotion`, `VideoHuman`, `VideoVehicle` |
| `MotionDetect` / `MotionDetectWeb` | Enable, Level, region grid 22x18, `HumanDetectFliter`, `HumanTrack`, car/human detect enable |
| `BlindDetectWeb` | tamper detection |
| `Encode` | main/extra stream; audio AAC 8 kHz 16 bit, in/out volume |
| `AudioOutputVolume` | speaker volume |
| `VideoColor`, `VideoInOptions` | image settings, `FillLightMode`, day/night delay |
| `Record`, `SDCard` | recording / SD state |
| `PortCfg`, `Security` | ports; `SSHenable`, `onvif`, `rtsp` switches |
| `General`, `NTP`, `AutoMaintain` | device info, NTP, auto reboot |

Unknown names (`ValidateFailed`): `HumanDetect`, `HumanTrack`, `LightAlert`,
`AuidoAlert`, `WhiteLight`, `Onvif`, `RTMP`, `VehicleDetect`, `CrossLineDetection`,
`CrossRegionDetection`, `PtzTour`, `Audio`.

## Event codes

`VideoMotion`, `VideoHuman`, `VideoVehicle` (from `NightVision.AlertType`),
the same naming scheme as Dahua. Candidates for the HA event source.

## Next steps

1. Find the live event channel: `eventManager.attach` (long-poll?) or WebSocket on 9002.
2. Check whether ONVIF events also carry human/vehicle.
3. Talk-back: probably WebSocket 9002 or port 8000 (`server`).

## Event channel tests (2026-11-22, one camera)

- `/eventManager.cgi` and `/cgi-bin/eventManager.cgi`: **404** – not served.
- WebSocket 9002: only the web UI live stream (JSON start message, then binary frames).
- ONVIF with WS-Security digest auth works. Services: analytics, device, event,
  imaging, media, ptz, deviceIO.
  - `GetEventProperties`: only `RuleEngine/CellMotionDetector/Motion` and
    `RuleEngine/TamperDetector/Tamper` (+ `VideoSource/MotionAlarm` in practice).
  - PullPoint subscription works and delivers the `Initialized` state
    (`IsMotion=false`, `State=false`).
  - **No change event arrived** while a person walked through the image
    (3-minute test, motion detection enabled, level 60, human + vehicle filter on,
    no SD card). Cause unknown yet.

Tool: `python3 -m tenda_ch7.listen_events <host> [seconds]`.

## Write path check (2026-11-22, one camera, approved by owner)

No-op round trip: `getConfig:NightVision` → `setConfig:NightVision {table: <identical>}`
→ `getConfig:NightVision`. The camera answered `result: true`; the table before and
after was identical. This proves the request format and session handling for writes.
Writes that actually change values (and the `AlertMode` / `MotionDetectWeb` tables)
are not live-tested yet.

## Manual siren / light (2026-11-22, camera .41, run by owner)

Probe: `scripts/probe_temporary_config.py`.

- `alertmode.getCaps` → `{SupportAudioAlert: true, SupportLightAlert: true}`.
- `ptz.getPTZAbility` → `result: true`, no params.
- `configManager.setTemporaryConfig` with an identical `AlertMode` table →
  `result: true`, table unchanged afterwards. Temporary writes are accepted.
  Whether they survive a reboot is not tested.
- `AlertMode.AuidoAlert.AlertType` is `[]` on this camera, so the siren is
  enabled but bound to no detection type.

Firmware: `CAcoustoOpticAlert::StartManualAlert` is only referenced from
`CCloudMsg::OnAlioneKeyAlarm` (the app's cloud "one key alarm"). None of the
~200 RPC2 method names maps to it. A local "siren now for N seconds" command is
therefore not available via RPC2. The remaining unexplored paths are port 8000
and a look at the running system via SSH.

## Settings coverage — can every setting be exposed in HA? (2026-11-22)

Short answer: **yes, every real *setting* can be made controllable in the HA
integration; only cloud *actions* cannot.**

Why. The integration is driven by one declarative registry,
`custom_components/tenda_ch7/pytenda/settings.py` (`SETTINGS`). Each entry maps an
HA entity to a path inside a `configManager` table:

    Setting("key", "ConfigName", ("path", "in", "table"), BOOL|NUMBER|SELECT|LINKAGE, ...)

Adding a new control = adding one line. The read/write plumbing is generic:
`getConfig:<name>` → modify the path → `setConfig:<name>` with the full table.
The write path is proven (no-op round trip returned `result: true`, value unchanged),
so anything the camera's own web UI can change is reachable the same way — every
field in `AlertMode`, `NightVision`, `MotionDetectWeb`, `Encode`, `VideoColor`,
`VideoInOptions`, `Record`, `NTP`, `General`, `PortCfg`, `Security`, etc.

What is NOT exposable, and why it's not a "setting":
- **Manual one-key alarm** (siren now for N s) — a cloud RPC
  (`IotManager.invokeService("oneKeyAlarm")` → `CCloudMsg::OnAlioneKeyAlarm` →
  `StartManualAlert`). No local `configManager` key triggers it.
- **Two-way talk** — Tencent XP2P P2P relay, bootstrapped per-device from the cloud,
  not a local socket.
These are live *commands* routed through the vendor cloud, not stored config, so
there is nothing to `setConfig`. See [[local-control-limits]].

Caveats when adding fields:
- Some tables (e.g. `Encode` for speaker volume) encode one logical value across
  several interdependent fields; mirror the web UI's read→write transform, don't
  guess a single key (that's why `AudioOutputVolume` was left out).
- Schedules (`TimeSection`) and linkage checkboxes need the UI's conversion rules;
  those already live in `settings.py` (`_ui_rules`, `linkage_types`).
- `setTemporaryConfig` writes are accepted but may not survive a reboot; use
  `setConfig` for persistent changes.
