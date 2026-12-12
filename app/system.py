"""Everything that talks to the operating system: files, clipboard, power, start-up, one instance."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from typing import Optional

from .store import app_dir

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
_NO_WINDOW = 0x08000000 if IS_WIN else 0


def _run(args: list[str]) -> None:
    try:
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW, close_fds=True)
    except OSError:
        pass


def open_file(path: str) -> bool:
    if not os.path.exists(path):
        return False
    if IS_WIN:
        os.startfile(path)  # type: ignore[attr-defined]  # noqa: S606
    elif IS_MAC:
        _run(["open", path])
    else:
        _run(["xdg-open", path])
    return True


def show_in_folder(path: str) -> bool:
    folder = path if os.path.isdir(path) else os.path.dirname(path)
    if not os.path.exists(folder):
        return False
    if os.path.isfile(path):
        if IS_WIN:
            _run(["explorer", "/select,", os.path.normpath(path)])
            return True
        if IS_MAC:
            _run(["open", "-R", path])
            return True
    return open_file(folder)


# -- clipboard -----------------------------------------------------------------------------

def read_clipboard() -> str:
    try:
        if IS_WIN:
            return _win_clipboard()
        if IS_MAC:
            out = subprocess.run(["pbpaste"], capture_output=True, timeout=2)
            return out.stdout.decode("utf-8", "replace")
        for cmd in (["wl-paste", "-n"], ["xclip", "-o", "-selection", "clipboard"]):
            try:
                out = subprocess.run(cmd, capture_output=True, timeout=2)
                if out.returncode == 0:
                    return out.stdout.decode("utf-8", "replace")
            except (OSError, subprocess.TimeoutExpired):
                continue
    except Exception:  # noqa: BLE001 - a busy clipboard is not an error
        pass
    return ""


def _win_clipboard() -> str:
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetClipboardData.restype = wintypes.HANDLE
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    CF_UNICODETEXT = 13
    if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
        return ""
    if not user32.OpenClipboard(None):
        return ""
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def clipboard_seq() -> int:
    """Windows bumps a number on every copy: checking it is far cheaper than reading the text."""
    if IS_WIN:
        try:
            import ctypes
            return int(ctypes.windll.user32.GetClipboardSequenceNumber())
        except Exception:  # noqa: BLE001
            return -1
    return -1


# -- power ---------------------------------------------------------------------------------

def power_action(action: str) -> None:
    """sleep | shutdown. (quit is handled by the app itself.)"""
    if action == "shutdown":
        if IS_WIN:
            _run(["shutdown", "/s", "/t", "60", "/c", "DeskGet finished its downloads."])
        elif IS_MAC:
            _run(["osascript", "-e", 'tell application "System Events" to shut down'])
        else:
            _run(["systemctl", "poweroff"])
    elif action == "sleep":
        if IS_WIN:
            _run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
        elif IS_MAC:
            _run(["pmset", "sleepnow"])
        else:
            _run(["systemctl", "suspend"])


def cancel_shutdown() -> None:
    if IS_WIN:
        _run(["shutdown", "/a"])


class KeepAwake:
    """Stops the computer sleeping while downloads run (Windows and macOS)."""

    def __init__(self):
        self._on = False
        self._proc: Optional[subprocess.Popen] = None

    def set(self, on: bool) -> None:
        if on == self._on:
            return
        self._on = on
        try:
            if IS_WIN:
                import ctypes
                ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
                ctypes.windll.kernel32.SetThreadExecutionState(
                    ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0))
            elif IS_MAC:
                if on and self._proc is None:
                    self._proc = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
                elif not on and self._proc is not None:
                    self._proc.terminate()
                    self._proc = None
        except Exception:  # noqa: BLE001
            pass


# -- start with the system -----------------------------------------------------------------

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "DeskDownloadManager"


def app_command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "run.py"))]


def set_start_with_system(on: bool) -> bool:
    try:
        if IS_WIN:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                if on:
                    cmd = " ".join(f'"{p}"' for p in app_command()) + " --background"
                    winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, cmd)
                else:
                    try:
                        winreg.DeleteValue(k, RUN_NAME)
                    except FileNotFoundError:
                        pass
            return True
        if IS_MAC:
            plist = os.path.expanduser("~/Library/LaunchAgents/com.mymaclab.deskget.plist")
            if on:
                args = "".join(f"<string>{p}</string>" for p in app_command() + ["--background"])
                os.makedirs(os.path.dirname(plist), exist_ok=True)
                with open(plist, "w") as f:
                    f.write('<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict>'
                            '<key>Label</key><string>com.mymaclab.deskget</string>'
                            f'<key>ProgramArguments</key><array>{args}</array>'
                            '<key>RunAtLoad</key><true/></dict></plist>\n')
            elif os.path.exists(plist):
                os.remove(plist)
            return True
    except OSError:
        return False
    return False


# -- one instance --------------------------------------------------------------------------

_LOCK = None   # held for the life of the app: the OS frees it when the process ends, even on a crash


def single_instance_lock() -> bool:
    """True when this is the only DeskGet using this data folder.

    The ping in running_instance() can go unanswered while the app is busy; this lock cannot, so
    a second copy never starts beside a slow first one and fights it over the same files."""
    global _LOCK
    if _LOCK is not None:
        return True
    import hashlib
    key = hashlib.sha1(os.path.abspath(app_dir()).lower().encode()).hexdigest()[:16]
    if os.name == "nt":
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = ctypes.c_void_p
        handle = k32.CreateMutexW(None, False, f"Local\\DeskGet-{key}")
        if not handle:
            return True                      # cannot tell: carry on as before
        if ctypes.get_last_error() == 183:   # ERROR_ALREADY_EXISTS
            k32.CloseHandle(ctypes.c_void_p(handle))
            return False
        _LOCK = handle
        return True
    import fcntl
    f = open(os.path.join(app_dir(), "app.lock"), "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return False
    _LOCK = f
    return True


def instance_file() -> str:
    return os.path.join(app_dir(), "instance.json")


def write_instance(port: int, token: str) -> None:
    with open(instance_file(), "w", encoding="utf-8") as f:
        json.dump({"port": port, "token": token, "pid": os.getpid(), "started": time.time()}, f)


def clear_instance() -> None:
    try:
        with open(instance_file(), encoding="utf-8") as f:
            if json.load(f).get("pid") != os.getpid():
                return
        os.remove(instance_file())
    except (OSError, ValueError):
        pass


def running_instance() -> Optional[dict]:
    """The port and token of a DeskGet already running, if one answers."""
    try:
        with open(instance_file(), encoding="utf-8") as f:
            info = json.load(f)
    except (OSError, ValueError):
        return None
    import urllib.request
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{info['port']}/api/ping",
                                     headers={"X-DDM-Token": info["token"]})
        with urllib.request.urlopen(req, timeout=4) as r:
            if r.status == 200:
                return info
    except Exception:  # noqa: BLE001
        return None
    return None


def send_to_instance(info: dict, path: str, payload: dict) -> bool:
    import urllib.request
    data = json.dumps(payload).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{info['port']}{path}", data=data, method="POST",
                                 headers={"X-DDM-Token": info["token"], "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def notify(title: str, body: str) -> None:
    """A system notification when the window is hidden (best effort)."""
    def go():
        try:
            if IS_MAC:
                t = title.replace('"', "'")
                b = body.replace('"', "'")
                subprocess.run(["osascript", "-e", f'display notification "{b}" with title "{t}"'],
                               timeout=5)
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=go, daemon=True).start()


# -- browser helper (native messaging host) -------------------------------------------------

HOST_NAME = "com.desk.dm"                       # kept from v1 so old extensions keep working
EXTENSION_IDS = ["kjlfklnpnibkjgpaicpjfjklagdahmng"]   # fixed by the "key" in the extension manifest

_WIN_BROWSERS = [r"Software\Google\Chrome", r"Software\Microsoft\Edge",
                 r"Software\BraveSoftware\Brave-Browser", r"Software\Chromium"]
_MAC_BROWSERS = ["Google/Chrome", "Microsoft Edge", "BraveSoftware/Brave-Browser", "Chromium",
                 "Vivaldi", "Arc/User Data"]
_LINUX_BROWSERS = ["google-chrome", "chromium", "microsoft-edge", "BraveSoftware/Brave-Browser", "vivaldi"]


def host_command() -> Optional[str]:
    """The program Chrome should start to talk to DeskGet."""
    if getattr(sys, "frozen", False):
        here = os.path.dirname(sys.executable)
        name = "deskget-host.exe" if IS_WIN else "deskget-host"
        path = os.path.join(here, name)
        return path if os.path.isfile(path) else None
    # From source: a small launcher next to the settings, calling this Python.
    folder = os.path.join(app_dir(), "browser-helper")
    os.makedirs(folder, exist_ok=True)
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "native_host.py")
    if IS_WIN:
        path = os.path.join(folder, "deskget-host.bat")
        body = f'@echo off\r\n"{sys.executable}" -I "{script}" %*\r\n'
    else:
        path = os.path.join(folder, "deskget-host")
        body = f'#!/bin/sh\nexec "{sys.executable}" -I "{script}" "$@"\n'
    with open(path, "w", encoding="utf-8") as f:
        f.write(body)
    if not IS_WIN:
        os.chmod(path, 0o755)
    return path


def _host_manifest(command: str) -> dict:
    return {"name": HOST_NAME, "description": "DeskGet browser helper", "path": command, "type": "stdio",
            "allowed_origins": [f"chrome-extension://{i}/" for i in EXTENSION_IDS]}


def register_browser_host() -> bool:
    """Tell Chrome, Edge, Brave and Chromium where DeskGet's browser helper is. Per user, no admin."""
    command = host_command()
    if not command:
        return False
    manifest = _host_manifest(command)
    try:
        if IS_WIN:
            import winreg
            folder = os.path.join(app_dir(), "browser-helper")
            os.makedirs(folder, exist_ok=True)
            mpath = os.path.join(folder, f"{HOST_NAME}.json")
            with open(mpath, "w", encoding="utf-8") as f:
                json.dump(manifest, f, indent=2)
            for base in _WIN_BROWSERS:
                key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\NativeMessagingHosts" + "\\" + HOST_NAME)
                winreg.SetValueEx(key, "", 0, winreg.REG_SZ, mpath)
                winreg.CloseKey(key)
            return True
        roots = ([os.path.expanduser(f"~/Library/Application Support/{b}") for b in _MAC_BROWSERS] if IS_MAC
                 else [os.path.expanduser(f"~/.config/{b}") for b in _LINUX_BROWSERS])
        done = False
        for i, root in enumerate(roots):
            if i and not os.path.isdir(root):     # always the first (Chrome); others only if present
                continue
            folder = os.path.join(root, "NativeMessagingHosts")
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, f"{HOST_NAME}.json"), "w", encoding="utf-8") as f:
                json.dump(manifest, f, indent=2)
            done = True
        return done
    except OSError:
        return False


