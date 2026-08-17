# Design System — Implementation Specification

The token and component contract for STC's QML layer.

* **Supplied** values come from `design/`. They are authoritative; do not change
  them without changing the design.
* **Derived** values are marked. The design was silent; the rule used to fill
  the gap is stated each time.

Files: `ui/Stc/Theme/Tokens.qml` (raw supplied values) →
`ui/Stc/Theme/Theme.qml` (roles resolved per scheme) → components.

**Components read `Theme`, never `Tokens`.** That indirection is the only
reason a dark scheme is possible without touching a single component.

---

## 1. A QML constraint worth knowing

Material 3 names its content colours `on-surface`, `on-primary`, and so on. In
QML, **a property whose name begins with `on` followed by a capital letter is
parsed as a signal handler** — `readonly property color onSurface` is a syntax
error, and it fails at the singleton, taking the whole UI down with it.

Every such role is therefore renamed `textOn*`:

| Design token | QML token |
|---|---|
| `on-surface` | `textOnSurface` |
| `on-surface-variant` | `textOnSurfaceVariant` |
| `on-primary` | `textOnPrimary` |
| `on-primary-container` | `textOnPrimaryContainer` |
| …and so on for every `on-*` role | `textOn*` |

Values are unchanged. Only the identifiers differ.

---

## 2. Colour tokens (supplied)

### Surfaces
| Token | Value |
|---|---|
| `background`, `surface`, `surfaceBright` | `#f7f9fb` |
| `surfaceContainerLowest` | `#ffffff` |
| `surfaceContainerLow` | `#f2f4f6` |
| `surfaceContainer` | `#eceef0` |
| `surfaceContainerHigh` | `#e6e8ea` |
| `surfaceContainerHighest`, `surfaceVariant` | `#e0e3e5` |
| `surfaceDim` | `#d8dadc` |
| `surfaceTint` | `#4d44e3` |
| `inverseSurface` | `#2d3133` |
| `inverseOnSurface` | `#eff1f3` |

### Content and outline
| Token | Value |
|---|---|
| `textOnSurface`, `textOnBackground` | `#191c1e` |
| `textOnSurfaceVariant` | `#464555` |
| `outline` | `#777587` |
| `outlineVariant` | `#c7c4d8` |

### Primary (indigo)
| Token | Value |
|---|---|
| `primary` | `#3525cd` |
| `primaryContainer` | `#4f46e5` |
| `textOnPrimary` | `#ffffff` |
| `textOnPrimaryContainer` | `#dad7ff` |
| `primaryFixed` | `#e2dfff` |
| `primaryFixedDim`, `inversePrimary` | `#c3c0ff` |
| `textOnPrimaryFixed` | `#0f0069` |
| `textOnPrimaryFixedVariant` | `#3323cc` |

### Secondary (slate)
`secondary` `#505f76` · `secondaryContainer` `#d0e1fb` ·
`textOnSecondary` `#ffffff` · `textOnSecondaryContainer` `#54647a` ·
`secondaryFixed` `#d3e4fe` · `secondaryFixedDim` `#b7c8e1` ·
`textOnSecondaryFixed` `#0b1c30` · `textOnSecondaryFixedVariant` `#38485d`

### Tertiary (burnt orange) — defined, unused
`tertiary` `#7e3000` · `tertiaryContainer` `#a44100` ·
`textOnTertiary` `#ffffff` · `textOnTertiaryContainer` `#ffd2be` ·
`tertiaryFixed` `#ffdbcc` · `tertiaryFixedDim` `#ffb695` ·
`textOnTertiaryFixed` `#351000` · `textOnTertiaryFixedVariant` `#7b2f00`

### Error
`error` `#ba1a1a` · `textOnError` `#ffffff` · `errorContainer` `#ffdad6` ·
`textOnErrorContainer` `#93000a`

### Status (from page markup, not the token file)
| Token | Value | Source |
|---|---|---|
| `success` | `#16a34a` | Operations Center chips |
| `textOnSuccessContainer` | `#15803d` | same |
| `successContainer` | `#16a34a` @ 10% | same |
| `warning` | `#f59e0b` (amber-500) | same |
| `textOnWarningContainer` | `#b45309` (amber-700) | same |
| `warningContainer` | `#f59e0b` @ 10% | same |

---

