# Contributing to DeskGet

Thanks for helping make DeskGet better! Bug reports, ideas, docs fixes and code are all welcome.

## Ways to help

- **🐛 Report a bug:** [open an issue](https://github.com/ChromaDiv/deskget/issues/new). Include your system (Windows or macOS and version), the link if you can share it, and what you expected.
- **💡 Suggest a feature:** [open an issue](https://github.com/ChromaDiv/deskget/issues/new) describing what you want to do.
- **🧑‍💻 Write code:** see below.

For security issues, please follow [SECURITY.md](SECURITY.md) instead of opening an issue.

## Getting set up

You need Python 3.11 or later.

```bash
git clone https://github.com/ChromaDiv/deskget.git
cd deskget
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python run.py                                     # opens the window
python -m pytest -q tests                         # runs the tests (no internet needed)
```

`python run.py --serve 127.0.0.1:8790` runs DeskGet without a window and prints a link to open the interface in a browser, which is handy while working on `app/ui`.

## How it fits together

| Folder | What it is |
|---|---|
| `app/engine.py` | The downloader: one probe, then up to 32 connections that steal work from each other |
| `app/manager.py` | Queues, schedules, start/pause, what happens when everything finishes |
| `app/core.py`, `app/server.py` | The local API and live event stream the window uses |
| `app/ui/` | The interface: plain HTML, CSS and JavaScript, no build step |
| `app/video.py` | Video and audio from sites, through yt-dlp |
| `app/native_host.py` | The browser helper Chrome and Edge talk to |
| `extensions/chrome/` | The browser extension |
| `packaging/` | Installers and the release build |

## Pull requests

- Keep each pull request to one change, with a test when it touches the engine, queues or API.
- Run the tests before you push.
- Match the interface rules in [DESIGN.md](DESIGN.md): one lime for what is live or pressable, buttons say what they do.
