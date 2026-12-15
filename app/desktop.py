"""Start the app: one instance, the local server, the window and the tray icon.

    DeskDownloadManager.exe                  open the window (or bring the running one forward)
    DeskDownloadManager.exe --add-url URL    hand a link to the running app (or start it with it)
    DeskDownloadManager.exe --background     start hidden in the tray (used at sign-in)
    python run.py --serve 0.0.0.0:8765       no window: serve the interface to a browser (development)
"""
from __future__ import annotations

import argparse
import os
import sys
import threading
import time
import webbrowser

from . import __version__, system
from .core import App
from .server import UI_DIR, Server

TITLE = "DeskGet"


_CRASH_FILE = None


def _crash_log() -> None:
    """Keep a record of crashes in the data folder (crash.log): a windowed app has no console."""
    import faulthandler
    import traceback
    from .store import app_dir
    path = os.path.join(app_dir(), "crash.log")
    try:
        if os.path.getsize(path) > 1024 * 1024:
            os.replace(path, path + ".old")
    except OSError:
        pass
    try:
        f = open(path, "a", encoding="utf-8", buffering=1)
    except OSError:
        return
    faulthandler.enable(f, all_threads=True)
    global _CRASH_FILE
    _CRASH_FILE = f

    def log(kind: str, exc: BaseException) -> None:
        f.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} DeskGet {__version__} {kind}\n")
        f.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))

    sys.excepthook = lambda t, e, tb: log("error", e)
    threading.excepthook = lambda a: log(f"error in {a.thread.name if a.thread else 'a thread'}", a.exc_value)


def main(argv: list[str] | None = None) -> int:
    args_in = argv if argv is not None else sys.argv[1:]
    if args_in[:1] == ["--video-worker"] and len(args_in) > 1:
        # A yt-dlp job started by the app: no window, no single-instance check.
        from .video_worker import main as worker
        return worker(args_in[1])
    p = argparse.ArgumentParser(prog="DeskGet")
    p.add_argument("--add-url", default="")
    p.add_argument("--background", action="store_true")
    p.add_argument("--serve", default="", help="host:port to serve the interface without a window")
    p.add_argument("--home", default="", help="use this folder for settings and the list")
    p.add_argument("--version", action="store_true")
    args, _unknown = p.parse_known_args(argv if argv is not None else sys.argv[1:])
    if args.version:
        print(__version__)
        return 0
    if args.home:
        os.environ["DESKDM_HOME"] = args.home

    if not args.serve:
        running = system.running_instance()
        if running:
            if args.add_url:
                system.send_to_instance(running, "/api/external", {"url": args.add_url, "source": "command line"})
            else:
                system.send_to_instance(running, "/api/show", {})
            return 0

    if not args.serve:
        _crash_log()
        if not system.single_instance_lock():
            # Another DeskGet owns this data folder but did not answer quickly (it is busy).
            # Hand over and leave; never run two copies on the same list and settings.
            for _ in range(20):
                running = system.running_instance()
                if running:
                    if args.add_url:
                        system.send_to_instance(running, "/api/external", {"url": args.add_url, "source": "command line"})
                    elif not args.background:
                        system.send_to_instance(running, "/api/show", {})
                    break
                time.sleep(0.5)
            return 0

    app = App()
    app.start()
    if not args.serve:
        from . import video
        threading.Thread(target=video.warm, daemon=True, name="deskget-video-spare").start()

    if args.serve:
        host, _, port = args.serve.rpartition(":")
        host = host or "127.0.0.1"
        extra = {host} if host not in ("0.0.0.0", "::") else set()
        extra |= set(filter(None, os.environ.get("DESKDM_ALLOW_HOSTS", "").split(",")))
        srv = Server(app, host=host, port=int(port or 0), allow_hosts=extra,
                     token=os.environ.get("DESKDM_TOKEN") or None)
        srv.start()
        print(f"DeskGet {__version__} serving at {srv.url(host if host not in ('0.0.0.0', '::') else '127.0.0.1')}",
              flush=True)
        stop = threading.Event()
        app.on_quit = stop.set
        try:
            while not stop.wait(1):
                pass
        except KeyboardInterrupt:
            pass
        app.shutdown()
        srv.stop()
        return 0

    srv = Server(app)
    srv.start()
    system.write_instance(srv.port, srv.token)
    # Keep the browser helper registered (per user, no admin); it points at this install.
    def _browser_setup() -> None:
        system.install_extension_folder()
        system.register_browser_host()
    threading.Thread(target=_browser_setup, daemon=True, name="deskget-browser-setup").start()
    if args.add_url:
        app.external({"url": args.add_url, "source": "command line"})
    try:
        return _run_window(app, srv, hidden=args.background)
    finally:
        system.clear_instance()


