#!/bin/sh
# Build DeskGet for macOS on this Mac's architecture: dist/DeskGet-macos-<arch>.dmg
#   sh packaging/build-mac.sh 2.0.0
set -eu
cd "$(dirname "$0")/.."
VERSION="${1:-$(sed -n 's/^__version__ = "\(.*\)"/\1/p' app/__init__.py)}"
ARCH="$(uname -m)"
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements-dev.txt
python3 -m PyInstaller packaging/deskget.spec --noconfirm --clean
# The browser helper is DeskGet itself under another name (run.py checks it): nothing is unpacked
# at start, so macOS has nothing to quarantine when Chrome starts it.
ln -sf DeskGet dist/DeskGet.app/Contents/MacOS/deskget-host
# Not notarized: an ad-hoc signature lets it run on Apple silicon (first open: right-click, Open).
codesign --force --deep --sign - dist/DeskGet.app
dist/DeskGet.app/Contents/MacOS/DeskGet --version

STAGE="$(mktemp -d)"
cp -R dist/DeskGet.app "$STAGE/"
ln -s /Applications "$STAGE/Applications"
hdiutil create -volname "DeskGet $VERSION" -srcfolder "$STAGE" -ov -format UDZO "dist/DeskGet-macos-$ARCH.dmg"
rm -rf "$STAGE"
ls -l dist/*.dmg
