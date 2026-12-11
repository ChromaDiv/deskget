# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

(The interface is a local web page shown in a native desktop window: WebView2 on Windows,
WKWebView on macOS. Window chrome, menus and dialogs follow desktop conventions.)

## Stack

Python core (segmented engine, queue manager, yt-dlp, local HTTP API) and a no-build
HTML/CSS/vanilla JS interface in `app/ui`, packaged with PyInstaller. Chosen to keep the app
small and fast to start, with no runtime for the user to install.

## Users

People on Windows and macOS who download big files often: installers, ISOs, games, video,
course material, datasets. They want downloads that finish fast, resume after a drop, and
stay organised. Many come from Internet Download Manager (paid, Windows-only) or the
browser's own download bar.

## Product Purpose

DeskGet (formerly Desk Download Manager) downloads files faster than a browser by fetching
each file over many connections at once, resumes anything that stops, and catches downloads
and videos from the browser. Free and open source, part of the MyMacLab apps (mymaclab.com)
by ChromaDiv. Success: a user switches from IDM or the browser and never thinks about a
download again.

## Positioning

IDM-class features with no price and no lock-in, on Windows and macOS. Mechanism: work-stealing
segments (a finished connection takes half of the slowest range, so no slow tail), lock-free
positional writes into one pre-allocated file (no merge step), saved progress every two
seconds (a crash resumes), and back-off instead of failure when a server throttles.

## Operating Context

Runs all day in the tray. Opened briefly: to paste a link, to confirm a download the browser
handed over, to check progress or find a finished file. Long sessions are rare; glances are
common. Often beside a browser.

## Capabilities and Constraints

- 1 to 32 connections per download, changeable while it runs; pause, resume, refresh an
  expired link without losing bytes; checksum check (SHA-256, SHA-1, MD5, SHA-512).
- Queues with their own limit and a weekly schedule; an action when done (quit, sleep, shut
  down); per-download and global speed limits.
- Categories with their own folders; site grabber; batch links from patterns; clipboard
  watching; drag and drop.
- Video and audio from YouTube and other sites through yt-dlp, with a quality picker;
  ffmpeg fetched on demand for HD.
- Chrome and Edge extension with a native helper: browser downloads open a confirm dialog.
- One instance; tray icon; start with the system.

## Brand Commitments

- Name: DeskGet. Family: MyMacLab (Desk Remote, DeskReach). Maker: ChromaDiv.
- The MyMacLab site uses a near-black ground, a lime accent (#dafa9c) and Manrope.
- Plain, direct copy: a verb and an object on every button.

## Evidence on Hand

Engine tests against a local server (segmentation, stealing, resume, throttling, dropped
connections, checksums). No user counts, reviews or benchmarks against IDM yet: do not invent
any.

## Product Principles

1. Speed you can see: the connections and their progress are shown, not hidden.
2. Never lose a byte: every stop is resumable, every failure says what to do next.
3. Quiet by default: it lives in the tray and asks only when a choice is the user's.
4. Familiar to IDM users, calmer than IDM.
