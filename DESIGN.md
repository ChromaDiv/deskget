---
name: DeskGet
description: A dispatch desk for downloads; every file shows its route and the connections working on it.
colors:
  dispatch-ground: "#0e0f10"
  dispatch-rail: "#121416"
  dispatch-surface: "#15171a"
  dispatch-raised: "#1c1f22"
  dispatch-hover: "#1a1c1f"
  dispatch-selected: "#202326"
  dispatch-line: "rgba(236, 235, 230, .07)"
  dispatch-line-strong: "rgba(236, 235, 230, .13)"
  dispatch-ink: "#ecebe6"
  dispatch-ink-2: "#a6a59f"
  dispatch-ink-3: "#85847e"
  live-lime: "#dafa9c"
  live-ink: "#10180a"
  live-soft: "rgba(218, 250, 156, .12)"
  retry-amber: "#f0b54c"
  retry-amber-soft: "rgba(240, 181, 76, .13)"
  stopped-red: "#f07a68"
  stopped-red-soft: "rgba(240, 122, 104, .12)"
  track: "#2a2d30"
  fill-done: "#6e6d68"
  fill-paused: "#8f8e88"
  thermal-paper: "#efede5"
  thermal-paper-2: "#e3e0d6"
  paper-ink: "#151514"
  paper-ink-2: "#55534d"
  paper-line: "rgba(21, 21, 20, .16)"
  paper-live-edge: "#9bd225"
  paper-error-fill: "#b93a28"
  paper-paused-fill: "#6a6862"
  paper-error-ground: "#f7ddd7"
  paper-error-ink: "#7a2214"
  scrim: "rgba(6, 7, 8, .62)"
  light-ground: "#eceeed"
  light-rail: "#e3e6e5"
  light-surface: "#fbfaf6"
  light-raised: "#ffffff"
  light-hover: "#ecebe4"
  light-selected: "#e2e4e1"
  light-line: "rgba(21, 21, 20, .08)"
  light-line-strong: "rgba(21, 21, 20, .15)"
  light-ink: "#161615"
  light-ink-2: "#54534e"
  light-ink-3: "#6a6964"
  light-live-lime: "#c7ef73"
  light-live-ink: "#121c05"
  light-live-text: "#3f6a00"
  light-live-fill: "#6f9e12"
  light-retry-amber: "#a66a00"
  light-stopped-red: "#b93a28"
  light-track: "#e1dfd7"
  light-fill-done: "#a3a198"
  light-fill-paused: "#7c7a72"
  light-thermal-paper: "#f4f1e7"
  light-thermal-paper-2: "#e6e1d2"
typography:
  title:
    fontFamily: "Manrope, Segoe UI Variable Text, Segoe UI, system-ui, sans-serif"
    fontSize: "18px"
    fontWeight: 800
    lineHeight: 1.2
    letterSpacing: "-0.02em"
    fontFeature: "\"cv11\", \"ss01\""
  headline:
    fontFamily: "Manrope, Segoe UI Variable Text, Segoe UI, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 750
    lineHeight: 1.45
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Manrope, Segoe UI Variable Text, Segoe UI, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 500
    lineHeight: 1.45
    fontFeature: "\"cv11\", \"ss01\""
  body-strong:
    fontFamily: "Manrope, Segoe UI Variable Text, Segoe UI, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 650
    lineHeight: 1.45
  meta:
    fontFamily: "Manrope, Segoe UI Variable Text, Segoe UI, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 500
    lineHeight: 1.45
  label:
    fontFamily: "Manrope, Segoe UI Variable Text, Segoe UI, system-ui, sans-serif"
    fontSize: "11px"
    fontWeight: 700
    lineHeight: 1.45
    letterSpacing: "0.02em"
  figure-large:
    fontFamily: "JetBrains Mono, ui-monospace, Cascadia Mono, Menlo, monospace"
    fontSize: "15px"
    fontWeight: 600
    letterSpacing: "-0.02em"
    fontFeature: "\"tnum\""
  figure:
    fontFamily: "JetBrains Mono, ui-monospace, Cascadia Mono, Menlo, monospace"
    fontSize: "12px"
    fontWeight: 500
    letterSpacing: "-0.01em"
    fontFeature: "\"tnum\""
  figure-small:
    fontFamily: "JetBrains Mono, ui-monospace, Cascadia Mono, Menlo, monospace"
    fontSize: "11px"
    fontWeight: 500
    fontFeature: "\"tnum\""
