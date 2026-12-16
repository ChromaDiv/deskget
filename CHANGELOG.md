# Changelog

## Unreleased

### Changed
- ffmpeg is never downloaded without asking. When you pick a quality that needs it, the New download window says so and offers a Download ffmpeg button; Settings, Video has the same button. It now works on a Mac too (no Homebrew needed), and comes from DeskGet's own GitHub release.

### Fixed
- DeskGet crashed on every launch on a Mac. It set up its menu-bar icon away from the main thread, which macOS doesn't allow. The icon is now set up on the main thread, and quitting from it no longer stops the window loop early.
- On a Mac, the browser extension's Download button showed an error, and macOS said "Python.framework is damaged". The browser helper unpacked a copy of Python each time Chrome started it, and macOS blocks files written by programs Chrome starts. The helper is now DeskGet itself under another name, with nothing to unpack.
- On a Mac, DeskGet started from the Dock or Finder didn't see ffmpeg, Deno or Node installed with Homebrew, so high qualities and some YouTube videos failed. It now looks in Homebrew's folders too.
- On Windows, DeskGet froze for good ("Not responding") when two links arrived a moment apart, for example two videos sent from the browser quickly. Each "New download" window now opens fully before the next one starts.
- On a Mac, shortcuts were labelled Ctrl (Ctrl F, Ctrl+V and so on). They now show ⌘, which is the key they already used.
- After a crash, DeskGet's video helper kept running on its own for up to half an hour, and a download it was running carried on unseen. The helper now notices the app has gone, pauses any download, and exits.

## 2.1.3

### Added
- Pressing Download on a video in the browser opens a list of its qualities, with sizes, right on the video. The one you pick is already chosen in the New download window. A quality that needs ffmpeg says so; on Windows DeskGet gets ffmpeg first.

### Changed
- The quality list is quick. Once a YouTube video starts playing, the extension asks DeskGet for its qualities in the background, so the list is usually ready when you press Download. DeskGet also keeps its video helper started and ready, which saves about four seconds on Windows, and skips a list from YouTube that the menu doesn't need. Checking ahead never starts DeskGet if it's closed.
- The percentage never goes back while a download runs, in the main list and in the progress window.

### Fixed
- While a YouTube ad played, the Download button took the ad's length and title, and short ads hid it entirely. It now always means the video the page is about, and the list says when an ad is playing.

### For troubleshooting
- If DeskGet's window stops responding for 8 seconds, where each part of the app was is written to crash.log in DeskGet's data folder.

## 2.1.2

### Fixed
- DeskGet's window could stop responding ("Not responding" on Windows) while it read or saved a YouTube video. yt-dlp now runs in a separate background process, so the window stays responsive however long a video takes, and Pause and Cancel stop it within a moment.
- YouTube videos sent from the browser extension didn't download. YouTube now hides its video links behind JavaScript puzzles that yt-dlp solves with a JavaScript runtime. DeskGet uses Deno or Node.js if your computer has one; if not, it fetches Deno (about 40 MB) the first time you save a YouTube video. You can also get it now in Settings, Video. The solver scripts are built into the app.
- Videos sent from the extension now carry your browser's sign-in for that site to yt-dlp, which gets past YouTube's "confirm you're not a bot" check and age-restricted videos. The cookies are kept in a temporary file only while the video is checked or saved.
- "Requested format is not available" on YouTube: YouTube sent no video formats because the JavaScript runtime was missing (fixed above). If the quality you picked isn't offered when the download starts, DeskGet now takes the best one the page offers instead of stopping.
- Pressing Download on a YouTube video could start a second copy of DeskGet beside a busy first one, and the two then fought over the same files and crashed. DeskGet now holds a lock, so only one copy ever runs; a second start hands its link to the first and closes. The browser helper also waits longer for a busy DeskGet before thinking it's closed, and the New download window opens without holding up the browser.
- The Download button on YouTube videos couldn't be pressed: it sat under YouTube's player layers, which took the click. It now sits on top of the player.
- While a video was being prepared, the progress bar showed a moving line that looked like progress. It now says "Getting the video ready" over a still bar, and fills with the real progress once the download starts. Picture and sound are counted together from the start, so the bar never jumps back.
- Crashes are now written to crash.log in DeskGet's data folder, so they can be looked into.
- YouTube errors are explained in plain words, with what to do next.

### Changed
- The New download window has a Quality menu for videos. A quality that needs ffmpeg says so, and on Windows DeskGet fetches ffmpeg (about 90 MB, once) before the download starts.
- The extension no longer has "Send videos as they play". A video goes to DeskGet only when you press Download on the video or in the extension's list.

