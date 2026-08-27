# Titan Controls — Premium Glass Desktop UI · Google Stitch Prompt

This file contains a ready-to-paste **master prompt** for Google Stitch, plus a set of
**screen-specific follow-up prompts** you can issue conversationally after the master
prompt loads. The prompt is deliberately grounded in the *actual* Titan Controls product
(projects, tasks, resources, operations, activity, notifications, universal search) so
Stitch produces coherent, relevant screens rather than a generic template.

> How to use: paste the **MASTER PROMPT** below into a new Stitch conversation. Once the
> first boards/screens render, paste any **FOLLOW-UP PROMPT** to refine a specific screen.
> Keep the conversation going in Stitch; do not start a new chat or the design tokens reset.

---

# MASTER PROMPT  (paste this first)

You are a senior product designer and UX architect specializing in premium desktop
software. Design a complete, production-ready **visual design system and full screen set**
for a professional desktop application named **"Titan Controls"** (product version
**STC 1.12.0**).

## 1. PRODUCT CONTEXT (real domain — keep it consistent everywhere)
Titan Controls is a premium **engineering operations & control workspace** used every day
by engineers, system administrators, and technical managers. It manages connected
**projects, tasks, resources, operations, activity, and notifications** through a
**universal search / command palette** and an operations center. The interface must feel
like serious, modern professional software: precise, reliable, technically sophisticated,
fast, and trustworthy.

- Target: **desktop application** (1280 / 1440 / 1920 px and ultrawide), implemented in
  **QML / Qt Quick**, controlled with **mouse + keyboard**, showing **dense but readable**
  information.
- This is a **desktop app shell**, NOT a website and NOT a mobile app. Use a fixed left
  sidebar + top header + content grid. No hamburger menus, no mobile bottom tabs, no
  scroll-jacking.
- **Avoid**: generic SaaS dashboards, banking apps, crypto dashboards, colorful startup
  landing pages, consumer/marketing aesthetics. Do NOT copy Apple's visual identity, but
  aim for Apple-level polish married to enterprise precision.

## 2. VISUAL DIRECTION — "Premium Glass + Technical + Futuristic"
Combine three languages:

**(a) Premium glassmorphism (subtle, professional).**
Translucent surfaces, gentle background blur, layered panels, soft 1px hairline borders,
low-opacity glass cards, depth via shadows + restrained gradients. Use glass sparingly and
never at the cost of readability. Do NOT flood the screen with transparent panels.

**(b) Technical / engineering aesthetic.**
Thin separators, structured grids, technical sans-serif type, compact data presentation,
small luminous status indicators, precise spacing, clean flat charts (no unnecessary 3D),
small metadata labels, system-style controls, one consistent geometric icon set.

**(c) Futuristic (restrained).**
Subtle glow, restrained gradients, elegant accent lighting, layered depth, small luminous
status dots, sophisticated dark surfaces. **Avoid**: neon overload, cyberpunk, gaming UI,
excessive glowing borders, giant gradients.

Result must read as **professional futuristic engineering software**, not a video game.

## 3. COLOR SYSTEM (use these exact values)
**Foundation (dark, cool neutral):**
- Background base (near-black matte charcoal): `#0B0E14`
- Surface 1 (deep charcoal): `#12161F`
- Surface 2 (graphite): `#1A1F2B`
- Slate / muted blue-gray: `#2A3140`

**Glass material fills (over the dark base):**
- Glass primary: `rgba(255,255,255,0.04)`
- Glass elevated: `rgba(255,255,255,0.07)`
- Glass modal: `rgba(16,20,28,0.92)`
- Hairline border: `rgba(255,255,255,0.10)`
- Strong border: `rgba(255,255,255,0.16)`

**Text:**
- Primary: `#E9EDF4`
- Secondary: `#9AA6B6`
- Metadata / tertiary: `#606B7C`

