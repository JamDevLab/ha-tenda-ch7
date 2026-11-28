# Tenda CH7 firmware V21.5.2.12 – static analysis

Source: `US_CH7V1.0xs_V21.5.2.12_en+cn_TDC01(TDE01).bin` (HW V1.0, chip `XS_7302`,
sensor `OS04L10`). All findings are static (no device contacted yet).

## Image layout

| Offset / part | Content |
|---|---|
| 0x000–0x1FF | Tenda header (`TD0101XS_7302`, version string) |
| 0x200– | ZIP archive, first local header magic `PK` replaced by `ZL` |
| `Install` | burn script: boot, kernel, rootfs, user, web, custom |
| `*-x.squash.img` | 64-byte uImage header + **JFFS2** (not SquashFS despite the name) |

Extraction: patch `ZL\x03\x04` → `PK\x03\x04`, unzip, strip 64 bytes, `jefferson`.

Main application: `user/bin/Kylin` (ARM, uClibc). Web UI: Vue app in `web/`.

## Capabilities (`custom/ProductDefinition`)

White light, alert light, human and vehicle filter, PTZ (6 presets, tour),
talk-back, main stream up to 2560x1440, sub stream 640x360.

## Local interfaces found

### RTSP
`rtsp://<ip>:<port>/H264?ch=1&subtype=0|1` (main / sub). Already in use.

### ONVIF (in `Kylin`)
- Device, Media (v1 + v2), PTZ, Imaging, DeviceIO, Events.
- PTZ: `ContinuousMove`, `Stop`, `GetPresets`, `GotoPreset`, `SetPreset`, `GotoHomePosition`.
- Events: PullPoint (`CreatePullPointSubscription`, `PullMessages`), topics
  `RuleEngine/CellMotionDetector/Motion`, `RuleEngine/TamperDetector/Tamper`,
  `VideoSource/MotionAlarm`. No dedicated human/vehicle topic seen.
- Audio output configuration exists, but **no RTSP backchannel**
  (`www.onvif.org/ver20/backchannel` absent) → talk-back via ONVIF/go2rtc unlikely.
- `GetSnapshotUri` present.
- Relay output methods exist (`SetRelayOutputState`); unclear if mapped to light/siren.

### JSON-RPC `/RPC2` (Dahua-style, used by the web UI)
Web UI uses: `global.login/logout/keepAlive`, `magicBox.*`, `ptz.start/stop/getPresetsList`,
`configManager.getConfig|setConfig` with names `AlertMode`, `NightVision`,
`MotionDetectWeb`, `BlindDetectWeb`, `Encode`, `VideoColor`, `VideoInOptions`,
`Record`, `SDCard`, `PortCfg`, `Network`, `NTP`, `CloudServer`, `Security`, …

`Kylin` implements more than the web UI uses, notably:
- `eventManager.attach/detach/getEventTypes/notify` → local event stream
- `alarm.getOutSlots/getOutState`, `ptz.gotoPreset/moveContinuously/tourStart/...`
- `mediaFileFind.*`, `magicBox.getRecordFileList` → SD card recordings

Event/feature names in the binary: `HumanDetect`, `HumanoidDetection`,
`VehicleDetect`, `HumanTrack`, `CrossLineDetection`, `CrossRegionDetection`,
`AuidoAlert` (sic), `LightAlert`, `NightVision`.

### Talk-back
Classes `CDevNetAudioTalk`, `NetAudioTalkManager` (local network talk) and
`CCloudTalkBack` (cloud). Transport for the local path not yet identified
(candidate: proprietary `NetStream.*` protocol). Next step: APK analysis.

### Cloud
Alibaba "Link Visual" / smartliving SDK (MQTT + WebRTC). Not usable locally.

## HTTPS certificate

`user/etc/cacert.pem` + `privkey.pem`: self-signed, **RSA 1024 bit**, valid
1970–2069, CN `www.tenda.com.cn`. Browsers reject RSA keys < 2048 bit, hence the
Firefox flag. The key pair is identical in every firmware image, so HTTPS to the
camera gives no real confidentiality. Recommendation: reach the web UI through a
local reverse proxy (HTTP to camera, proper TLS to the browser) instead of
re-flashing a new certificate.

## Open questions

1. Which ports are actually open on the device (needs LAN access).
2. Does `eventManager.attach` deliver human/vehicle events? (live test)
3. Can white light / alert light / siren be triggered on demand
   (`setTemporaryConfig`, relay output, or only via `AlertMode` on motion)?
4. Local talk-back transport (`Kylin` analysis; the app only uses cloud paths, see app-findings.md).

## APK note (2026-11-22)

The supplied `com.tenda.security.apk` is the **Uptodown store/installer app**
(`com.uptodown.*` activities, `libuptodown-native.so`), not the Tenda Security app.
It contains no Tenda code ("tenda" string hits are only `Extendable…`).
The real app APK (or XAPK/split APKs) is still needed.

## Live checks (2026-11-22, read-only, no login)

Both cameras (FW V21.5.2.12, cloud disabled, no internet):

- Open TCP ports: **80, 443, 554, 8000**. No telnet/SSH (SSH debugging is off in the web UI).
- Port 80: `302` redirect to HTTPS, except `/onvif/device_service`, which answers
  ONVIF SOAP (unauthenticated `GetSystemDateAndTime` works: NTP, TZ `CET-01:00:00`).
