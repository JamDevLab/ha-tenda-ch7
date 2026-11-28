# Brand assets

The integration ships its own icon, so Home Assistant shows it without any
external submission.

Since Home Assistant 2026.3, a custom integration serves its own brand icon from
a `brand/` folder next to its code. Home Assistant reads it through its local
brands API and caches it on disk. The files live at:

```
custom_components/tenda_ch7/brand/icon.png      256x256
custom_components/tenda_ch7/brand/icon@2x.png   512x512
```

Both have a transparent background. No `manifest.json` entry is needed. HA may
cache the old image for a while after a change. The home-assistant/brands
repository no longer accepts icons for custom integrations.

## Sources

- `icon.svg` is the logo as shown in the README (a rounded square with a small
  margin).
- `icon-app.svg` is the full-bleed version used to render the PNGs above.

## Regenerating the PNGs

Needs a rasterizer such as `rsvg-convert` (`apt install librsvg2-bin`):

```bash
rsvg-convert -w 256 -h 256 -b none brands/icon-app.svg -o custom_components/tenda_ch7/brand/icon.png
rsvg-convert -w 512 -h 512 -b none brands/icon-app.svg -o custom_components/tenda_ch7/brand/icon@2x.png
```

The `-b none` keeps the background transparent. The text is set in Liberation
Sans (metrically compatible with Arial); install `fonts-liberation` if your
system lacks it.
