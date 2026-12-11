# The browser helper: a small console program Chrome/Edge start to reach DeskGet.
#   pyinstaller packaging/host.spec --noconfirm
ROOT = SPECPATH + "/.."
a = Analysis([ROOT + "/app/native_host.py"], pathex=[], excludes=["tkinter"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="deskget-host", console=True, upx=False)
