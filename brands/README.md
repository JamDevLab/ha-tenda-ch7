# Brand assets

`icon.svg` is the source logo for this integration.

Home Assistant does not read the icon from this repository. To get the icon shown
in the Home Assistant UI, it has to be submitted to the
[home-assistant/brands](https://github.com/home-assistant/brands) repository, under
`custom_integrations/tenda_ch7/`, as PNG files:

- `icon.png` — 256x256, transparent background, trimmed to the content.
- `icon@2x.png` — 512x512.
- `logo.png` / `logo@2x.png` — optional wordmark.

Converting `icon.svg` to PNG (needs a rasterizer such as `rsvg-convert` or Inkscape):

```bash
rsvg-convert -w 256 -h 256 icon.svg -o icon.png
rsvg-convert -w 512 -h 512 icon.svg -o icon@2x.png
```

This submission is deliberately not done yet. Until then the integration shows Home
Assistant's default icon, which does not affect how it works.
