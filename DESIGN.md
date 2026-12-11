---
name: DeskGet
description: A first-party Windows 11 download manager; Mica graphite, one raised layer, a lime accent shared across the MyMacLab apps.
colors:
  lime: "#c8f26b"
  lime-hover: "#d3f585"
  lime-press: "#b8e05e"
  lime-ink: "#142003"
  lime-text: "#d4f78f"
  olive: "#3f6a00"
  olive-hover: "#4a7a05"
  olive-press: "#355a00"
  olive-text: "#3a6200"
  olive-bar: "#5b9200"
  amber: "#f2bd5c"
  amber-light: "#9a5d00"
  red: "#ff9a8a"
  red-light: "#c42b1c"
  mica: "#1d1e1f"
  layer: "#262728"
  layer-2: "#2d2e2f"
  flyout: "#2c2d2e"
  ink: "#f4f4f2"
  ink-2: "#c9c9c6"
  ink-3: "#a6a6a3"
  fill-done: "#8d8e8a"
  fill-paused: "#a5a6a2"
  mica-light: "#eef0ee"
  layer-light: "#fafafa"
  layer-2-light: "#ffffff"
  flyout-light: "#fbfbfb"
  ink-light: "#1a1a1a"
  ink-2-light: "#4f4f4d"
  ink-3-light: "#686866"
  stroke: "rgba(255, 255, 255, .07)"
  stroke-2: "rgba(255, 255, 255, .11)"
  track: "rgba(255, 255, 255, .13)"
  stroke-light: "rgba(0, 0, 0, .065)"
  stroke-2-light: "rgba(0, 0, 0, .1)"
  track-light: "rgba(0, 0, 0, .11)"
typography:
  title:
    fontFamily: "Segoe UI Variable Display, Segoe UI, -apple-system, SF Pro Display, system-ui, sans-serif"
    fontSize: "28px"
    fontWeight: 600
    lineHeight: "36px"
  subtitle:
    fontFamily: "Segoe UI Variable Display, Segoe UI, -apple-system, SF Pro Display, system-ui, sans-serif"
    fontSize: "20px"
    fontWeight: 600
    lineHeight: "28px"
  body-strong:
    fontFamily: "Segoe UI Variable Text, Segoe UI, -apple-system, SF Pro Text, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 600
    lineHeight: "20px"
  body:
    fontFamily: "Segoe UI Variable Text, Segoe UI, -apple-system, SF Pro Text, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: "20px"
    fontFeature: "tnum"
  caption:
    fontFamily: "Segoe UI Variable Text, Segoe UI, -apple-system, SF Pro Text, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 400
    lineHeight: "16px"
    fontFeature: "tnum"
rounded:
  control: "4px"
  segmented: "6px"
  layer: "8px"
  pill: "999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
components:
  button-primary:
    backgroundColor: "{colors.lime}"
    textColor: "{colors.lime-ink}"
    rounded: "{rounded.control}"
    padding: "0 12px"
    height: "32px"
  button-primary-hover:
    backgroundColor: "{colors.lime-hover}"
  button-primary-light:
    backgroundColor: "{colors.olive}"
    textColor: "#ffffff"
    rounded: "{rounded.control}"
  button-standard:
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "0 12px"
    height: "32px"
  button-small:
    rounded: "{rounded.control}"
    padding: "0 10px"
    height: "28px"
    typography: "{typography.caption}"
  input-text:
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "0 10px"
    height: "32px"
  rail-item:
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "0 12px 0 14px"
    height: "36px"
  list-row-full:
    rounded: "{rounded.control}"
    padding: "0 16px 0 12px"
    height: "52px"
  list-row-simple:
    rounded: "{rounded.control}"
    height: "64px"
  dialog:
    backgroundColor: "{colors.flyout}"
    textColor: "{colors.ink}"
    rounded: "{rounded.layer}"
  tag:
    textColor: "{colors.ink-2}"
    rounded: "{rounded.pill}"
    padding: "0 8px"
    height: "22px"
    typography: "{typography.caption}"
  chip:
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    padding: "0 12px"
    height: "30px"
    typography: "{typography.caption}"
---

# Design System: DeskGet

## Overview

**Creative North Star: "The First-Party Window"**