rounded:
  band: "2px"
  sm: "5px"
  item: "7px"
  md: "8px"
  pop: "10px"
  lg: "12px"
  dialog: "14px"
  pill: "999px"
spacing:
  hair: "2px"
  xs: "6px"
  sm: "8px"
  md: "10px"
  lg: "14px"
  xl: "16px"
  section: "18px"
  dialog: "20px"
components:
  button:
    backgroundColor: "{colors.dispatch-raised}"
    textColor: "{colors.dispatch-ink}"
    typography: "{typography.body-strong}"
    rounded: "{rounded.md}"
    padding: "0 13px"
    height: "34px"
  button-hover:
    backgroundColor: "{colors.dispatch-hover}"
  button-primary:
    backgroundColor: "{colors.live-lime}"
    textColor: "{colors.live-ink}"
    typography: "{typography.body-strong}"
    rounded: "{rounded.md}"
    padding: "0 13px"
    height: "34px"
  button-ghost:
    textColor: "{colors.dispatch-ink-2}"
    rounded: "{rounded.md}"
    padding: "0 13px"
    height: "34px"
  button-icon:
    textColor: "{colors.dispatch-ink-2}"
    rounded: "{rounded.md}"
    size: "34px"
  button-small:
    rounded: "{rounded.md}"
    padding: "0 10px"
    height: "28px"
  button-danger-quiet:
    textColor: "{colors.stopped-red}"
    rounded: "{rounded.md}"
    height: "34px"
  input:
    backgroundColor: "{colors.dispatch-surface}"
    textColor: "{colors.dispatch-ink}"
    rounded: "{rounded.md}"
    padding: "0 10px"
    height: "34px"
  rail-item:
    textColor: "{colors.dispatch-ink-2}"
    typography: "{typography.body-strong}"
    rounded: "{rounded.item}"
    padding: "0 8px"
    height: "32px"
  rail-item-on:
    backgroundColor: "{colors.dispatch-raised}"
    textColor: "{colors.dispatch-ink}"
  download-row:
    height: "54px"
    padding: "0 18px 0 16px"
  download-row-selected:
    backgroundColor: "{colors.dispatch-selected}"
  tag:
    backgroundColor: "{colors.dispatch-raised}"
    textColor: "{colors.dispatch-ink-2}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "0 8px"
    height: "22px"
  tag-good:
    backgroundColor: "{colors.live-soft}"
    textColor: "{colors.live-lime}"
  chip:
    textColor: "{colors.dispatch-ink-2}"
    rounded: "{rounded.pill}"
    padding: "0 11px"
    height: "28px"
  chip-on:
    backgroundColor: "{colors.live-soft}"
    textColor: "{colors.live-lime}"
  label-paper:
    backgroundColor: "{colors.thermal-paper}"
    textColor: "{colors.paper-ink}"
    rounded: "{rounded.lg}"
    padding: "16px 16px 14px"
  dialog:
    backgroundColor: "{colors.dispatch-surface}"
    textColor: "{colors.dispatch-ink}"
    rounded: "{rounded.dialog}"
    width: "600px"
  menu:
    backgroundColor: "{colors.dispatch-raised}"
    rounded: "{rounded.pop}"
    padding: "5px"
---

# Design System: DeskGet

## Overview

**Creative North Star: "The Dispatch Desk"**

