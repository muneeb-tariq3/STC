# Design Analysis

Analysis of the supplied `design/` folder. **The supplied material is the visual
source of truth.** This document records what it says, what it does not say,
and every decision made where it was silent.

---

## 1. Assets analysed

| Asset | Contents |
|---|---|
| `design/titan_controls_core/DESIGN.md` | The design system: 51 colour tokens, 8 type styles, spacing, radii, elevation, shape and component rules, written as prose + YAML front-matter |
| `design/home_workspace_titan_controls_restyled/` | Home / Command Center — screenshot + 456-line Tailwind HTML |
| `design/operations_center_titan_controls_restyled/` | Operations Center — screenshot + 500-line HTML |
| `design/projects_hub_titan_controls_restyled/` | Projects Hub — screenshot + 367-line HTML |
| `design/universal_search_titan_controls_restyled/` | Universal Search (command palette) — screenshot + 311-line HTML |
| `design/logo.png` | Monogram: interlocking indigo strokes forming a stylised A/triangle on white |

All four screens were read as images **and** as markup, so values below come
from the source rather than from pixel-guessing.

---

## 2. The design language

The design system states its own philosophy, and it is worth quoting because it
governs every decision downstream:

> A "White-first" philosophy, prioritising clarity, precision, and a calm
> intellectual presence… **Minimalist-Elegant**… Confident Restraint: using
> white space as a functional tool to reduce cognitive load in complex data
> environments.

Four principles, in the design's own terms:

1. **Spatial Logic** — layered depth; the most critical information sits on the
   highest physical plane.
2. **Subdued Precision** — no loud saturated elements; micro-adjustments in
   greys and soft shadows.
3. **Confident Restraint** — whitespace as a tool, not filler.
4. **Professional Warmth** — warmer neutrals over clinical cold blues.

The stated references are **Linear** and **Apple**. That reads clearly in the
screens: heavy type contrast, near-invisible borders, one saturated colour used
sparingly, and no decoration anywhere.

### Terminology preserved

The design uses specific product language, which the implementation keeps:

| Design term | Where |
|---|---|
| **Titan Ops** / *Enterprise Tier* | Sidebar brand block |
| **Primary Objective** | Dashboard banner eyebrow |
| **Pulse Feed** | Dashboard activity stream |
| **Quick Actions** | Dashboard action grid |
| **Operations Center** | Page name |
| **Projects Hub** | Page name |
| **Critical Path** | Projects milestone timeline |
| **Active Workstreams** | Projects card grid |
| **Search Titan Controls…** | Palette placeholder |

---

## 3. Layout

| Element | Value | Source |
|---|---|---|
| Sidebar | **280px**, fixed, left | `w-[280px]`, and DESIGN.md states it explicitly |
| Sidebar fill | `surface-container` `#eceef0` | markup; DESIGN.md says "`#F8FAFC`" — see §8 conflict 1 |
| Header | **56px** (`h-14`), sticky | markup |
| Content cap | **1440px**, centred | DESIGN.md |
| Page margins | **32–48px** desktop | DESIGN.md ("larger-than-standard… to evoke a premium feel") |
| Grid | 12 columns, **24px** gutters | DESIGN.md |
| Base grid | strict **8px** linear | DESIGN.md |

The Operations Center screenshot shows a second variant with a full-width title
bar *above* the sidebar. The other three screens put the header beside the
sidebar. **Decision: the sidebar-beside-header variant**, since three of four
screens use it and it keeps the brand block in one place.

---

## 4. Colour

51 tokens, in Material 3 role naming. Verbatim in `ui/Stc/Theme/Tokens.qml`.

The load-bearing ones:

| Role | Value | Used for |
|---|---|---|
| `background` / `surface` | `#f7f9fb` | App canvas |
| `surface-container-lowest` | `#ffffff` | Cards, panels (Layer 2) |
| `surface-container` | `#eceef0` | Sidebar (Layer 1) |
| `surface-container-high` | `#e6e8ea` | Hover fills |
| `on-surface` | `#191c1e` | Primary text — **never pure black** |
| `on-surface-variant` | `#464555` | Muted text |
| `outline` | `#777587` | Subtle text, icons |
| `outline-variant` | `#c7c4d8` | Borders |
| `primary` | `#3525cd` | Deep indigo — primary actions |
| `primary-container` | `#4f46e5` | Active nav fill, button hover |
| `secondary` | `#505f76` | Slate — icons, supporting text |
| `error` | `#ba1a1a` | Errors |

The design is explicit that indigo is used **sparingly** — "it should never
overwhelm the layout" — and that pure black is avoided deliberately.