**Accents (limited and purposeful — see Mode section):**
- Brand / shared: refined **indigo** `#6366F1` (used for the app logo mark and cross-mode brand continuity only)
- Operations mode accent: **electric blue** `#3D8BFF`
- Analysis mode accent: **refined cyan** `#22D3EE`

**Status (professional, never alarming):**
- Success: `#2FBF71`
- Warning: `#F2A93B` (amber)
- Error: `#E5484D` (refined red)
- Info: `#3D8BFF`

Ensure WCAG AA contrast for all text on the dark base.

## 4. TWO-MODE UI (prominent toggle — "Operate" vs "Analyze")
The app has a single elegant, technically-styled, compact **mode toggle** in the header
(a glass pill with two segments, each with a small geometric icon: a pulse/activity glyph
for Operate, a chart glyph for Analyze). Both modes share the SAME glass system,
typography, spacing, navigation, and components — only the **accent hue and content
emphasis** change, so they feel like one product with two faces.

- **Operate mode** (accent = electric blue `#3D8BFF`): real-time control & monitoring.
  Emphasis on live status, telemetry, open operations/alerts, command palette, device and
  system health. Active navigation and primary actions glow blue.
- **Analyze mode** (accent = refined cyan `#22D3EE`): analytics & planning. Emphasis on
  charts, trends, reports, tables, capacity planning. Active navigation and primary actions
  glow cyan.

The indigo brand mark stays constant in both modes for identity continuity. The mode switch
is a smooth crossfade (<200ms) — intentional and premium, never jarring.

## 5. APPLICATION SHELL (desktop)
**Left vertical navigation (compact, professional, 280px expanded / 72px collapsed):**
- Top: geometric app logo mark (indigo) + "Titan Controls" wordmark + version chip
  `STC 1.12.0`.
- Primary nav (minimal geometric icons + labels): Dashboard, Operations, Projects, Tasks,
  Resources, Activity.
- Secondary group: Tools, Integrations.
- Collapse toggle: rail shrinks to icon-only (72px) with tooltips on hover.
- Active item: subtle glass depth + accent left-bar + soft accent glow + accent-tinted text.
- Bottom: user/profile (avatar + name + role), Settings, and a System Status indicator
  (small luminous dot: green / amber / red).

**Top header (visually connects sidebar + content):**
- Left: current page title (Inter, ~22px/600) + contextual subtitle/breadcrumb.
- Right cluster: global **Search / command palette** affordance (glass, search icon +
  shortcut hint `⌘K`), **Notifications** bell with count badge, **System status** cluster,
  the **Mode toggle**, and user controls (avatar menu).
- One hairline divider under the header; header is a translucent glass bar over content.

**Main content area:** responsive CSS/Grid layout. Supports summary cards, data tables,
charts, activity feeds, detail panels, filters, search, pagination, forms, dialogs, empty /
loading / error states. High information density, still readable.

## 6. COMPONENT SYSTEM (design every component in one consistent language)
Use these component names (they map 1:1 to the existing QML layer, so keep the naming):
`GlassCard`, `NavigationItem`, `Header`, `ModeToggle`, `Button` (primary / secondary /
ghost / danger), `IconButton`, `SearchBox`, `InputField`, `SelectField`, `Toggle`,
`Checkbox`, `DataTable`, `StatusBadge`, `MetricCard`, `ChartCard`, `Dialog`, `Toast`,
`Tabs`, `Pagination`, `Dropdown`, `Tooltip`, `LoadingIndicator`.

Shared rules for ALL components:
- Corner radius: **8px** for cards / inputs / buttons (restrained, not pill); **4px** for
  chips / checkboxes; **16px** for modals; status dots / pills may be fully round.
- 1px hairline borders on every surface (borders carry the edge even when a shadow is present).
- Strict **8px spacing grid**: 4 / 8 / 16 / 24 / 32 / 48.
- Control heights: 32 / 36 / 40px.
- Same typography scale and same glass material levels everywhere.

