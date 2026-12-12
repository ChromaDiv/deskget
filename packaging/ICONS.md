# Icon provenance

The DeskGet app icon is MyMacLab's own artwork, `packaging/icon-art.png` (1024 px, supplied by the project owner, 2026-12-11). Every other icon raster is built from it by `tools/make_icons.py`, which sets the artwork on an Apple-style rounded-square tile: near-black (`icon-*.png`, tray, installer, extension) and white (`icon-*-light.png`, shown in the window's light theme), the same tiles as the other MyMacLab app icons.

| Files | Source | Made with |
|---|---|---|
| `packaging/icon-art.png` | MyMacLab artwork, supplied by the owner | n/a |
| `app/ui/icon-{16,32,64,128,256,512}.png`, `app/ui/icon-*-light.png`, `app/ui/icon-tray.png` | `tools/make_icons.py` from `icon-art.png` | Pillow, 2026-12-11 |
| `packaging/icon-1024.png`, `packaging/icon.ico`, `packaging/icon.icns` | `tools/make_icons.py` from `icon-art.png` | Pillow, 2026-12-11 |
| `extensions/chrome/icons/icon{16,32,48,128}.png` | `tools/make_icons.py` from `icon-art.png` | Pillow, 2026-12-11 |

Interface icons are inline SVG symbols in `app/ui/index.html`, drawn for this project.
Fonts: none bundled. The window uses the system font (Segoe UI Variable on Windows, SF Pro on macOS).

To redraw: `python tools/make_icons.py`.