def browser_host_installed() -> bool:
    if IS_WIN:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _WIN_BROWSERS[0] + r"\NativeMessagingHosts" + "\\" + HOST_NAME):
                return True
        except OSError:
            return False
    root = (os.path.expanduser(f"~/Library/Application Support/{_MAC_BROWSERS[0]}") if IS_MAC
            else os.path.expanduser(f"~/.config/{_LINUX_BROWSERS[0]}"))
    return os.path.isfile(os.path.join(root, "NativeMessagingHosts", f"{HOST_NAME}.json"))


def extension_source() -> Optional[str]:
    base = getattr(sys, "_MEIPASS", None)
    candidates = [os.path.join(base, "extension")] if base else []
    candidates.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "extensions", "chrome"))
    return next((c for c in candidates if os.path.isfile(os.path.join(c, "manifest.json"))), None)


def install_extension_folder() -> Optional[str]:
    """Copy the browser extension to a stable folder the browser can load it from."""
    import shutil
    src = extension_source()
    if not src:
        return None
    dst = os.path.join(app_dir(), "browser-extension")
    try:
        with open(os.path.join(src, "manifest.json"), encoding="utf-8") as f:
            want = json.load(f).get("version")
        try:
            with open(os.path.join(dst, "manifest.json"), encoding="utf-8") as f:
                have = json.load(f).get("version")
        except (OSError, ValueError):
            have = None
        if have != want or not getattr(sys, "frozen", False):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        return dst
    except OSError:
        return None