A download is a consignment in transit, and the window is the desk it is dispatched from. The ground is near-black and quiet; the rail, label column and footer sit one cool step above it; hairlines, not boxes, separate the regions. Against that quiet, exactly one bright colour speaks: lime, and it only ever marks something that is moving right now or something you can press. Amber means retrying or a setting that is holding things back; muted red means stopped. Everything else is warm grey ink at three strengths.

The selected download is lifted out of the dark as a thermal-paper label: an off-white card with dashed tear-lines between its figures, a large waybill strip drawn from the file's real connection ranges, and a small barcode tracking code. The list keeps its context beside it; the label is the only light-coloured object in the dark theme, so the eye lands there.

The system is dense and desktop-native: 13px Manrope body, 54px rows, 34px controls, 8px corners. All sizes, speeds, times, counts and codes are set in JetBrains Mono with tabular figures so columns do not jitter while numbers tick. Motion is short and functional (150 ms and 220 ms on an expo-out curve), rows glide to new positions instead of jumping, and reduced motion removes movement entirely.

**Key Characteristics:**
- Near-black dispatch ground with a cooler rail; light theme is a pale stone ground with near-white surfaces.
- One lime for live transfers and pressable primaries; amber for retry and limits; muted red for stopped.
- A thermal-paper label for the selected consignment, with dashed perforations and a barcode tracking code.
- The waybill strip: progress drawn as one band per connection range, everywhere progress appears.
- Manrope for words, JetBrains Mono tabular figures for every number.
- Hairline rules and inset 1px outlines instead of shadows for structure; shadows only on things that float.

## Colors

A near-monochrome warm-grey desk with a single lime signal, two status colours, and one off-white paper.

### Primary
- **Live Lime** (live-lime): the only bright colour. Fills of live connection bands, the running-queue dot, the "now" stop on the route timeline, the primary button (Add link, Resume, Open file), toggle-on tracks, slider progress, the speed graph, the new-file dot, text selection, and the drop-zone ring. Never used for decoration or for finished work.
- **Lime Ink** (live-ink): text and glyphs set on a lime fill.
- **Lime Wash** (live-soft): 12% lime tint behind selected chips, quality choices, schedule days, good tags, toast icons, and the focus halo on inputs.
- **Lime Text, light theme** (light-live-text): lime is too pale to read as text on light grounds, so in light theme every lime word, icon and focus ring switches to this deep olive. Live row bands in light theme use **Light Live Fill** (light-live-fill) for the same reason.

### Secondary
- **Retry Amber** (retry-amber; light-retry-amber in light): a retrying download's status and bands, the speed limiter when switched on, and the after-all action when one is set. With its 13% wash (retry-amber-soft) for warn tags and toasts.

### Tertiary
- **Stopped Red** (stopped-red; light-stopped-red in light): a stopped or failed download's status text, kind icon and bands (mixed 70% into the track), danger menu items and the quiet Remove button. With its wash (stopped-red-soft) for error panels and bad tags.

### Neutral
- **Dispatch Ground** (dispatch-ground): the list area and window base.
- **Dispatch Rail** (dispatch-rail): top bar, left rail, label column, footer, dialog footers, settings nav, inset cards inside dialogs. One cool step above the ground.
- **Surface / Raised** (dispatch-surface, dispatch-raised): dialogs and inputs sit on surface; buttons, the active rail item, kind tiles, menus and toasts sit on raised.
- **Hover / Selected** (dispatch-hover, dispatch-selected): row and item hover; the selected row's neutral fill (no lime).
- **Hairlines** (dispatch-line, dispatch-line-strong): 7% and 13% ink rules. The weak one divides rows and regions; the strong one outlines inputs, the selected row, chips and floating surfaces.
- **Ink, three strengths** (dispatch-ink, -ink-2, -ink-3): primary text, secondary text and values, and labels, meta, placeholders and idle numbers.
- **Track and fills** (track, fill-done, fill-paused): the empty part of every strip and bar; finished and paused fills are grey, never lime.
- **Thermal Paper** (thermal-paper, thermal-paper-2, paper-ink, paper-ink-2, paper-line): the selected download's label only. The empty strip bands are a 135° hatch of the two paper tones; filled bands are paper ink; a live band carries a 4px lime edge (paper-live-edge) at its fill head. Errors on paper use the paper error colours.
- **Scrim** (scrim): behind dialogs and the drop zone, with a 2px blur.