DeskGet reads as an app Windows itself could have shipped. The grammar is Fluent 2: a Mica-tone graphite base that the window frame, title row, command bar and rail sit on directly, and one raised content layer carrying the list, the details pane and the status bar. Nothing is decorated. Depth comes from the tone step between base and layer and a single hairline stroke; colour comes from one accent, DeskGet lime, shared with the MyMacLab family (DeskReach jade, DeskRemote amber) so the apps sit together in a taskbar.

The app is glanced at, not lived in. Density is desktop-native (32px controls, 36px rail items, 52/64px rows) and every number is tabular. Two views share one grammar: Simple (the default for new installs) is a quiet list with one 3px bar per file and no details pane; Full adds the per-connection segmented bar, the details pane and a speed sparkline in the status bar, for people who want to watch the engine work.

Motion follows Fluent timings: 83ms for colour and opacity, 167ms for movement, one decelerating curve, nothing animated on load.

**Key Characteristics:**
- Mica base under one raised layer with a 1px inset stroke and an 8px top-left corner
- NavigationView rail with a 3x16 accent pill on the selected item
- Command bar with exactly one filled (accent) button: Add link
- System fonts only (Segoe UI Variable on Windows, SF Pro on macOS); nothing bundled
- Fluent ramp 12 / 14 / 20 / 28; 4px controls, 8px layers, dialogs and flyouts
- Lime on dark, deep olive with white text on light; amber means retrying or limited; red means stopped
- 16px line icons from one inline SVG sprite, 1.5px stroke, round caps

## Colors

A near-neutral graphite (or cool off-white) field where the only chroma is status: lime for live, amber for held back, red for stopped.

### Primary
- **DeskGet Lime** (dark: `lime`; light: `olive`): the one accent. Fills the primary button, the selected rail and row pill, checked toggles, range sliders and the search and input focus underline. In light theme the fill becomes deep olive with white text, because lime on off-white fails contrast.
- **Lime Text** (dark: `lime-text`; light: `olive-text`): accent used as text or icon colour: active row status, the kind icon of a running file, link buttons, good tags, toast and empty-state icons.
- **Live Bar** (dark: `lime`; light: `olive-bar`, CSS `--bar`): the fill of every progress bar, connection bar and the sparkline while bytes are moving. A slightly lighter olive than the button fill so bars read at 3px.

### Secondary
- **Retry Amber** (dark: `amber`; light: `amber-light`): retrying downloads, the speed limiter when on (its switch fills amber, not lime), the "when done" action when set, and warning tags and toasts.

### Tertiary
- **Stop Red** (dark: `red`; light: `red-light`): stopped or failed rows, error infobars, destructive menu items and quiet danger buttons. Soft tints of each status colour (12-13% dark, 8-12% light) back tags and infobars.

### Neutral
- **Mica** (`mica` / `mica-light`): the window base. Title row, command bar, rail, settings nav and dialog footers.
- **Layer** (`layer` / `layer-light`): the raised content surface: list, details pane, status bar, settings panes, cards inside dialogs.
- **Layer 2** (`layer-2` / `layer-2-light`): the selected segment and figure tiles on light; dark substitutes a 3.5-10% white wash.
- **Flyout** (`flyout` / `flyout-light`): dialogs, menus, toasts, the hover action cluster, the drop card.
- **Ink, Ink 2, Ink 3** (`ink`, `ink-2`, `ink-3` and their light pairs): primary text; secondary text and resting icons; captions, counts, placeholders and idle figures.
- **Stroke, Stroke 2** (`stroke`, `stroke-2` and light pairs): layer edges and dividers; menu, dialog and toast outlines, command-bar separators.
- **Track** (`track` / `track-light`): empty progress track, scrollbar thumb, idle queue dot.
- **Done and Paused fills** (`fill-done`, `fill-paused`): grey bar fills for finished and paused files, so only live work is coloured.
- Control fills (`--ctl`, `--subtle-hover`, `--subtle-sel`, `--input`) are white or black alpha washes at 3.5-8%, never solid greys.

### Named Rules
**The One Filled Button Rule.** Any surface has at most one accent-filled button: Add link in the command bar, the commit action in a dialog. Everything else is a standard (wash) or subtle (transparent) button.

**The Colour Means Motion Rule.** Lime appears on a bar only while bytes are moving. Finished and paused work is grey; retrying is amber; stopped is red. A screen with nothing downloading is nearly colourless.

**The Theme Pair Rule.** Every colour token ships as a dark and light pair defined under `[data-theme]`. Never write a raw hex in a component; reach for the variable.

## Typography

