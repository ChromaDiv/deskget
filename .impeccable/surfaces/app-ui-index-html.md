---
version: 1
slug: "app-ui-index-html"
primary_target: "app/ui/index.html"
related_targets: []
---

# Surface: DeskGet main window (app/ui/index.html)

Mode: Operate. Desktop app window (WebView2 / WKWebView), 940x600 minimum, 1320x840 default.
Task: add a link, confirm a browser hand-off, watch progress, find a finished file, manage queues.
Constraints: no build step, vanilla JS, system-native affordances, dark and light themes.
Confirmed (user, 2026-12-11): system fonts (Segoe UI Variable / SF Pro); Simple mode = clean list (icon, name, one thin bar, size, speed, time left; no details panel, per-connection bars or graph; quieter sidebar); new installs open in Simple; Full mode is one toolbar switch away. Copy is plain and short; no metaphors.

## Direction contract

THESIS: DeskGet as a first-party Windows 11 app: Mica-layered graphite, a NavigationView rail, a command bar, and a list that reads at a glance. It refuses both the grey IDM table and the previous dispatch-desk costume.

OWN-WORLD: Fluent 2 grammar: base layer #202020-ish graphite (Mica tone) under a raised content layer with a 1px stroke and 8px top-left corner; Segoe UI Variable (SF Pro on Mac) at Fluent's type ramp (12 caption, 14 body, 20 subtitle, 28 title); 4px controls, 8px cards and dialogs; accent = DeskGet lime (#c8f26b dark, deep olive on light), shared with MyMacLab; amber retrying, red stopped. Fluent-style 16px line icons.

STORY: Opening the app shows what is downloading, how fast and how long; Add link is the one filled button; clicking a row selects it, double-click opens; Full mode adds the details pane with per-connection bars for people who want to see the engine.

FIRST VIEWPORT: Title row with app icon and name; command bar (Add link primary, Resume all, Pause all, Remove (selection-aware), separator, speed limit, Simple/Full switch, more); left NavigationView rail (All, Downloading, Finished, Stopped; Categories; Queues) with accent pill on the selected item; content layer holding the list. Full mode: details pane right. Status bar: total speed, free space, when-done.

FORM: seed: none (pinned) — world: "make app look prettier wd new design language of windows while keeping in mind our other apps"; first surface: "we need to add a simpler mode that when selected it will give a cleaner look to our app", with the user's confirmed answers (2026-12-11): Simple = clean list (icon, name, one thin bar, size, speed, time left; no details panel, per-connection bars or graph; quieter sidebar), new installs open in Simple. The earlier roll's hand (seed:fd28323cd3889eb7, the dispatch-desk world) is set aside by this pin.

Signature move: the per-connection segmented bar, kept only in Full mode and the details pane; Simple mode uses Fluent's 3px rounded progress bar. Motion: Fluent timings, 83-167 ms, nothing on load.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
