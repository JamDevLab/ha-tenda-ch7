# Tenda Security app 2.0.18 – static analysis

Source: `com.tenda.security_2.0.18.xapk` (base + `config.arm64_v8a` + `config.xhdpi`),
decompiled with JADX 1.5.7. Paths are relative to the JADX `sources/` folder.

## Summary

The app has **no local control path**. Everything is brokered by a cloud:
Alibaba IoT / Link Visual (Aliyun devices) or Tencent IoT Video XP2P (Tencent
devices, iotId contains `/`). No `/RPC2`, ONVIF client or RTSP URL exists in the
Tenda code. The app is therefore useful as a *feature map* (which settings exist),
not as a protocol reference for local use.

## Connection model

- Aliyun: live view, talk and commands by `iotId` via native `liblvmedia.so`.
- Tencent XP2P: P2P tunnel with cloud token
  (`/td/td-device-api/se-device/p2pToken/get/v1`); the library has
  `startLanService` / `getLanUrl`, but the app never calls them.
- LAN code only for pairing (Aliyun `LocalDeviceMgr` discovery, SoftAP provisioning).

## Talk-back

- `com/tenda/vcsdk/interal/player/TDLiveIntercom.java:99` –
  `LVLiveIntercom(..., AUDIOPARAM_MONO_8K_G711A)` → **G.711 A-law, 8 kHz, mono**,
  signaling via Aliyun cloud.
- Tencent path: AAC 8 kHz in FLV via `XP2P.dataSend`.
- CH7 uses "DoubleTalk" (full duplex) mode.

## Cloud property / service identifiers (feature map)

| Area | Identifiers |
|---|---|
| Light / siren | `TurnLight`, `LightSwitchStatus`, `AudibleAlarm{AlarmSwitch, LightSwitch}`, `LightAlarm{...}`, `SoundLightAlarmConfig{...}`, service `oneKeyAlarm(operate)` |
| Night vision | `NightVisionMode{Mode, WhiteBrightness}`, `WhiteLightBrightness`, `DayNightMode` |
| Detection | `HumanDetectConfig{...}`, `HumanTrack`, `MotionDetectSwitch`, `MotionDetectSensitivity`, `CarDetectConfig`, `RegionDetect`, `OverlineDetect` |
| PTZ | services `StartPTZAction(ActionType, Speed)`, `StopPTZAction`, `PTZCalibrate`; `PtzStation`, `GetPTZPreset`, `SetPTZCruise` |
| Audio | `DeviceInputVolume`, `DeviceOutputVolume`, `TalkBackStartEnable` |
| Streams | `Onvif{Enable, Enable_sub}`, `RTMPInfo{RTMPEnable, RTMPURL, RTMPKey}` |

Firmware counterparts (from `Kylin`, see firmware-findings.md): `AlertMode`,
`AuidoAlert`, `LightAlert`, `NightVision`, `HumanDetect`, `HumanTrack`.

## ONVIF toggle

`com/tenda/security/activity/live/setting/SettingPresenter.java:1940` –
`setOnvif` sets cloud property `Onvif = {Enable, Enable_sub}`. The toggle is shown
only if `FunctionSet.SupportDualOnvifSwitch == 1`. There is no RTSP toggle and no
ONVIF/RTSP credential field in the app.

## Consequences for local use

1. Local control must use the camera's own interfaces: ONVIF, RTSP, `/RPC2`.
2. Talk-back: the local path in `Kylin` (`CDevNetAudioTalk`) must be found in the
   firmware; the app gives no hint. Expected audio format: G.711A 8 kHz mono.
3. `RTMPInfo` is an alternative local stream path (camera pushes RTMP to a local
   server, e.g. go2rtc/MediaMTX) – needs the cloud once to configure, unless
   `/RPC2` exposes it too.