**Display Font:** Segoe UI Variable Display (SF Pro Display on macOS, system-ui fallback)
**Body Font:** Segoe UI Variable Text (SF Pro Text on macOS, system-ui fallback)
**Label/Mono Font:** Cascadia Mono (ui-monospace, Menlo) for inline code in settings only

**Character:** The operating system's own voice. No bundled face: the app should feel native, and on Windows it is.

### Hierarchy
- **Title** (600, 28px, 36px): settings pane headings only.
- **Subtitle** (600, 20px, 26-28px, Display): dialog titles, the selected file name in the details pane, the empty-state heading, the drop card.
- **Body Strong** (600, 14px, 20px): section titles in the details pane, the primary button label, sorted column header.
- **Body** (400, 14px, 20px): file names, rail items, buttons, menu items, form labels.
- **Caption** (400, 12px, 16px): row sub-lines, numeric cells, column headers, rail counts, the status bar, tags, chips, facts.

### Named Rules
**The Four Sizes Rule.** Text is 12, 14, 20 or 28px. Weight changes (400 to 600) carry emphasis inside a size; sizes do not multiply.

**The Tabular Rule.** `font-variant-numeric: tabular-nums` is set on the body, so speeds, sizes and times never jitter while they update.

## Layout

A four-row, three-column window grid: title row (48px), command bar (52px), content, status bar (40px); rail (232px), list (fluid), details pane (344px). Simple view collapses the details column to 0 and hides the Categories group in the rail.

The list is a CSS grid per row with 16px column gaps. Full view columns: name, segmented bar, size, speed, time left, added. Simple view: name (with the 3px bar under it), size, speed, time left. The list is a size container; columns drop at 760, 680 and 600px of list width (added, then speed and time left when a selection is open, then size).

Window breakpoints: at 1180px the rail narrows to 208px and the pane to 316px and the limiter label hides; at 1060px the rail becomes a 56px icon rail, the pane is 296px and appears only with a selection (with a close button), and Resume all / Pause all become icon buttons.

Spacing runs on a 4px grid: 4, 8, 12, 16, 24 for most gaps and paddings, with 2px gaps between stacked rail items, rows and segmented options. Dialog bodies pad 24px; the details pane pads 16px.

## Elevation & Depth

Depth is tonal first. The content layer is lifted from Mica by tone and a 1px inset stroke on its top and left edges, never by a shadow. Shadows are reserved for things that float above the window: the hover action cluster and menus (ambient), dialogs, toasts and the drop card (deep). Each floating surface pairs its shadow with a 1px outline ring so edges hold on both themes. Dialog backdrops use a 30% black scrim.

### Shadow Vocabulary
- **Flyout** (`box-shadow: 0 8px 16px rgba(0,0,0,.26), 0 0 2px rgba(0,0,0,.2)` dark; `.12 / .1` light): context menus and the row action cluster.
- **Dialog** (`box-shadow: 0 32px 64px rgba(0,0,0,.37), 0 2px 21px rgba(0,0,0,.3)` dark; `.19 / .15` light): dialogs, toasts, the drop card.
- **Control bevel** (`inset 0 0 0 1px stroke, inset 0 -1px 0 stroke-bottom`): standard buttons, selects and inputs carry Fluent's darker bottom edge; focused inputs swap it for a 2px accent underline.

### Named Rules
**The One Layer Rule.** There is exactly one raised layer in the window. Cards inside it (probe results, schedule box, figure tiles) are outlined with the stroke, not shadowed.

## Shapes

Small, consistent corners. Controls (buttons, inputs, rows, rail items, menu items) are 4px. Layers, dialogs, menus, toasts and cards are 8px; the content layer rounds only its top-left corner, where it meets the rail and command bar. The segmented control and the row action cluster are 6px, the container step between 4 and 8. Tags and chips are full pills. The selection indicator is a 3x16px pill with 2px radius, flush to the left edge. Progress bars: the Simple bar is 3px with a 1px track line through its middle; connection bars 4px; the segmented strip 6px (8px in the details pane) with 1px gaps between bands. Toggles are 40x20 with a 10px knob that grows on hover.

## Components