## 2.1.1

### Fixed
- Windows: installing over a copy of DeskGet that was still running (in the tray, or as the browser helper Chrome and Edge keep open) stopped with "DeleteFile failed; code 5. Access is denied." Setup now closes DeskGet and its browser helper first, and so does the uninstaller. Unfinished downloads resume where they were.

## 2.1.0

### New
- **Simple view**, now the default: one line per file with a thin progress bar, size, speed and time left. Switch to **Full** in the toolbar for the details pane, each connection's progress and the speed graph. DeskGet remembers your choice.
- A new look in the Windows 11 style: layered surfaces, a navigation rail, a command bar and the system font (Segoe UI Variable on Windows, SF Pro on Mac).
- Settings is in the rail, at the bottom.
- **New download window:** a link from your browser opens a small window first, where you can rename the file, change its category and folder, check the free space, and then start it now or save it for later.
- **Progress window** for each download: a live bar, speed, time left, every connection's progress and Pause or Cancel. When the file is done it offers Open and Show in folder. Double-click an unfinished download, or choose Show progress, to open it again. Each window can be turned off in Settings.
- The app icon is MyMacLab's own artwork on a rounded tile, dark in dark mode and light in light mode. The title bar reads "DeskGet by MyMacLab".

### Changed
- Quicker motion everywhere: menus, dialogs and list reordering finish in under a fifth of a second.
- Plainer wording throughout the window and settings.
- The window no longer ships its own fonts, so it starts a little faster and the download is smaller.

## 2.0.1

### Fixed
- Mac: when DeskGet wasn't installed or couldn't start, the browser helper still reported it as started, so the extension cancelled the browser's own download with nothing to take it. The browser now keeps its download.

## 2.0.0

Desk Download Manager is now **DeskGet**, rebuilt from the engine up. Your settings, unfinished downloads and the v1 history carry over.

### New
- A new window for Windows and macOS: a list you can sort, filter and search, a label for the selected download showing its route, every connection's progress and its speed, and a live speed graph.
- The progress bar shows each connection's piece of the file, so you can see the parallel download at work.
- **Add a download** checks the link first: name, size, whether it can resume, and whether it is already in your list.
- **Browser hand-off with a confirm window**, like the big download managers. The browser keeps its download if DeskGet can't take it, and the site's cookies come along, so downloads behind a login work.
- **Video**: pick the quality (up to 4K, or audio only) with size estimates, from YouTube and over a thousand other sites. ffmpeg downloads itself on Windows when needed.
- **Grab files from a page**: finds every file a page links to (and its pages, two levels deep), sorted by type, with sizes.
- **Batch links**: `img[001-120].jpg`, letter ranges, steps and several ranges at once; or import a text file of links.
- **Queues with schedules**: start and stop times, days of the week, how many at once, and what to do when done.
- **When all finish**: quit, sleep or shut down (with a cancel button).
- Speed limiter for everything at once, and per download; connections per download can change while it runs.
- Refresh an expired link without losing what is already downloaded.
- Checksums (SHA-256, SHA-512, SHA-1, MD5) checked when a download ends.
- Clipboard watch, drag and drop, keyboard shortcuts, right-click menus, dark and light themes, tray icon, start with your computer.

### Faster and safer
- Connections that finish their piece take half of the slowest remaining piece, so the end of a download doesn't crawl on one connection.
- Each connection writes on its own; nothing waits on a shared lock.
- Progress is saved every two seconds; a crash, restart or dropped connection loses at most that.
- Servers that ask to slow down (429/503) get fewer connections, honouring Retry-After.
- Servers that claim to support ranges but don't are detected, and the download restarts on one connection instead of producing a broken file.
- Fixed a v1 bug where a dropped connection could let two connections write the same piece at the wrong place, corrupting the file.
- Servers that hang up on unknown clients, or refuse a browser identity with 403, get a plain identity and a second try.
- Connections open gradually (4 at first, more each second while all are receiving), so servers that limit connections or requests aren't flooded and blocked.
- One request reads on through neighbouring pieces, so servers that count requests see far fewer of them; a refusal (429) drops only the connection that got it.
- Mirror networks (download.fedoraproject.org and the like): a 404 from one bad mirror is retried instead of ending the download, and each piece is checked to come from the same file.
- The window opens in the theme it was left in, without a flash of the other one.
- A finished download's label shows how long it took.

### Browser
- The extension and the app find each other by themselves: DeskGet registers its browser helper on start (per user, no admin), and the extension has a fixed ID.
- Video auto-download is off by default; a button on the video sends it when you want it.
- Fixed links being sent twice when clicked.
