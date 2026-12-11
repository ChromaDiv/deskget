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

## Direction contract

THESIS: A download is a consignment in transit. The window is a dispatch desk where every file shows its route and its connections at work; it refuses the category's grey table with a thin green bar.

OWN-WORLD: Near-black dispatch ground (#0e0f10) with a cooler rail; thermal-label off-white for the selected consignment's label in light parts; MyMacLab lime (#dafa9c) only on live transfers and things you can press; amber for retrying, a muted red for stopped. Manrope throughout, tabular figures for sizes, speeds and times; tracking codes and byte counts in a monospaced numeral face. Square-ish 8px corners, hairline rules, dense 44px rows.

STORY: The user sees at once what is moving, how fast and when it lands; pastes a link and sees the file's name, size and resumability before starting; finds a finished file in one click; trusts that nothing stops without saying what to do next.

FIRST VIEWPORT: Top bar: app mark, Add link (primary), search, Pause all / Resume all, speed-limiter switch, more menu. Left rail: Downloads filters with counts, Categories, Queues. Centre: the download list (icon, name, waybill strip, size, speed, time left, status). Right: the selected consignment's label: tracking timeline, connection bands at full size, details and actions. Footer strip: total speed with 90-second graph, free disk space, after-all action.

FORM: Waybill and parcel tracking, position 3 of my ordered list (departure board, loom warp, waybill, manifest, multitrack lanes, tank gauge, rail timetable). seed:fd28323cd3889eb7

Raises: from warm consumer app: the one bright colour is always something live or pressable. From gate board: a changed row moves in place and stays marked until seen. From transit diagram: focus the chosen consignment while the list keeps its context. From catalog sleeve: one plot (the speed graph) owns its field, unlabelled clutter removed.

Signature move: the waybill strip. Each download's progress bar is drawn from its real segments: one band per connection range, filled to its position, live bands lit, stolen splits visible; the label panel shows the same strip large with per-connection rows.

Motion: 150-220 ms state transitions; rows rerank in place (FLIP); band fill eases; completed rows hold a lime edge until selected. Reduced motion: no movement, instant state.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
