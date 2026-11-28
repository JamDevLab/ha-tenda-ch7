# Tenda CH7: local Home Assistant control, no cloud

<img src="brands/icon.svg" alt="Tenda CH7 logo" width="84" align="right"/>

[![Validate](https://github.com/JamDevLab/ha-tenda-ch7/actions/workflows/validate.yaml/badge.svg)](https://github.com/JamDevLab/ha-tenda-ch7/actions/workflows/validate.yaml)
[![Tests](https://github.com/JamDevLab/ha-tenda-ch7/actions/workflows/test.yaml/badge.svg)](https://github.com/JamDevLab/ha-tenda-ch7/actions/workflows/test.yaml)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz)
[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](LICENSE)

A Home Assistant integration that controls Tenda CH7 pan/tilt cameras (HW V1.0,
firmware V21.5.2.12) on the local network, with no vendor cloud, no app account and no
internet access. It is built on a small stdlib-only library (`pytenda`) that speaks the
camera's `/RPC2` JSON-RPC interface.

## Status

Working. Every control it ships was tested on a real camera by writing a value, reading
it back, and restoring it. Controls the camera ignores, and anything that only works
through the vendor cloud, are left out. See [docs/capabilities.md](docs/capabilities.md)
for the full map of what is reachable locally and what is not.

## What you get

- Night vision mode (Infrared / Full color / Smart), white-light and IR brightness
- Motion detection on/off, human / vehicle detection, sensitivity
- Sound alarm and light alarm: on/off, sound type, repeat count
- "Sound / light alarm on detection" (the web UI's linkage checkboxes)
- Image: brightness, contrast, saturation, sharpness, plus separate day and night
  brightness and contrast
- Exposure: anti-flicker, wide dynamic range, glare inhibition
- Main-stream encoding: frame rate and bit rate
- Speaker and microphone volume; name and time overlay on the video; NTP on/off
- PTZ: pan/tilt buttons, preset recall as a dropdown, a save-preset button, and a
  `tenda_ch7.remove_preset` service. Presets go through ONVIF.
- Scheduled auto-reboot and a restart button
- Diagnostics: SD card status, free, total and usage, the device clock, a clock-drift
  health sensor, and a "last restart" timestamp. A downloadable diagnostics report
  (credentials redacted) is on the device page.

Video uses RTSP (`rtsp://<user>:<pass>@<ip>:554/H264?ch=1&subtype=0`, `subtype=1`
for the sub stream). The integration can add an optional camera entity for it. The
entity is off by default so it does not open a second connection to the camera when your
NVR already pulls the stream; turn it on in the integration's options.

### Not possible (cloud-bound, by camera design)

- Detection events as sensors. The camera reports them only to the cloud, and its ONVIF
  events stay silent. Run motion detection on the RTSP stream in
  [Frigate](https://frigate.video/) or your NVR instead.
- Two-way audio (Tencent XP2P relay) and the manual one-key alarm (Aliyun IoT).

## Install

### Via the Marketplace or HACS (recommended)

Home Assistant 2026.11 and later include the store as the built-in Marketplace
(*Settings > Marketplace*); older versions use the separate HACS add-on. The steps are
the same:

1. Open *Settings > Marketplace* (or *HACS*), then its ⋮ menu, Custom repositories, and
   add `https://github.com/JamDevLab/ha-tenda-ch7` with the category Integration.
2. Install Tenda CH7 (local), then restart Home Assistant.
3. Go to *Settings > Devices & services > Add integration > Tenda CH7 (local)* and enter
   the camera IP, user and password.

### Manual

Copy `custom_components/tenda_ch7` into your HA `config/custom_components/`, restart,
then add the integration as above.

After setup, open *Configure* on the integration to turn on the optional RTSP camera
entity and choose the stream.

Note: the camera can lock the account after several failed logins. The integration never
retries a failed login on its own; it asks you to re-authenticate instead.

## Icon

The integration carries its own brand icon in `custom_components/tenda_ch7/brand/`, so
Home Assistant shows it on the integration and device pages with no extra setup. This
works on Home Assistant 2026.3 and later, which reads the icon straight from the
integration. On older versions, and in the HACS or Marketplace browse list before you
install, the icon can be missing, which does not change how the integration works.

## Reaching the camera's own web page (Firefox)

This integration makes the web page unnecessary, but you can still open it.

The firmware (V21.5.2.12) serves the page only over HTTPS; port 80 just redirects to
443. The certificate is a self-signed RSA-1024 one, the connection caps at TLS 1.2, and
it has no RFC 5746 secure renegotiation. Chrome and Edge refuse to connect because they
require RSA keys of at least 2048 bits. Firefox still accepts the smaller key, so use
Firefox:

1. Open `https://<camera-ip>` in Firefox.
2. On the certificate warning, choose Advanced, then Accept the Risk and Continue.
3. If Firefox still fails with an SSL error, open `about:config`, set
   `security.ssl.require_safe_negotiation` to `false` and, if it exists,
   `security.tls.version.enable-deprecated` to `true`, then reload the page.
4. Log in with the camera's web credentials, the same user and password the integration
   uses.

The certificate's private key is the same in every unit's firmware, so this HTTPS gives
no real privacy; use it only on your local network. A cleaner setup is a local reverse
proxy in front of the camera: plain HTTP to the camera, proper TLS to the browser.
Details in [docs/firmware-findings.md](docs/firmware-findings.md).

## Development

```bash
python3 -m unittest discover -s tests -t .           # library tests, stdlib only
python3 -m venv .venv-ha && .venv-ha/bin/pip install pytest-homeassistant-custom-component
.venv-ha/bin/python -m pytest                         # Home Assistant tests
```

Research notes: [capabilities](docs/capabilities.md),
[firmware](docs/firmware-findings.md), [app](docs/app-findings.md),
[RPC2 and events](docs/rpc2-live.md). The vendor firmware and APK files are not part of
this repository.

This project was developed with the help of AI tooling.

## License

AGPL-3.0-or-later. Not affiliated with Tenda.