## 7. INTERACTION STATES (every major component)
Show these states clearly with minimal animation: `default`, `hover`, `pressed`
(scale 0.98), `focused` (2px accent ring), `selected` (accent tint fill), `disabled`
(recedes one layer, no glow), `loading` (indeterminate indicator), `success`, `warning`,
`error`. Never rely on colour alone — pair every status colour with a label or icon.

## 8. TYPOGRAPHY
Professional modern sans-serif. Use **Inter** (fallback Segoe UI). Type scale:
- App title: 15px / 600
- Page title: 22px / 600 (slight −0.01em)
- Section heading: 14px / 600, uppercase, +0.04em tracking
- Card title: 14px / 600
- Body: 13–14px / 400 (workhorse for grids & sidebars)
- Secondary: 12px / 400
- Metadata: 11px / 500, +0.02em, muted
- Label: 12px / 600
- Numerical statistic: 28–34px / 600, **tabular (monospaced) numerals** for precise figures

Prioritize crisp numerical presentation and a strong data hierarchy.

## 9. ICONOGRAPHY
One consistent **minimal geometric icon set** (thin 1.5px stroke, 20–24px), monochrome
using `currentColor`; accent colour only on active/important items. No mixing of icon
styles. (Conceptually matches Material Symbols Outlined, already used by the product.)

## 10. GLASS MATERIAL LEVELS (define and use all five)
- **Background**: `#0B0E14`, near-matte, with a very faint radial gradient toward the top.
- **Primary surface**: `rgba(255,255,255,0.04)` + blur + 1px `rgba(255,255,255,0.10)` border.
- **Elevated surface**: `rgba(255,255,255,0.07)` + stronger soft shadow.
- **Interactive surface**: accent tint `rgba(accent,0.10)` on hover / selection.
- **Modal surface**: `rgba(16,20,28,0.92)` + blur + stronger border + elevation shadow.
Use blur/transparency carefully; readability is non-negotiable.

## 11. QML / QT QUICK IMPLEMENTATION AWARENESS (keep it real)
Design realistically for Qt Quick so the output is implementable:
- Standard rectangular layouts, anchors, Row / Column / Grid.
- Reusable components; scalable cards; standard controls; vector (SVG) icons.
- Simple linear gradients only; one soft drop shadow per surface (no stacked heavy shadows).
- Restrained animations (opacity / small translate, <200ms).
- **Glass in QML**: true backdrop blur is expensive, so fake glass with **layered
  translucent fills + hairline borders**; reserve genuine backdrop blur for overlays only
  (modals, command palette, popovers). Stitch should depict real blur on those overlays and
  imply it elsewhere through translucency + borders.
- Treat the design as a **component system**, not isolated screens.

## 12. RESPONSIVE DESKTOP BEHAVIOR
Adapt gracefully across 1280 / 1440 / 1920 / ultrawide. Sidebar collapses to icon rail.
Cards reflow in the grid. Tables stay usable at 1280px (horizontal scroll only inside the
table container when unavoidable). No single fixed resolution.

## 13. MOTION
Subtle, functional, short (<200ms), smooth easing: navigation transition, mode-switch
crossfade, dialog scale+fade, card hover lift, loading indicator, success/error toast.
Never make the app feel slow.

## 14. SCREENS TO GENERATE (same system throughout)
Produce a **design-system overview board** first (colour tokens, type scale, the five glass
material swatches, and a component gallery showing every component in all its states), then
these screens — render each in the specified mode(s):

1. **Application shell** — sidebar + header + content frame, in **both Operate and Analyze**
   modes (show the mode toggle prominently).
2. **Dashboard — Operate mode**: MetricCards (Active Operations, Open Tasks, System Load,
   Open Alerts), ChartCards (line throughput trend, bar utilization, donut status
   distribution), recent activity feed, alerts panel.
3. **Dashboard — Analyze mode**: heavier analytics emphasis — multi-metric charts, a trend
   table, capacity/forecast cards, report shortcuts.