### Buttons
Quiet, native, one voice.
- **Shape:** gently squared (4px), 32px tall, 12px side padding, 8px icon gap.
- **Primary:** lime fill with near-black ink on dark, olive fill with white on light, weight 600. Hover lightens, press darkens.
- **Standard:** a 6% white wash (78% white on light) with the bevel stroke; hover raises the wash, press drops it and greys the label.
- **Subtle / Icon:** transparent until hover; icon buttons are 32px square with ink-2 icons.
- **Small:** 28px, caption size, used in toasts and dense panes.
- **Focus:** 2px solid outline in pure white (dark) or black (light), 1px offset.

### Chips and Tags
- **Tags:** 22px caption pills on a subtle wash; good, warn and bad variants use the status text colour on its soft tint.
- **Chips:** 30px pills on the control wash for filter choices; selected chips take the accent soft tint and an accent hairline.

### Cards / Containers
- **Corner Style:** 8px.
- **Background:** the layer colour inside dialogs; Layer 2 (or a 3.5% white wash on dark) for figure tiles and status lines.
- **Shadow Strategy:** none; a 1px inset stroke.
- **Internal Padding:** 14px for cards, 8-10px for figure tiles.

### Inputs / Fields
- **Style:** 32px, 4px radius, a translucent wash with a 1px stroke and a stronger bottom edge.
- **Focus:** background lifts to the layer colour and the bottom edge becomes a 2px accent underline.
- **Selects:** standard-button wash with a drawn chevron; options sit on the flyout colour.
- **Toggles and sliders:** checked toggles fill with the accent; sliders run a 4px accent track with a 20px accent thumb ringed in Layer 2.

### Navigation
- **Rail:** 36px items, 14px icon gap, ink-2 icons, counts in caption ink-3 at the right. Hover is a subtle wash; selected adds the select wash, raises the icon to ink, and draws the accent pill, which grows in from 30% height over 167ms. Group titles are 12px semibold ink-2, sentence case.
- **Settings nav:** the same item and pill inside the settings dialog, with panes on a layer to its right.
- **Segmented control:** Simple / Full view switch; 2px inset on the control wash, the active option raised to Layer 2 with a 1px shadow.

### Download Row
The core object. A 36px kind icon (22px glyph, 1.3 stroke), the file name over a caption sub-line with a status word, then right-aligned caption cells. Running rows colour the kind icon and status word lime; retrying rows amber; stopped rows red. Selection uses the same 3x16 accent pill as the rail. On hover a floating flyout cluster of 32x28 icon buttons appears at the right edge. In Simple view each row carries one 3px bar; in Full view the segmented strip sits in its own column with percent and connection count above it.

### Segmented Connection Bar (signature, Full view only)
One band per byte range, 1px apart, each filling left to right with the live bar colour. The same strip, at 8px, heads the details pane, followed by a per-connection list of 4px bars. While a file is probing, bars show a 30%-width indeterminate sweep (1.6s, the standard ease). It never appears in Simple view.

### Status Bar
On the layer, caption size: total speed with a 160x24 canvas sparkline (Full view only, lime line over a 12% lime fill), free disk space, and the "when done" select, which turns amber when an action is set.

## Do's and Don'ts

### Do:
- **Do** take every colour from the theme variables (`--mica`, `--layer`, `--ink-*`, `--accent*`, `--bar`, `--amber`, `--red`) so both themes stay paired.
- **Do** keep one accent-filled button per surface; give every button a verb and an object.
- **Do** use 4px for controls and 8px for layers, dialogs, menus and toasts.
- **Do** mark selection with the 3x16 accent pill plus the select wash, on rails, settings nav and rows alike.
- **Do** colour progress by state: lime while moving, grey when done or paused, amber retrying, red stopped.
- **Do** time transitions at 83ms (colour, opacity) and 167ms (movement) on `cubic-bezier(0, 0, 0, 1)`, and collapse them under reduced motion.
- **Do** draw icons as 16px inline SVG line glyphs, 1.5px stroke, round caps and joins.
- **Do** keep Simple the default view and keep connection detail, the details pane and the sparkline in Full.

### Don't:
- **Don't** bundle a web font or use the MyMacLab site's Manrope inside the app; the window speaks in the system face.
- **Don't** put lime fill under text on the light theme; switch to the olive fill with white ink.
- **Don't** shadow anything that lives inside the content layer; shadows are for flyouts, dialogs and toasts.
- **Don't** add a second raised layer or nest cards inside cards.
- **Don't** add text sizes outside 12 / 14 / 20 / 28 for new UI.
- **Don't** show the segmented connection bar, details pane or sparkline in Simple view.
- **Don't** animate anything on window load.
