# Icon provenance

Every DeskGet icon raster is drawn by code in this repository; no third-party artwork.

| Files | Source | Made with | Licence |
|---|---|---|---|
| `app/ui/icon-{16,32,64,128,256,512}.png`, `app/ui/icon-tray.png` | `tools/make_icons.py` | Pillow, 2026-12-11 | MIT (this project) |
| `packaging/icon-1024.png`, `packaging/icon.ico`, `packaging/icon.icns` | `tools/make_icons.py` | Pillow, 2026-12-11 | MIT (this project) |
| `extensions/chrome/icons/icon{16,32,48,128}.png` | resized from `packaging/icon-1024.png` | Pillow, 2026-12-11 | MIT (this project) |

Interface icons are inline SVG symbols in `app/ui/index.html`, drawn for this project.
Fonts: Manrope and JetBrains Mono, SIL Open Font License 1.1, self-hosted in `app/ui/fonts/`.

To redraw: `python tools/make_icons.py`.