4. **Data / table view** (e.g., Operations or Tasks): DataTable with column sorting, a
   filter bar, search, row selection, status badges, pagination, hover/selected states, and
   contextual row actions.
5. **Detailed record view** (e.g., Operation or Project detail): master-detail layout —
   header with status + actions, left properties/metadata panel, right telemetry/activity
   stream.
6. **Create / edit form** (e.g., New Operation / Edit Task): labeled fields, helper text,
   inline validation + error states, SelectField, Toggle, Checkbox, date field, numeric
   input, footer action bar (Cancel / Save).
7. **Settings**: left section nav, grouped settings GlassCards, toggles, selects, a sticky
   save bar.
8. **Notifications**: list with read/unread distinction, category filters, status dots.
9. **Modal dialogs** (all using the glass modal material): confirmation, delete warning
   (danger styling), detailed-record dialog, edit-in-modal, system notification.
10. **Empty states** (muted 40px icon + headline + description + one primary action).
11. **Loading states** (compact indeterminate indicator / skeleton lines — keep repaint
    cheap, no full-area shimmer).
12. **Error states** (icon + message + retry action).
13. Show **both interface modes** for the shell and at least the dashboard.

For every screen keep the same spacing, typography, components, colours, glass materials, and
interaction language, so the result looks like **one coherent premium desktop product**.
Prioritize usability and information hierarchy over visual decoration.

## 15. OUTPUT INSTRUCTIONS
- First deliver the **design-system board** (tokens + glass materials + component gallery
  with all states). This is the contract the screens must follow.
- Then deliver the screens listed above. For multi-mode screens, present Operate and Analyze
  side by side or as labelled variants.
- Keep the aesthetic: **premium, glassy, technical, futuristic, professional, restrained,
  and production-ready.**
- Do not introduce colours or components outside this system.

---

# FOLLOW-UP PROMPTS (paste after the master prompt, one at a time, to refine)

**A. Design-system board (if not auto-generated):**
> Generate the design-system overview board first: colour tokens (foundation, glass fills,
> accents, status), the Inter type scale with tabular numerals, the five glass material
> swatches (background / primary / elevated / interactive / modal), and a component gallery
> showing GlassCard, NavigationItem, Button (4 variants), IconButton, SearchBox, InputField,
> SelectField, Toggle, Checkbox, StatusBadge, MetricCard, ChartCard, Dialog, Toast, Tabs,
> Pagination, Dropdown, Tooltip, LoadingIndicator — each in default, hover, pressed, focused,
> selected, disabled, loading, success, warning, error states. Keep 8px grid and 8px radius.

**B. Dashboard — Operate mode:**
> Design the Operate-mode Dashboard. Header shows title "Operations Center" + the mode
> toggle set to Operate (electric-blue accent). 4 MetricCards across the top (Active
> Operations, Open Tasks, System Load %, Open Alerts) each with title, big tabular metric,
> secondary delta, trend arrow, small icon, and a status dot. Below: a 2-column row with a
> line chart (throughput, 24h) and a bar chart (utilization by subsystem); a donut chart
> (status distribution) beside a "Recent Activity" feed and an "Open Alerts" panel with
> severity badges. All on glass cards, blue accent for active/selected, dense but readable.

**C. Dashboard — Analyze mode:**
> Redesign the same dashboard shell in Analyze mode (cyan `#22D3EE` accent, mode toggle set
> to Analyze). Shift emphasis to analytics: larger multi-series line/area chart, a capacity
> forecast panel, a trend table with sortable columns, and report shortcut cards. Keep the
> exact same layout grid, spacing, glass materials, and component shapes as the Operate
> dashboard — only the accent hue and content emphasis differ.

**D. Data table view:**
> Design a data/table view (Operations or Tasks) as a GlassCard containing: a filter bar
> (search box + 2–3 SelectFields + a Toggle for "only active"), a DataTable with sortable
> column headers, row hover + selected states, a leading status badge column, right-aligned
> numeric columns with tabular numerals, contextual icon actions on hover, and a footer with
> row-count text + Pagination. Show the table in both default and a "row selected" state.

