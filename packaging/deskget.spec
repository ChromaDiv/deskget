# PyInstaller spec for DeskGet. Build from the repository root:
#   pyinstaller packaging/deskget.spec --noconfirm
import sys
from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = SPECPATH + "/.."
IS_MAC = sys.platform == "darwin"
VERSION = open(ROOT + "/app/__init__.py").read().split('__version__ = "')[1].split('"')[0]

datas = [(ROOT + "/app/ui", "app/ui"), (ROOT + "/extensions/chrome", "extension")]
binaries = []
hidden = collect_submodules("app") + ["pystray._win32" if sys.platform == "win32" else "pystray._darwin"]
for pkg in ("yt_dlp", "yt_dlp_ejs", "webview"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hidden += h

a = Analysis([ROOT + "/run.py"], pathex=[ROOT], datas=datas, binaries=binaries, hiddenimports=hidden,
             excludes=["tkinter", "PySide6", "PyQt5", "PyQt6", "matplotlib", "numpy"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="DeskGet", console=False,
          icon=ROOT + ("/packaging/icon.icns" if IS_MAC else "/packaging/icon.ico"),
          version=None, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="DeskGet", upx=False)
if IS_MAC:
    app = BUNDLE(coll, name="DeskGet.app", icon=ROOT + "/packaging/icon.icns", bundle_identifier="com.mymaclab.deskget",
                 info_plist={"CFBundleShortVersionString": VERSION, "CFBundleVersion": VERSION,
                             "CFBundleDisplayName": "DeskGet", "NSHighResolutionCapable": True,
                             "LSMinimumSystemVersion": "11.0", "LSUIElement": False})
