# STC QML Redesign — Progress

_Live checklist. Updated as work lands. Legend: `[ ]` todo · `[~]` in progress · `[x]` done._

## Phase 1 — Inspect
- [x] Read Main.qml, all 41 components, all 17 pages, both Theme files
- [x] Read QML-facing Python (app.py, 8 bridges, settings_service, navigation_bridge)
- [x] Read test harness (test_architecture.py, tests/pages/*)
- [x] Baseline test run — 235 passed, 5 skipped

## Phase 2 — Audit
- [x] Frontend architecture map + bug list delivered (see first response)
- [x] Memory notes written (`~/.claude/.../memory/`)
## Phase 3 + 4 — Theme system + two modes (foundation)
- [x] `Tokens.qml` — two full semantic palettes (normal / advanced) + shared scales
- [x] `Theme.qml` — resolve palette per mode, preserve every existing role, add new roles
- [x] `Main.qml` — Theme binding unchanged; Header wired to page label; canvas wash (Advanced); scrim fix
- [x] `SettingsPage.qml` — "Mode": Normal / Advanced / Auto  (values stay light/dark/system)
- [x] `docs/DESIGN_SYSTEM.md` + `docs/QML_ARCHITECTURE.md` — two-mode + motion notes

## Phase 5 — Primitives (design system rework)
- [x] Surface (mode-aware elevation: soft shadow / blue ambient + panel edge)
- [x] StcText (mono option; color transition; keep variants)
- [x] StcButton (states: hover/press/focus/disabled; convex highlight; no per-button glow)
- [x] IconButton (hover ring, focus, disabled)
- [x] StcTextField (recessed input surface, 2px focus + advanced halo, hover)
- [x] Badge (real info tone; advanced hairline)
- [x] Divider (Theme.divider) / ProgressBar (leading-edge highlight) / Icon (color transition)

## Phase 5 — Composites & shell
- [x] Card (icon tile) / StatCard (mono figure, corner marker) / SectionHeader (accent tick)
- [x] EmptyState (haloed icon) / LoadingState (scan bar in Advanced) / Toast (wraps — BUG-9)
- [x] Sidebar (wordmark, nav section, profile card) / NavigationItem (active rail + glow) / Header (context label, seam)
- [x] PageScaffold (accent overline)
- [x] CommandPalette (accent cursor, real empty-state height) / VoiceOverlay (focus fix)
- [x] SegmentedControl (+ Left/Right/Home/End keyboard, focus ring) / Toggle (focus ring, Advanced glow)
- [x] Form* (recessed input surface, hover borderStrong) / ConfirmDialog (via Surface)

## Phase 5 — Entity rows (polish + fixes)
- [x] TaskRow (hover tick, rounded check) / ProjectCard / NoteCard (pin edge) / EventRow (mono times) / ActivityRow (tinted tile)
- [x] ResourceRow / ApplicationRow (tinted tiles) / SettingRow (inherits)
- [x] SearchResultCard / SourceStatusRow (inherits) / CodeBlock (mono fix)

## Phase 3 — Bug fixes
- [x] BUG-1 CodeBlock monospace font -> Theme.monoFamily
- [x] BUG-2 CommandPalette empty-state clipped -> panel reserves 170px body when no match
- [x] BUG-3 CommandPalette stale currentIndex -> onResultsChanged resets to 0
- [x] BUG-4 Main.qml drawer scrim -> opacity drives visible; MouseArea gated
- [x] BUG-5 TasksPage/NotificationsPage/ResourcesPage -> dropped add/remove transitions (model is full-reset array)
- [x] BUG-6 VoiceOverlay -> forceActiveFocus() when confirming, release when cleared
- [x] BUG-7 SegmentedControl -> keyboard nav + focus ring (kept fillWidth default to protect layout test)
- [~] BUG-8 press scale kept at 0.985 + disabled under reduced motion; label rendering unchanged (full fix = distance-field, regresses small-text crispness on Windows) — documented
- [x] BUG-9 Toast -> wraps, dynamic height, responsive width
- [ ] BUG-10 ListView interactive:false contentHeight sizing — DOCUMENTED as known perf note (collections are small; changing to a real model is a larger change, out of scope)

## Phase 6 — Verify
- [x] `tests/test_architecture.py` — 26 passed (no hardcoded colours, no on* props, etc.)
- [x] `tests/pages/` (every page builds + overflow at 1920..360) — 113 passed
- [x] Both modes x every page x {1440,1024,768}: ZERO QML binding/anchor/reference warnings
      (temp smoke test caught + fixed one pre-existing bug in ResearchPage, then removed)
- [x] Full suite: 231 passed, 5 skipped. 4 failures are PRE-EXISTING flaky `test_chat_service.py`
      (real-model output variance) — identical on the clean tree with changes stashed. Zero regressions.
- [x] BUG-EXTRA ResearchPage stage-strip `parent.current` -> undefined (pulse never ran) — fixed

## Pages
- [x] DashboardPage — greeting hero, banner accent, mono figures, feed rows
- [x] Settings — "Mode": Normal / Advanced / Auto (values unchanged: light/dark/system)
- [x] Every other page inherits the redesign via the shared primitives; layout test confirms no overflow

## DONE — see final summary in chat.
