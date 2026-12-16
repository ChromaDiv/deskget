"""Run DeskGet from source:  python run.py  [--add-url URL] [--serve HOST:PORT]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__" and os.path.basename(sys.argv[0]) == "deskget-host":
    # On a Mac the browser helper is a link to this program inside DeskGet.app. A separate one-file
    # helper unpacked Python into a temp folder at start, and files a program started by Chrome
    # writes are quarantined, so macOS refused it ("Python.framework is damaged").
    from app.native_host import main as host_main
    raise SystemExit(host_main())

from app.desktop import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