def _watch_for_hangs(window) -> None:
    """If the window thread stops answering (Windows calls it "Not responding"), write where every
    thread is to crash.log, once per hang, so a freeze can be traced like a crash."""
    f = _CRASH_FILE
    if f is None:
        return
    import faulthandler

    def watch() -> None:
        time.sleep(15)                                   # let the window start
        reported = False
        while True:
            done = threading.Event()

            def ask() -> None:
                try:
                    window.evaluate_js("0")
                except Exception:  # noqa: BLE001
                    pass
                done.set()

            threading.Thread(target=ask, daemon=True, name="deskget-hang-probe").start()
            if done.wait(8):
                reported = False
            elif not reported:
                reported = True
                f.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} DeskGet {__version__} "
                        f"window not answering for 8 s; every thread:\n")
                faulthandler.dump_traceback(f, all_threads=True)
                f.flush()
                done.wait(60)
            time.sleep(3)

    threading.Thread(target=watch, daemon=True, name="deskget-hang-watch").start()


def _run_window(app: App, srv: Server, hidden: bool) -> int:
    try:
        import webview  # pywebview: WebView2 on Windows, WKWebView on macOS
    except Exception:  # noqa: BLE001
        return _run_browser(app, srv)

    tray = None
    state = {"quitting": False}
    popups: dict[tuple, object] = {}

    class JsApi:
        """Native dialogs the page asks for (pywebview exposes these as window.pywebview.api)."""

        def pick_folder(self, start: str = ""):
            res = window.create_file_dialog(webview.FOLDER_DIALOG, directory=start or "")
            return res[0] if res else ""

        def save_file(self, name: str, text: str):
            res = window.create_file_dialog(webview.SAVE_DIALOG, save_filename=name)
            path = res if isinstance(res, str) else (res[0] if res else "")
            if not path:
                return False
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            return True

        def minimize(self):
            window.minimize()

    window = webview.create_window(
        TITLE, srv.url(), width=1320, height=840, min_size=(940, 600), hidden=hidden,
        background_color="#0c0d0f", js_api=JsApi(), text_select=False)

    def show():
        app.window_visible = True
        try:
            window.show()
            window.restore()
        except Exception:  # noqa: BLE001
            pass

    def quit_app():
        if state["quitting"]:
            return
        state["quitting"] = True
        app.shutdown()
        if tray is not None and not system.IS_MAC:  # on a Mac stop() ends pywebview's loop too; the icon goes on exit
            try:
                tray.stop()
            except Exception:  # noqa: BLE001
                pass
        for win in list(popups.values()):
            try:
                win.destroy()
            except Exception:  # noqa: BLE001
                pass
        try:
            window.destroy()
        except Exception:  # noqa: BLE001
            pass

    def on_closing():
        if state["quitting"]:
            return True
        if tray is not None and app.settings["minimize_to_tray"]:
            app.window_visible = False
            window.hide()
            return False
        quit_app()
        return True

    sizes = {"offer": (640, 420), "progress": (560, 404)}

    class PopApi:
        """What a popup window may ask of its own native window."""

        def __init__(self):
            self.win = None

        def close(self):
            if self.win is not None:
                self.win.destroy()

        def resize(self, w: int, h: int):
            if self.win is not None:
                self.win.resize(int(w), int(h))

        def set_title(self, title: str):
            if self.win is not None:
                self.win.set_title(str(title)[:120])

        def pick_folder(self, start: str = ""):
            res = self.win.create_file_dialog(webview.FOLDER_DIALOG, directory=start or "")
            return res[0] if res else ""

    def open_popup(kind: str, pid: str):
        key = (kind, pid)
        if key in popups:
            try:
                popups[key].show()
                popups[key].restore()
                return None
            except Exception:  # noqa: BLE001 - it was closed; open a new one
                popups.pop(key, None)
        api_obj = PopApi()
        w, h = sizes[kind]
        url = srv.url().replace("/?", "/popup.html?", 1) + f"#{kind}={pid}"
        win = webview.create_window(
            "New download" if kind == "offer" else "DeskGet", url, width=w, height=h,
            resizable=kind == "progress", min_size=(480, 340), on_top=kind == "offer",
            background_color="#1d1e1f", js_api=api_obj, text_select=False)
        api_obj.win = win
        popups[key] = win

        def closed():
            popups.pop(key, None)
            if kind == "offer":
                app.offer_done(pid)   # closed without an answer: the link is dropped
        win.events.closed += closed
        return win

    app.on_show_window = show
    # Opened on its own thread: the browser's hand-off gets its answer at once instead of waiting
    # for the window, so a slow window never makes the browser helper think DeskGet is gone.
    # One popup at a time, each fully loaded before the next: two windows created at once froze the whole
    # app on Windows for good (WebView2), e.g. two links sent from the browser a moment apart.
    popup_lock = threading.Lock()

    def open_popup_safely(kind: str, pid: str) -> None:
        try:
            with popup_lock:
                win = open_popup(kind, pid)
                if win is not None:
                    win.events.loaded.wait(15)
        except Exception:  # noqa: BLE001 - show the link in the main window instead
            offer = app._pending.get(pid) if kind == "offer" else None
            if offer:
                app.emit("offer", offer=offer)
            show()

    app.on_popup = lambda kind, pid: threading.Thread(
        target=open_popup_safely, args=(kind, pid), daemon=True, name="deskget-popup").start()
    app.on_quit = quit_app
    window.events.closing += on_closing
    if hidden:
        app.window_visible = False

    tray = _make_tray(app, show, quit_app)
    if tray is not None:
        app.on_notify = lambda title, body: _tray_notify(tray, title, body)
        if system.IS_MAC:
            # macOS allows menu-bar items only on the main thread, which pywebview's loop owns: set the icon up
            # here and show it from that loop. tray.run() on a thread crashed the app at launch.
            from PyObjCTools import AppHelper
            tray.run_detached(setup=lambda icon: AppHelper.callAfter(setattr, icon, "visible", True))
        else:
            threading.Thread(target=tray.run, daemon=True, name="deskget-tray").start()

    _watch_for_hangs(window)
    storage = os.path.join(app.home, "webview")
    webview.start(private_mode=False, storage_path=storage, debug=bool(os.environ.get("DESKDM_DEBUG")))
    if not state["quitting"]:
        app.shutdown()
    return 0


