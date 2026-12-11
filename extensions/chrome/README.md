# DeskGet browser extension

Sends downloads from Chrome, Edge and Brave to [DeskGet](https://github.com/ChromaDiv/deskget), with a confirm window before anything is taken from the browser.

## Install

DeskGet registers the browser helper by itself each time it starts (per user, no admin rights), and keeps a copy of this extension in its own folder.

1. Open DeskGet's **Settings › Browser** and click **Show the extension folder**.
2. Open `chrome://extensions` (Edge: `edge://extensions`) and turn on **Developer mode**.
3. Click **Load unpacked** and pick that folder.

The manifest carries a fixed key, so the extension always has the ID `kjlfklnpnibkjgpaicpjfjklagdahmng`, the one the helper allows.

## What it does

- **Hand-off:** a download the browser starts is paused, sent to DeskGet, then cancelled in the browser once DeskGet has it. If DeskGet can't take it, the browser's download carries on as if nothing happened.
- **Which downloads:** the file types, minimum size and skipped sites come from DeskGet's **Settings › Browser**, read again every five minutes.
- **Logins:** the site's cookies go with the link, so downloads behind a sign-in work.
- **Right-click:** "Download with DeskGet" on links, on video and audio, and "Grab files from this page".
- **Video:** a small button on a playing video sends its page to DeskGet's video downloader. Nothing downloads by itself unless you turn that on in the popup.
- **Popup:** turn the hand-off on or off, and see whether DeskGet is running.

## Files

| File | Job |
|---|---|
| `manifest.json` | Manifest V3, permissions, the fixed key |
| `background.js` | Download hand-off, right-click menus, cookies, talking to the helper (`com.desk.dm`) |
| `content.js` | The button on playing videos |
| `popup.html`, `popup.css`, `popup.js` | The toolbar popup |

## When it doesn't connect

- The popup says DeskGet isn't reachable: start DeskGet once, so it registers the helper, then reload the extension.
- The helper writes a log to `browser-helper.log` in DeskGet's data folder (`~/.desk-dm`).