- Port 554: RTSP, `OPTIONS` lists DESCRIBE/SETUP/PLAY/PAUSE/GET_PARAMETER/SET_PARAMETER.
- Port 8000: open, no HTTP answer (purpose unknown, maybe web UI WebSocket or proprietary).
- Port 443 TLS quirks, each one breaks modern clients:
  1. Live certificate = firmware certificate (RSA 1024, CN `www.tenda.com.cn`).
  2. Server answers a TLS 1.3 ClientHello with `decode_error` → client must cap at TLS 1.2.
  3. No secure renegotiation (RFC 5746) → OpenSSL 3 aborts with
     "unsafe legacy renegotiation disabled".

  Working Python client settings: `maximum_version = TLSv1_2`,
  `options |= OP_LEGACY_SERVER_CONNECT`, `set_ciphers("DEFAULT@SECLEVEL=0")`,
  no certificate verification (or pin the known certificate).
  Negotiated: TLS 1.2, `ECDHE-RSA-AES256-GCM-SHA384`.

### SSH login (2026-11-22)

"SSH Debugging" in the web UI just runs `dropbear &` (string `CNetApp::onConfigInnerServer Open SSH`). Dropbear is started with no extra flags, so it authenticates against the baked-in `/etc/passwd`:

```
root:AhpGINvJObG0U:/bin/sh   (fw/fs_romfs/etc/passwd)
```

Consequences:
- The SSH login is **`root`** with the **firmware's fixed password**, NOT the web-UI password. That is why logging in with the web credentials fails.
- `AhpGINvJObG0U` is a classic 13-char DES `crypt` hash, i.e. a hard-coded XiongMai factory default shared across many devices. It is publicly documented; we do not crack it here.
- A `telnetd &` path also exists (`Open telnetd`) but is not exposed by the web toggle.

### SSH dead end + CVE-2026-19750 (2026-11-22)

The romfs root hash `AhpGINvJObG0U` is a 13-char DES `crypt` (salt `Ah`). Verified
locally that it does NOT match the common XiongMai/Mirai factory defaults
(xmhdipc, xc3511, jvbzd, hi3518, klv123/klv1234, 7ujMko0vizxv, 123456, …).

This is CVE-2026-19750: a hard-coded SSH root password in Tenda CH/CP/TC3 cameras
on the ZhiLing/Kylin OEM firmware (V21.x–V27.x; our build is V21.5.2.12). The
public writeup (github.com/howitouchyou/Tenda-Smart-Camera-Vulnerability) only
says the hash must be extracted and cracked; it does NOT publish the plaintext.

Conclusion: local root SSH needs cracking the DES hash, which we do not do here.
Manual siren trigger and local talk-back therefore stay unresolved via SSH.
Action for the owner: turn "SSH Debugging" back off on both cameras — with this
weak, shared factory hash it is the exact exposure the CVE describes.

### Port 8000 is DVRIP/Sofia — a local (non-cloud) command path (2026-11-22)

Correction to the earlier "talk-back is cloud-only" conclusion. The firmware has
TWO talk paths:
- Cloud: `CCloudTalkBack::OnTalkBackStart/Stop`, `g_Cloud_TalkBack` (Aliyun/Tencent).
- **Local DVRIP**: `../../Net/Cmds_OnAudioData.cpp` → `CmdsOnAudioData::OnOpAudioData`,
  `OnPlayAudio`, `OnStopTalk`; `CDevNetAudioTalk` ("Net audio talk");
  `SetAudioTalkConfig` writing an `AudioTalk` config. Audio is G.711A 8 kHz.

Port 8000 (PortCfg "server") answers no HTTP because it speaks DVRIP (XiongMai/Sofia
"NetSurveillance" binary protocol; strings `OnConfigDVRIP TCPPort`, `dvrip_p[..]`,
`REGISTE_REQUEST`, MD5 login). This is the protocol the app uses on the LAN, and it
carries two-way audio locally — no cloud, no firmware mod, no SSH.

`CmdsOnAudioData::OnPlayAudio` (play an .aac over the speaker) is a candidate for a
local "play a warning/siren clip" trigger. The true manual siren (`StartManualAlert`)
is still only wired to the cloud one-key-alarm.

Open-source DVRIP clients exist to build on. Untested live. Next step: a read-only
DVRIP login probe against port 8000 on .41.

### Resolved: talk & alarm are XP2P/Aliyun-brokered, not a local DVRIP port (2026-11-22)

App analysis (analysis/xapk/jadx_out) settles the port-8000 question. The DVRIP
code in the firmware is XiongMai heritage, but this product line does NOT expose it
as an open local command port. Port 8000 answers nothing to DVRIP or TLS — it is
almost certainly the Tencent XP2P service port, which needs the XP2P handshake.

How the app actually reaches the camera (no direct LAN socket in the Java at all):
- **Talk**: Tencent XP2P P2P. The app fetches per-device `xp2pInfo` from the cloud
  (`TDCloudSDK.getDeviceXp2pInfo`), then `XP2P.runSendService(id, "channel=0", true)`
  + 8 kHz audio. `XP2P.startLanServiceNative` (a LAN mode) exists in libxnet-android
  but is never called from Java.
- **One-key alarm**: Aliyun IoT `IotManager.invokeService("oneKeyAlarm", {operate})`.
  Pure cloud RPC. No `siren`/`whiteLight`/`startAlarm` command exists locally.
- Real networking is native (libxnet-android, tendavideosdk, Aliyun lvmedia); Java
  holds only JNI stubs. The `.so` files are not in the decompiled tree.

Consequence: local talk/alarm would require speaking Tencent XP2P + Aliyun IoT WITH
cloud-issued per-device credentials, i.e. emulating the cloud. Huge, fragile, needs
the camera back online. Not pursued. Earlier "port 8000 = DVRIP, build a wrapper"
lead is therefore closed.