### Named Rules
**The One Lime Rule.** Lime marks exactly two things: what is transferring now, and what you can press to make progress. Finished, paused, queued and selected states are never lime.

**The Neutral Selection Rule.** A selected row is a neutral fill with a strong hairline inset. Selection is not a status, so it never borrows the live colour.

**The Theme Twin Rule.** Every colour role has a light-theme twin under `[data-theme="light"]`; lime as text always resolves to the deep olive twin in light theme.

## Typography

**Body Font:** Manrope (with Segoe UI Variable Text, Segoe UI, system-ui), self-hosted variable woff2, features cv11 and ss01 on.
**Label/Mono Font:** JetBrains Mono (with ui-monospace, Cascadia Mono, Menlo), tabular figures, for every number and code.

**Character:** A compact, rounded geometric grotesk at heavy-ish weights (600 to 800) carries the words with a confident app voice; a monospace numeral face carries the freight figures so they read like a manifest.

### Hierarchy
- **Title** (800, 18px, 1.2, -0.02em): the file name on the paper label. Empty-state and settings-pane headings use the same size at 750, -0.015em.
- **Headline** (750, 15px, -0.01em): dialog titles, settings nav title, quiet empty-state heading. The brand name is 800 at this size.
- **Body** (500, 13px, 1.45): base text. Buttons, file names in rows, rail items and field labels step up to 650.
- **Meta** (500, 12px): row sub-lines, hints, small buttons, toast secondary text, facts lists. Pane intro text caps at 60ch.
- **Label** (700, 11px, 0.02em, sentence case): column heads, rail group titles, section titles in the label column, paper figure captions, tags.
- **Figures** (JetBrains Mono 500, 12px; 600, 15px for the large paper and footer figures; 11px for strip meta, counts, timestamps and units): sizes, speeds, ETAs, percentages, tracking codes, counts, kbd hints.

### Named Rules
**The Manifest Figures Rule.** Any number that can change or be compared (bytes, speed, time, percent, count, connection index) is set in the mono face with tabular figures. Words never are, except URLs being typed and code snippets.

**The Sentence-Case Label Rule.** Small labels are 11px bold sentence case with 0.02em tracking. No uppercase labels, and no kicker line stacked above a heading.

## Layout

A fixed desktop grid: top bar (56px) over three columns, rail (220px), list (fluid), label (368px), over a 60px footer. Default window 1320x840, minimum 940x600.

- **Density:** 54px download rows, 34px controls and list head, 32px rail and menu items, 24px connection rows. Row columns: name (fluid, 200px min), strip (120 to 210px), size, speed, time left, status/added, with 14px column gap.
- **Rhythm:** spacing comes in small steps: 2px between bands and grouped buttons, 6 to 8px inside clusters, 10 to 14px between related blocks, 16px panel padding, 18px between rail groups, 20px dialog side padding.
- **Responsive:** at ≤1180px the rail narrows to 196px and the label to 330px, and the limiter hides its word. At ≤1060px the rail becomes a 56px icon rail (labels and counts hidden), the label column docks at 300px and appears only when something is selected (with a close button), Pause all / Resume all become icon buttons, the tracking code and disk meter hide. The list itself is a size container: under 820px it drops the Added column, under 640px it drops size and time left.
- **Dialogs:** 600px default, 460px small, 860px wide, 920x640 settings (200px nav + panes), all capped at the viewport minus 48px.

## Elevation & Depth