**E. Detailed record view:**
> Design a master-detail record view (e.g., an Operation detail). Top: a GlassCard header
> with the record name, a StatusBadge, metadata chips (owner, created, priority), and an
> action bar (Edit, Run, More). Body split into a left properties panel (labeled fields,
> read-only) and a right telemetry/activity stream with timestamps. Use subtle separators,
> not heavy borders. Keep the active mode's accent for focus and active states.

**F. Create / edit form:**
> Design a create/edit form (New Operation / Edit Task) on a GlassCard. Fields: text
> InputFields with labels + helper text, a SelectField, a date field, a numeric input, a
> Toggle, and Checkboxes. Show three states: (1) default with focus ring on the first field,
> (2) validation/error state with red helper text + red border on invalid fields, (3) a
> success toast on save. Sticky footer with Cancel (ghost) and Save (primary) buttons.

**G. Settings:**
> Design Settings: left vertical section nav (General, Appearance, Notifications, Integrations,
> Security) and a right scroll area of grouped GlassCards. Each group has a heading,
> description, and controls (Toggles, SelectFields, IconButtons). A sticky bottom save bar
> appears when a value changes. Keep the 8px grid and hairline-bordered cards.

**H. Notifications:**
> Design the Notifications screen: a left category filter (All, Alerts, System, Mentions)
> with unread counts, and a list of notification rows — unread rows have an accent left-bar
> + slightly elevated glass; read rows are quieter. Each row: small icon, title, body,
> relative timestamp, and a status dot. Hover reveals a "mark read / dismiss" action.

**I. Modal dialogs:**
> Design a set of modal dialogs on the glass modal surface (rgba(16,20,28,0.92) + blur +
> strong border + elevation): (1) Confirmation (title, body, Cancel + Confirm), (2) Delete
> warning (danger styling — red icon, red Confirm button, clear consequence text), (3)
> detailed-record dialog, (4) edit-in-modal form, (5) system notification toast-style dialog.
> Show the dialog centered over a dimmed app shell (scrim ~55% on dark) with a scale+fade
> entrance.

**J. Empty / loading / error states:**
> Design three system states as reusable panels: (1) Empty state — muted 40px geometric icon,
> headline, one-line description, one primary action; (2) Loading state — compact
> indeterminate indicator (three-dot pulse or thin spinner) with a status message, plus a
> light skeleton-line variant for a card; (3) Error state — refined-red icon, headline,
> message, and a Retry button. Keep them on the same glass material as the rest of the app.

**K. Mode toggle close-up:**
> Show a close-up of the ModeToggle component in three states: Operate-active (blue glow on
> the Operate segment), Analyze-active (cyan glow on the Analyze segment), and the
> mid-transition crossfade. Make it a compact glass pill, technically styled, with a pulse
> icon and a chart icon. It must clearly read as one control switching the app's accent.

**L. Responsive check (1440 vs 1280 vs 1920):**
> Re-render the Operate dashboard at 1920px (expanded grid, more cards per row), 1440px
> (default), and 1280px (sidebar collapsed to icon rail, table scrolls inside its container).
> Confirm spacing, typography, and component sizes stay consistent and nothing breaks or
> overflows horizontally.

---

# NOTES FOR THE HUMAN (not part of the prompt)
- The colour/type/spacing/radius values above were chosen to **extend the existing STC design
  system** (Inter, 8px grid, radius 8, indigo brand) into a dark glass language, so the
  Stitch output maps cleanly onto `ui/Stc/Components/*` and `docs/DESIGN_SYSTEM.md`.
- If you want a different two-mode concept (e.g., **Live vs Plan**, or **Light vs Dark**),
  swap the names/hues in §4 — the rest of the prompt stays valid.
- Stitch may drift across turns; re-paste §3 (colours) and §6 (components) if a later screen
  breaks the system.