### Status colours

DESIGN.md defines no success/warning roles. The page markup does, as Tailwind
values on the Operations Center chips:

| State | Fill | Text | Source |
|---|---|---|---|
| Success | `#16a34a` @ 10% | `#15803d` | `bg-[#16a34a]/10 text-[#15803d]` |
| Warning | `amber-500` `#f59e0b` @ 10% | `amber-700` `#b45309` | `bg-amber-500/10 text-amber-700` |

These are recorded as page-level values, distinct from the system tokens.

---

## 5. Typography

**Inter** throughout. Eight styles, all transcribed exactly:

| Style | Size | Line | Weight | Tracking |
|---|---|---|---|---|
| `display-lg` | 48 | 56 | 600 | −0.02em |
| `headline-lg` | 32 | 40 | 600 | −0.01em |
| `headline-md` | 24 | 32 | 500 | −0.01em |
| `body-lg` | 18 | 28 | 400 | 0 |
| `body-md` | 16 | 24 | 400 | 0 |
| `body-sm` | **14** | 20 | 400 | 0 |
| `label-md` | 12 | 16 | 500 | +0.02em |

Design rules: Medium (500) for interactive elements, SemiBold (600) for primary
headlines, negative tracking on display sizes "to give a tighter, more
*designed* appearance", and **body-sm (14px) is the workhorse** for enterprise
grids and sidebars.

---

## 6. Elevation

Three layers, with the design's exact shadow values:

| Layer | Use | Treatment |
|---|---|---|
| 0 | Background | `#ffffff` / `#f7f9fb` |
| 1 | Sidebar, sub-navigation | Ghost grey, **no shadow** |
| 2 | Cards, panels | Dual "Product Shadow": `0 1px 2px rgba(0,0,0,.05)` **and** `0 4px 12px rgba(0,0,0,.03)` |
| 3 | Modals, popovers | `0 20px 40px rgba(0,0,0,.1)` |

Plus: "use a 1px border of `#F1F5F9` on cards **even when shadows are present**
to define the edges in bright lighting." That hairline is why cards read as
crisp rather than floaty, and it is preserved.

---

## 7. Components

Transcribed from the design system prose plus the markup:

**Buttons** — Primary: indigo fill, white text, *subtle 1px inner light border
for a tactile pressed look*. Secondary: white fill, `#E2E8F0` border, deep
slate text.

**Inputs** — minimum **40px** height, subtle 1px inset shadow for a "hollow
field" effect, **2px indigo border on focus**.

**Chips / status** — low-saturation background, darker text of the same hue,
"professional rather than alarming".

**Data tables** — **no vertical borders**; 1px horizontal rules in `#F1F5F9`;
row hover shifts to `#F8FAFC`.

**Floating panels** — 12px backdrop blur when over content.

**Micro-interactions** — **all hover states 150ms ease-in-out**; buttons scale
to **0.98** on click.

**Radius** — 4px micro (checkboxes, tags), 8px standard (cards, inputs,
buttons), 12–16px containers (modals, large sections).

### Per-screen findings

**Dashboard** — dated line *above* a display-size headline; full-width Primary
Objective banner with an eyebrow, headline, supporting sentence and a primary
button; a row of 3–4 metric tiles (label + optional status glyph, large figure,
trend or progress footer); then a 2:1 split of Pulse Feed and Quick Actions.
Quick Actions is a 2×2 grid of icon-over-label tiles.

**Projects Hub** — page title + subtitle, a segmented filter (All / In Progress
/ Done / Archived) top-right, a Critical Path milestone timeline, then a card
grid. Project cards carry a rounded icon tile, a status chip, title,
description, a progress row (label + right-aligned %), a thin track, an avatar
stack and a date.

**Operations Center** — a chart card with an "Optimal" pill, a Priority Clients
list with avatars, and a Finance & Cashflow table with three summary figures
above it. Confirms the table rules: no vertical borders, right-aligned numbers,
status chips in the last column.

**Universal Search** — a blurred backdrop; a centred panel (max-w-2xl ≈ 672px,
`rounded-xl`, level-3 shadow); a headline-md input with a search glyph and an
ESC chip; results grouped under **uppercase, letter-spaced category headings**
(COMMANDS / PROJECTS / PEOPLE / DOCUMENTS); rows with icon, title, optional
subtitle, and right-aligned ⌘-key hints; a footer with "↵ to select" and
"↑↓ to navigate". Hover/active: `surface-container-high` fill and a **0.99**
scale.

---

## 8. Conflicts and ambiguities

Resolved deliberately, and recorded here rather than papered over.