Flat by default. Regions are separated by hairline borders and one tonal step (ground to rail), and contained elements use an inset 1px outline (`inset 0 0 0 1px` line) instead of a border or shadow. Real shadows are reserved for things that float above the desk: dialogs, menus, toasts, the row action pill and the drop card all share one shadow token. The paper label has its own soft drop and a top highlight so it reads as a card lying on the desk.

### Shadow Vocabulary
- **Float** (`0 18px 50px -12px rgba(0,0,0,.6), 0 2px 8px rgba(0,0,0,.35)`; light: `0 18px 50px -14px rgba(40,38,30,.28), 0 2px 8px rgba(40,38,30,.1)`): dialogs, menus, toasts, hover action pill, drop card. Always paired with a strong inset hairline.
- **Paper** (`0 1px 0 rgba(255,255,255,.5) inset, 0 12px 30px -16px rgba(0,0,0,.6)`; light: `inset 0 0 0 1px` paper-line, `0 10px 24px -18px rgba(40,38,30,.35)`): the selected download's label.
- **Live halo** (`0 0 0 3px` / `0 0 0 4px` lime wash): the running-queue dot and the current route stop. A ring, not a blur.

### Named Rules
**The Float-Only Shadow Rule.** If it does not overlay other content, it has no shadow; give it an inset hairline instead.

## Shapes

Square-ish and consistent: 8px on controls, inputs, inline cards; 7px on rail and nav items; 5px small and focus rings; 12px on the paper label, inset dialog cards and toasts; 14px dialogs; 10px menus. Strip bands are nearly square (2px; 1px on paper) so a row of them reads as a ledger of ranges, not a soft pill. Pills (fully rounded) are kept for tags, filter chips, toggles and the speed-limiter switch. The paper label is the one place with dashed rules: 1.5px dashed perforations above, between and below its figures.

## Components

### Buttons
Solid, compact, verb-first ("Add link", "Show in folder", "Refresh link").
- **Shape:** 8px corners, 34px tall (28px small), 650 weight, 7px icon gap, 16px stroke icons.
- **Default:** raised fill, ink text, transparent 1px border; hover moves to the hover fill with a strong hairline border; press nudges down 1px; disabled at 45% opacity.
- **Primary:** lime fill with lime ink. Hover mixes 12% white into the lime (12% black in light theme). One primary per context.
- **Ghost / Icon:** no fill, secondary ink; hover fills with hover tone and lifts to full ink.
- **Quiet:** no fill with a strong hairline border.
- **Danger quiet:** no fill, red text, 40% red border; hover adds red wash. Used for Remove.

### Chips and Tags
- **Filter chips:** 28px pills with a strong hairline, secondary ink and a mono count; on state is lime wash with lime text, no border.
- **Tags:** 22px pills, 11px bold, raised fill with inset hairline. Good, warn and bad variants use the lime, amber and red washes with no outline. A mono variant carries figures.
- **Choice tiles** (video qualities, schedule days): inset strong hairline; checked is lime wash with a 1.5px lime inset ring.

### Cards / Containers
- **Inset cards** (probe result, video card, schedule, status lines, grab lists): rail fill, 12px corners, inset 1px hairline, 14px padding. No shadow.
- **The paper label:** see Signature Component.

### Inputs / Fields
- **Style:** 34px, surface fill, strong hairline border, 8px corners, 10px side padding; selects carry a drawn chevron. URL entry uses the mono face.
- **Focus:** border moves to ink-3 and a 3px lime-wash halo appears. Keyboard focus elsewhere is a 2px lime-text outline at 2px offset.
- **Labels:** 12px 650 secondary ink above the field; a live value (output) sits right-aligned in mono.
- **Toggles:** 34x20 pill switch; checked is lime track with a lime-ink knob, sliding 14px on the 220ms curve. Range sliders fill lime to their value on a 4px track.