## 3. Typography (supplied)

Family **Inter**; fallback **Segoe UI** *(derived — the Windows UI font, so
STC looks native when Inter isn't installed)*.

`Theme.fontFamily` resolves once per session against `Qt.fontFamilies()`, so a
missing Inter falls back cleanly instead of landing on Qt's default.

| Variant | px | Line | Weight | Tracking | Used for |
|---|---|---|---|---|---|
| `display-lg` | 48 | 56 | 600 | −0.02em | *unused* |
| `headline-lg` | 32 | 40 | 600 | −0.01em | Page titles |
| `headline-md` | 24 | 32 | 500 | −0.01em | Card titles, palette input |
| `body-lg` | 18 | 28 | 400 | 0 | *unused* |
| `body-md` | 16 | 24 | 400 | 0 | Body, palette rows |
| `body-sm` | 14 | 20 | 400 | 0 | **Workhorse**: sidebars, grids, secondary |
| `label-md` | 12 | 16 | 500 | +0.02em | Labels, chips, keys, captions |

Tracking is specified in `em` and converted to Qt's pixel `letterSpacing` at
use (`tracking × size`).

---

## 4. Spacing (supplied) — strict 8px grid

`xs` 4 · `sm`/`base` 8 · `md` 16 · `lg` 24 · `xl` 32 · `2xl` 48 · `3xl` 64

| Context | Value |
|---|---|
| Card padding | `lg` (24) |
| Page margins | 32 desktop / 48 wide |
| Grid gutter | 24 |
| Section spacing | `lg` (24) |
| Control inner gap | `sm` (8) |
| Icon-to-label | `md` (16) |

---

## 5. Radius (supplied)

`sm` 4 (chips, checkboxes) · `base` 8 (**cards, inputs, buttons**) ·
`md` 12 · `lg` 16 (modals, large containers) · `xl` 24 · `pill` 9999

Per §8 conflict 2 of the analysis, this is the prose scale, not the per-page
Tailwind scale.

---

## 6. Elevation (supplied)

| Level | Use | Shadow |
|---|---|---|
| 0 | Sidebar, sub-nav | none |
| 1 | Cards, panels | `0 1px 2px rgba(0,0,0,.05)` + `0 4px 12px rgba(0,0,0,.03)` |
| 3 | Modals, popovers | `0 20px 40px rgba(0,0,0,.1)` |

Cards keep a **1px hairline border even with the shadow present** — a supplied
rule, and the reason cards read as crisp rather than floaty.

**Implementation** (`Surface.qml`): Qt Quick has no `box-shadow`. One
`MultiEffect` pass approximates the *outer* of the two card shadows; the inner
1px is visually carried by the border. Two stacked effects per card would
double the cost for a difference invisible at 3–5% opacity.

`Theme.effectsEnabled` is false under reduced motion (which STC enables on
low-end hardware): shadows drop entirely and the border carries the layering.
**This is the single largest performance lever in the UI.**

---

## 7. Motion (supplied)

| Token | Value |
|---|---|
| Hover / state change | **150ms ease-in-out** |
| Press scale | **0.98** (buttons), **0.99** (palette rows) |
| Fast | 120ms *(derived — icon buttons, colour-only changes)* |
| Slow | 250ms *(derived — page fade, progress fill, toast)* |

Every duration flows through `Theme.durationFast/Normal/Slow`, which return
**0** under reduced motion. One switch, not a hunt through every component.

---

## 8. Component contract

| Component | Purpose | Key API |
|---|---|---|
| `Surface` | Elevation-aware rectangle | `elevation` 0/1/3, `showBorder`, `borderColor` |
| `StcText` | Type scale by name | `variant`, `muted`, `subtle` |
| `Icon` | Material Symbols glyph | `name`, `size`, `filled` |
| `StcButton` | Button | `variant` primary/secondary/ghost/danger, `iconName`, `compact` |
| `IconButton` | Circular icon action | `iconName`, `iconSize`, `tooltip` |
| `StcTextField` | Input | `iconName`, `trailingText` |
| `Badge` | Status chip | `tone` neutral/success/warning/danger/info, `label`, `uppercase` |
| `Divider` | 1px rule | `vertical` |
| `ProgressBar` | Track + fill | `value` 0–1, `fillColor`, `thickness` |
| `Card` | Padded container, ColumnLayout content | `title`, `subtitle`, `iconName`, `padding` |
| `StatCard` | Metric tile | `label`, `value`, `caption`, `trend`, `trendText`, `progress` |
| `SectionHeader` | Title + action link | `title`, `actionText`, `actionTriggered()` |
| `EmptyState` | Empty collection | `iconName`, `title`, `description`, `actionText` |
| `LoadingState` | Busy indicator | `message`, `running` |
| `Toast` | Transient confirmation | `show(text, severity)` |
| `NavigationItem` | Sidebar row | `label`, `iconName`, `active`, `collapsed`, `badgeCount` |
| `Sidebar` | Full left rail | `pages`, `currentPage`, `collapsed`, `userName` |
| `Header` | Top bar | `notificationCount`, `voiceActive`, `voiceAvailable` |
| `SearchBar` | Header search affordance | `placeholder`, `shortcutHint`, `activated()` |
| `CommandPalette` | Universal Search modal | `open`, `results`, `queryChanged`, `accepted`, `resultActivated` |
| `VoiceOverlay` | Docked listening / confirmation bar | `listening`, `busy`, `partialText`, `confirmQuestion` |
| `PageScaffold` | Page frame | `overline`, `title`, `subtitle`, `actions` |

Deliberately **not** built: a generic `Modal` wrapper (`Dialog` + `Surface`
covers it), a `Table` (only one screen has one; it lands with Operations), and
a `Tooltip` (Qt Quick Controls provides it).

---

## 9. Derived values

Everything here was **not specified by the supplied design**.

### Dark theme — entirely derived
The design is light-only. Values chosen to preserve the *relationships* the
design establishes (tonal steps between layers, muted-vs-primary text contrast)
rather than to invert the palette:

| Role | Dark | Rule used |
|---|---|---|
| `background` | `#15171a` | Deepest layer, never pure black — mirrors the design's avoidance of `#000` |
| `surface` | `#1a1d21` | One step up |
| `surfaceLow` (sidebar) | `#1f2226` | Sidebar remains a *lighter* plane than the canvas, as in light |
| `surfaceCard` | `#24282d` | Layer 2 sits highest |
| `surfaceHover` | `#2b3037` | One further step |
| `text` | `#e7eaee` | Off-white, not `#fff` |
| `textMuted` | `#a2a8b4` | Same contrast ratio to `text` as light |
| `border` | `#31363d` | Visible but quiet |
| `primary` | `#6f66ff` | `#3525cd` lightened for AA on dark |
| `navActiveFill` | `#3b34b8` | Active nav stays clearly indigo |

### Other derived values
| Item | Choice | Rule |
|---|---|---|
| Collapsed sidebar | 72px | Icon (20) + 2× `lg` padding, on the 8px grid |
| Focus ring | 2px `primary`, 2px outside the control | Reuses the supplied input-focus treatment |
| Empty state | Muted 40px icon, `headline-md`, `body-sm`, one primary action | Design's existing hierarchy |
| Loading | Three-dot pulse | Not a skeleton shimmer: shimmer repaints a large area every frame, which the performance rules forbid |
| Toast | Level-3 surface, `base` radius, status colour on the icon only | Design's dialog treatment + "professional rather than alarming" |
| Disabled | `surfaceHover` fill, `textSubtle` text, no shadow | Recedes a layer instead of using opacity |
| Scrim | Black @ 28% light / 55% dark | Enough separation without hiding context |
| Fallback font | Segoe UI | Windows UI font |

---

## 10. Rules for implementers

1. Read `Theme`, never `Tokens`, and never a raw hex value in a component.
2. Name a type variant; never set `font.pixelSize` at a call site.
3. All spacing from `Theme.space.*`. Nothing off the 8px grid.
4. All durations from `Theme.duration*`, so reduced motion works.
5. `elevation` 0, 1 or 3 only — the design defines three layers.
6. No new colour without a token. If the design lacks one, add it here as
   **derived** with its rule.
7. Blur is reserved for the command palette. Do not add a second blurred surface.
8. Every interactive element needs hover, press, focus and disabled states.
9. Never gate meaning on colour alone — pair every status colour with a label
   or icon.
10. Wide content (tables, timelines) scrolls inside its own container; the page
    body must never scroll horizontally.