def _make_tray(app: App, show, quit_app):
    try:
        import pystray
        from PIL import Image
    except Exception:  # noqa: BLE001
        return None
    try:
        image = Image.open(os.path.join(UI_DIR, "icon-tray.png"))
    except OSError:
        return None

    def pause_all(_icon=None, _item=None):
        app.manager.pause_all()

    def resume_all(_icon=None, _item=None):
        app.manager.resume_all()

    def limiter(_icon=None, _item=None):
        app.save_settings({"speed_limiter_on": not app.settings["speed_limiter_on"]})

    menu = pystray.Menu(
        pystray.MenuItem("Open DeskGet", lambda *_: show(), default=True),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Resume all", resume_all),
        pystray.MenuItem("Pause all", pause_all),
        pystray.MenuItem("Speed limiter", limiter, checked=lambda _i: bool(app.settings["speed_limiter_on"])),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", lambda *_: quit_app()),
    )
    return pystray.Icon("DeskDownloadManager", image, TITLE, menu)


def _tray_notify(tray, title: str, body: str) -> None:
    try:
        tray.notify(body, title)
    except Exception:  # noqa: BLE001
        pass


def _run_browser(app: App, srv: Server) -> int:
    """No native window available: open the interface as an app window in Edge or Chrome."""
    url = srv.url()
    opened = False
    if system.IS_WIN:
        for exe in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"):
            if os.path.exists(exe):
                system._run([exe, f"--app={url}"])
                opened = True
                break
    if not opened:
        webbrowser.open(url)
    stop = threading.Event()
    app.on_quit = stop.set
    app.on_show_window = lambda: webbrowser.open(url)
    try:
        while not stop.wait(1):
            pass
    except KeyboardInterrupt:
        pass
    app.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