### Navigation
- **Left rail:** grouped (Downloads, Categories, Queues) under 11px label titles; 32px items with icon, name and mono count. Hover fills; the active item is raised with an inset hairline and its icon turns lime. Empty filters drop to ink-3. Queues show a 7px dot: lime with a halo when running, an outline ring when scheduled. At ≤1060px the rail collapses to icons only.
- **Settings nav:** same item treatment in a 200px rail column.
- **Segmented control:** rail-filled track with 3px padding; the on segment is raised with a small shadow and hairline.

### Download Row
54px, hairline below, no zebra. A 32px kind tile (raised, inset hairline) leads; its icon turns lime while transferring and red when stopped; a newly finished file carries a 9px lime dot on the tile until seen. File name 650, sub-line 12px with the status word bolded and coloured by state. Figures right-aligned in mono; speed is ink only while active. Hover reveals a floating action pill at the right edge. Rows rerank in place with a 260ms FLIP glide (skipped for reduced motion or very long lists).

### Menus and Toasts
Raised, float shadow plus strong hairline. Menus: 10px corners, 32px items, muted icons, kbd hints right-aligned, red danger items, enter by fading and rising 4px in 150ms. Toasts: bottom-right above the footer, 12px corners, a 30px tinted icon tile coloured by outcome, enter rising 10px over 220ms.

### The Waybill Strip (signature)
Progress is never a single bar. Each download's strip is drawn from its real byte ranges: one band per connection range, each band's width proportional to its range, filled to its position, 2px gaps between bands, 12px tall in rows. Fill colour follows state: lime while active (deep olive-green in light theme), grey paused, amber retrying, red-into-track stopped, grey done with the whole strip at 70% opacity. When the size is unknown the strip becomes one band with a travelling lime segment. Percent and bytes sit above or below in 11px mono. Small loading strips (6px) reuse the same element inside dialogs.

### The Paper Label (signature)
The selected download as a thermal-paper waybill: file name in 18px 800, host and category on one meta line, then three figures (captions in 11px bold, values in 15px mono 600) divided by dashed perforations, then the strip at 30px with hatched empty bands, paper-ink fills and a lime edge on each live band's fill head, then a mono legend with progress, range count and a generated barcode plus tracking code (hidden when docked narrow). Below the paper, on the dark column: a two-column action grid, the Route timeline (18px stops: done is outlined ink with a check, now is lime with a halo, failed is red), per-connection rows (two-digit mono index, 6px bar lit lime while live, received / range size in mono), tuning fields, and a details list.

### Speed Footer
A 40px canvas graph of the last 90 seconds of total speed: lime 1.5px line over a 20% lime fill, on a single hairline baseline, no axes or labels. Beside it the current speed in 15px mono, then free disk space with a small meter, and the after-all action select (amber when set).

## Do's and Don'ts

### Do:
- **Do** keep lime for live transfer and the one primary action per context; use grey fills for done and paused bands.
- **Do** draw any progress as a waybill strip of per-range bands with 2px gaps, never a single smooth bar.
- **Do** set every changing number in JetBrains Mono with tabular figures, right-aligned in columns.
- **Do** separate regions with hairlines and the ground-to-rail tonal step; outline contained things with an inset 1px line.
- **Do** keep selection neutral (selected fill plus strong inset hairline).
- **Do** give every colour role a light-theme twin and switch lime text to the deep olive in light theme.
- **Do** keep transitions at 150ms or 220ms on cubic-bezier(.16, 1, .3, 1) and drop all movement under reduced motion.
- **Do** write buttons as a verb and an object.

### Don't:
- **Don't** colour a selected, finished, queued or paused item lime.
- **Don't** add shadows to anything that does not float over other content.
- **Don't** use the paper tones outside the selected download's label; there is one label on the desk at a time.
- **Don't** set small labels in uppercase or stack a kicker line above a heading; on the label the category belongs in the host line and the tracking code under the strip.
- **Don't** set the light theme's pale lime as text or icons; use the deep olive lime-text twin.
