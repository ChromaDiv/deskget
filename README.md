<div align="center">

<img src="docs/images/window-dark.png" alt="DeskGet's window in Full view: downloads in a list, each with a bar split into its connections, and the selected download's details with per-connection progress" width="100%">

# DeskGet

**A fast, free download manager for Windows and macOS.**<br>
Every file over up to 32 connections at once, and anything that stops picks up where it left off.

[![Latest release](https://img.shields.io/github/v/release/ChromaDiv/deskget?label=release&color=9bd225)](https://github.com/ChromaDiv/deskget/releases/latest)
[![CI](https://img.shields.io/github/actions/workflow/status/ChromaDiv/deskget/ci.yml?label=CI)](https://github.com/ChromaDiv/deskget/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-30d158)](LICENSE)
![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4?logo=windows&logoColor=white)
![macOS 11+](https://img.shields.io/badge/macOS-11%2B-000000?logo=apple&logoColor=white)

[**Download**](#-download) · [**Features**](#-features) · [**Browser extension**](#-browser-extension) · [**Website**](https://mymaclab.com/deskget/)

<sub>by <b>ChromaDiv</b> · part of <a href="https://mymaclab.com">MyMacLab</a></sub>

</div>

---

## ✨ Why DeskGet?

- **⚡ Faster than the browser.** A browser fetches a file over one connection. DeskGet splits it across many, and when one connection finishes its piece it takes half of the slowest piece left, so the last minute doesn't crawl.
- **🔁 Nothing is lost.** Progress is saved every two seconds. A dropped connection, a sleeping laptop or an expired link costs you nothing: resume, or paste a fresh link to the same file.
- **🎬 Video too.** Save video and audio from YouTube and over a thousand other sites, choosing the quality, up to 4K.
- **🪟 A window for every download.** A link from your browser opens a small New download window to rename it, pick its folder and start it now or later. Once it starts, a progress window shows the speed, time left and every connection; double-click the download to open it again.
- **🧭 Simple or Full.** Simple view is a clean list with one bar per file. Full view splits each bar into its connections and shows every connection's progress beside the list.
- **🆓 Free and open.** No account, no ads, no tracking.

### How much faster?

Measured on a cloud server with a fast line, December 2026:

| File | One connection (curl) | DeskGet, 16 connections |
|---|---|---|
| Ubuntu 24.04.5 server ISO, 3.8 GB, releases.ubuntu.com | 66 to 79 MB/s | 85 to 121 MB/s |
| Hetzner 100 MB test file (the server allows two connections at a time) | 16 to 23 MB/s | 17 to 23 MB/s |

The gain is largest where each connection is slow: a distant server, a busy mirror, a line that caps each connection. When a server allows only a few connections, DeskGet notices, keeps the ones it's given and reads on through neighbouring pieces with them, so it's never slower than a single connection. Your own numbers depend on your line and the server.

## 📸 A look inside

<table>
  <tr>
    <td width="50%"><img src="docs/images/new-download.png" alt="The New download window: file name, size, whether it can resume, the link, category, folder and free space, with Start download and Download later"></td>
    <td width="50%"><img src="docs/images/progress.png" alt="A download's progress window: 41 percent, 17.1 MB/s, time left, a bar split into its connections and the speed graph"></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/window-light.png" alt="DeskGet in the light theme"></td>
    <td width="50%"><img src="docs/images/add.png" alt="Adding a download: name, size and whether it can resume, checked before it starts"></td>
  </tr>
  <tr>
    <td><img src="docs/images/grab.png" alt="Grab files from a page, sorted by type with sizes"></td>
    <td><img src="docs/images/settings.png" alt="General settings, including the New download, progress and finished windows"></td>
  </tr>
</table>

## 🧰 Features

| | |
|---|---|
| ⚡ **Speed** | Up to 32 connections per file, opened gradually so strict servers aren't flooded, connections that steal work from the slowest piece, mirrors checked so a wrong file can't slip in, a global and per-download speed limit, change connections while it runs |
| 🔁 **Resume** | Saved every 2 seconds, survives crashes and restarts, refresh an expired link without starting over, detects a changed file on the server |
| 🌐 **Browser** | Chrome, Edge and Brave extension with a confirm window, passes the site's cookies, keeps the browser's download if DeskGet can't take it, right-click "Download with DeskGet" |
| 🎬 **Video** | YouTube and 1000+ sites through yt-dlp, quality picker with size estimates, audio only, a button on playing videos |
| 🗂️ **Organise** | Categories with their own folders, search, sort, filters, export the list of links |
| 🕑 **Queues** | As many queues as you like, downloads at once per queue, start and stop times, days of the week |
| 🧲 **Grab** | Every file a page links to, two levels deep, sorted by type with sizes |
| 🔢 **Batch** | `img[001-120].jpg`, letters, steps, several ranges at once, or a text file of links |
| ✅ **Checks** | SHA-256, SHA-512, SHA-1 or MD5 checked when the download ends |
| 💤 **When done** | Quit, sleep or shut down when everything finishes, with a cancel button |
| 🎛️ **Comfort** | Clipboard watch, drag and drop, keyboard shortcuts, dark and light themes, tray icon, start with your computer |

## 📦 Download

| System | File |
|---|---|
| **Windows 10 and 11** | [DeskGet-windows-x64-setup.exe](https://github.com/ChromaDiv/deskget/releases/latest/download/DeskGet-windows-x64-setup.exe) (installs for you only, no admin rights) or the [portable zip](https://github.com/ChromaDiv/deskget/releases/latest/download/DeskGet-windows-x64-portable.zip) |
| **Mac with Apple silicon** | [DeskGet-macos-arm64.dmg](https://github.com/ChromaDiv/deskget/releases/latest/download/DeskGet-macos-arm64.dmg) |
| **Mac with Intel** | [DeskGet-macos-x86_64.dmg](https://github.com/ChromaDiv/deskget/releases/latest/download/DeskGet-macos-x86_64.dmg) |

Checksums are in [SHA256SUMS.txt](https://github.com/ChromaDiv/deskget/releases/latest/download/SHA256SUMS.txt).

> **Mac:** DeskGet isn't notarized by Apple yet. The first time, right-click DeskGet in Applications and choose **Open**.
> **Windows:** SmartScreen may say the publisher is unknown. Choose **More info**, then **Run anyway**.

## 🧩 Browser extension

DeskGet registers its browser helper by itself when it starts (per user, no admin rights). Then, once:

1. Open DeskGet's **Settings › Browser** and click **Show the extension folder**.
2. In Chrome, Edge or Brave open `chrome://extensions` (Edge: `edge://extensions`) and turn on **Developer mode**.
3. Click **Load unpacked** and pick that folder.

Downloads you start in the browser now open DeskGet's confirm window. Turn the hand-off off from the extension's popup at any time.

## 🛠️ Run from source

```bash
git clone https://github.com/ChromaDiv/deskget.git
cd deskget
pip install -r requirements.txt
python run.py
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the layout of the code and how to run the tests.

## 🔒 Privacy and security

DeskGet has no account and sends nothing anywhere except the downloads you ask for. Its window talks to its core only on your own computer, with a token made at each start. Details in [SECURITY.md](SECURITY.md).

## 📜 License

[MIT](LICENSE) © ChromaDiv. Video support uses [yt-dlp](https://github.com/yt-dlp/yt-dlp) and its [challenge solver](https://github.com/yt-dlp/ejs) (Unlicense), for YouTube the [Deno](https://deno.com) runtime (MIT), and for joining HD video and sound [FFmpeg](https://ffmpeg.org) (LGPL/GPL); Deno and FFmpeg are downloaded separately, when first needed.