**1. Sidebar colour contradicts itself.** DESIGN.md prose says the sidebar uses
"`surface-container` (`#F8FAFC`)" — but the `surface-container` token is
`#eceef0`, and `#F8FAFC` is not in the palette at all. → **Token wins**
(`#eceef0`); the prose greys appear to come from a Tailwind slate ramp that
predates the tokens.

**2. Two radius scales.** The front-matter says `DEFAULT: 0.5rem`, `md: 0.75rem`,
`lg: 1rem`, `xl: 1.5rem`. The per-page Tailwind config says `DEFAULT: 0.25rem`,
`lg: 0.5rem`, `xl: 0.75rem` — shifted by one step. → **The prose scale wins**
(8px standard / 12–16px containers), because it agrees with the rendered
screenshots and is stated as a rule.

**3. Header placement differs** across screens. → Resolved in §3.

**4. `body-lg` and `display-lg` are defined but unused** in all four screens.
Kept in the token set; no component claims them yet.

**5. Tertiary (burnt orange `#7e3000`) is defined but never used.** Kept as a
token; no component uses it. It is not repurposed as a warning colour — the
warning value is amber, per the markup.

**6. The design is light-only.** No dark values anywhere. → A dark palette is
**derived, not supplied**; every derived value is listed in
[DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) §9 and flagged as such.

**7. The designs are web mockups**, and contain things a local desktop app has
no source for: remote avatar images, "Sarah Jenkins", "Acme Corp", "Invite
Team", "New Workspace", a PEOPLE search category, "$2.4M revenue", "Global
Nodes Stable". STC is single-user and offline. → **Layouts and components are
kept; the fictional multi-user/finance content is not implemented.** Where a
control has no meaning ("Invite Team"), the slot is reused for a real STC
action ("New Task").

> **Confirmed by the product owner.** This is now a settled decision, not an
> open question. Concretely:
>
> | Design element | Disposition |
> |---|---|
> | "New Workspace" primary button | Kept as a button; relabelled **New Task** |
> | "Invite Team" quick action | Replaced with **Note** |
> | "Log Finance" quick action | Replaced with **New Project** |
> | PEOPLE search category | **Dropped** — STC is single-user |
> | Avatar images and stacks | **Dropped** — no remote assets, no collaborators |
> | "Sarah Jenkins mentioned you" feed items | Replaced with real activity rows |
> | Finance & Cashflow table, revenue figures | **Dropped** as content; the *table component* is retained for Operations |
> | "Priority Clients", "Global Nodes Stable" | **Dropped** — no data source |
> | "Enterprise Tier" sidebar subtitle | **Kept** — brand text, costs nothing |
>
> The rule going forward: **keep every component and layout; drop content that
> implies a server, a team, or a data source STC does not have.** A slot whose
> label is meaningless offline is reused for the nearest real STC action rather
> than left as decoration.

---

## 9. Not specified by the supplied design

Stated explicitly rather than invented silently:

* Empty states — *Not specified by supplied design.*
* Loading / skeleton states — *Not specified.*
* Disabled states — *Not specified.*
* Error, inline validation and form-field error styling — *Not specified.*
* Toasts / transient confirmations — *Not specified.*
* Focus-visible treatment for keyboard navigation — *Not specified* (only
  input focus is defined).
* Collapsed-sidebar width and behaviour — *Not specified.*
* Scrollbar styling — *Not specified.*
* Dark theme — *Not specified.*
* Calendar, Settings, Notes, Activity and Notifications pages — *No design
  supplied.*
* Voice / assistant UI — *No design supplied.* This is a core STC feature with
  no visual reference at all, and is the largest open design question.

Each is filled by extrapolating the design's own rules, and each fallback is
justified in [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md).

---

## 10. Fidelity assessment

What the current implementation reproduces faithfully: the 280px sidebar and
its brand block, active/hover navigation states, the 56px header with search
and icon actions, the type scale, the 8px spacing grid, the elevation model
including the hairline-with-shadow rule, card and stat-tile anatomy, status
chip treatment, the 150ms/0.98 interaction rule, and the command palette
structure down to the uppercase category headings and footer hints.

What differs, and why:

* **Icons render only when the Material Symbols font is installed.** The design
  uses it throughout; the file is not in `design/`. See `assets/fonts/README.md`.
* **Backdrop blur is used once** (the palette), not per-panel. Blur is the most
  expensive effect available and the baseline machine is an Intel HD 520.
* **The dual shadow is rendered as one pass.** Two stacked `MultiEffect` layers
  per card doubles the cost for a difference invisible at these opacities.
* **Fictional content is absent**, per conflict 7.
