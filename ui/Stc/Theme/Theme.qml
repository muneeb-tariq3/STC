pragma Singleton
import QtQuick
import Stc.Theme

/*
 * Resolved theme.
 *
 * Components read `Theme.*`, never `Tokens.*`. This indirection is what lets
 * the same component tree render light or dark: only the role assignments
 * below change.
 *
 * The supplied design is light-only ("White-first philosophy"). The dark
 * palette here is DERIVED, not supplied — see docs/DESIGN_SYSTEM.md, where
 * each derived value is listed. It exists so the architecture supports a dark
 * scheme; it is not a claim about the designer's intent.
 *
 * `Theme.isDark` follows the Python-side ThemeBridge, which owns the persisted
 * preference.
 */
QtObject {
    id: theme

    // Writable, not bound: a singleton cannot reliably reach a context
    // property, so Main.qml binds these to the ThemeCtl bridge at startup.
    // Left at their defaults, this file still loads standalone in a QML
    // preview tool.
    property bool isDark: false
    property bool reducedMotion: false

    // ---------------------------------------------------------------------
    // Surfaces
    // ---------------------------------------------------------------------
    readonly property color background:  isDark ? "#15171a" : Tokens.color.background
    readonly property color surface:     isDark ? "#1a1d21" : Tokens.color.surface

    // Layer 1 — sidebar. Ghost gray, no shadow.
    readonly property color surfaceLow:  isDark ? "#1f2226" : Tokens.color.surfaceContainer

    // Layer 2 — cards and panels. Pure white on light.
    readonly property color surfaceCard: isDark ? "#24282d" : Tokens.color.surfaceContainerLowest

    // Hover fill for rows and nav items.
    readonly property color surfaceHover: isDark ? "#2b3037" : Tokens.color.surfaceContainerHigh
    readonly property color surfaceSunken: isDark ? "#141619" : Tokens.color.surfaceContainerLow

    // ---------------------------------------------------------------------
    // Content
    // ---------------------------------------------------------------------
    readonly property color text:        isDark ? "#e7eaee" : Tokens.color.textOnSurface
    readonly property color textMuted:   isDark ? "#a2a8b4" : Tokens.color.textOnSurfaceVariant
    readonly property color textSubtle:  isDark ? "#7c828e" : Tokens.color.outline
    readonly property color textOnPrimary: Tokens.color.textOnPrimary

    // ---------------------------------------------------------------------
    // Lines
    // ---------------------------------------------------------------------
    readonly property color border:      isDark ? "#31363d" : Tokens.color.outlineVariant

    // Table rules and card hairlines. The design calls for a very light
    // #F1F5F9-class line, lighter than the outline-variant token.
    readonly property color borderSubtle: isDark ? Qt.rgba(1, 1, 1, 0.06)
                                                 : Qt.rgba(0.05, 0.05, 0.1, 0.06)

    // ---------------------------------------------------------------------
    // Brand
    // ---------------------------------------------------------------------
    readonly property color primary:     isDark ? "#6f66ff" : Tokens.color.primary
    readonly property color primaryHover: isDark ? "#8079ff" : Tokens.color.primaryContainer
    readonly property color primarySoft:  isDark ? Qt.rgba(0.44, 0.40, 1.0, 0.16)
                                                 : Tokens.color.primaryFixed
    readonly property color textOnPrimarySoft: isDark ? "#c3c0ff" : Tokens.color.textOnPrimaryFixed

    // The active sidebar item: primary-container fill, on-primary-container
    // text — taken directly from the page designs.
    readonly property color navActiveFill: isDark ? "#3b34b8" : Tokens.color.primaryContainer
    readonly property color navActiveText: isDark ? "#e4e2ff" : "#ffffff"

    readonly property color secondary:   isDark ? "#93a3ba" : Tokens.color.secondary
    readonly property color secondarySoft: isDark ? "#2a3442" : Tokens.color.secondaryContainer

    // ---------------------------------------------------------------------
    // Status
    // ---------------------------------------------------------------------
    readonly property color success:     Tokens.color.success
    readonly property color successText: isDark ? "#5ddb90" : Tokens.color.textOnSuccessContainer
    readonly property color successFill: isDark ? Qt.rgba(0.086, 0.639, 0.290, 0.18)
                                               : Tokens.color.successContainer

    readonly property color warning:     Tokens.color.warning
    readonly property color warningText: isDark ? "#f4c26a" : Tokens.color.textOnWarningContainer
    readonly property color warningFill: isDark ? Qt.rgba(0.961, 0.620, 0.043, 0.18)
                                               : Tokens.color.warningContainer

    readonly property color danger:      isDark ? "#ff6b6b" : Tokens.color.error
    readonly property color dangerText:  isDark ? "#ffb4ab" : Tokens.color.textOnErrorContainer
    readonly property color dangerFill:  isDark ? Qt.rgba(0.73, 0.10, 0.10, 0.18)
                                               : Tokens.color.errorContainer

    readonly property color overlayScrim: Qt.rgba(0, 0, 0, isDark ? 0.55 : 0.28)

    // ---------------------------------------------------------------------
    // Pass-through groups — components read spacing/type/radius from Theme so
    // they never need to import Tokens at all.
    // ---------------------------------------------------------------------
    readonly property var space: Tokens.space
    readonly property var radius: Tokens.radius
    readonly property var type: Tokens.type
    readonly property var layout: Tokens.layout
    readonly property var elevation: Tokens.elevation
    // Resolved against the fonts this machine actually has. Evaluated once
    // per session, not per component.
    readonly property var _installedFonts: Qt.fontFamilies()
    readonly property string fontFamily:
        _installedFonts.indexOf(Tokens.fontFamily) >= 0 ? Tokens.fontFamily
                                                        : Tokens.fontFamilyFallback
    readonly property string iconFontFamily: "Material Symbols Outlined"
    readonly property bool iconFontAvailable:
        _installedFonts.indexOf(iconFontFamily) >= 0

    // ---------------------------------------------------------------------
    // Motion — every duration flows through here so "reduced motion" is a
    // single switch rather than a hunt through every component.
    // ---------------------------------------------------------------------
    readonly property int durationFast:   reducedMotion ? 0 : Tokens.motion.fast
    readonly property int durationNormal: reducedMotion ? 0 : Tokens.motion.normal
    readonly property int durationSlow:   reducedMotion ? 0 : Tokens.motion.slow
    readonly property int easing: Tokens.motion.easing
    readonly property real pressScale: reducedMotion ? 1.0 : Tokens.motion.pressScale

    // Drop shadows are the most expensive thing the design asks for. On
    // reduced-motion (which STC also enables on low-end hardware) they are
    // replaced by a hairline border, preserving the layering without the
    // per-frame blur cost.
    readonly property bool effectsEnabled: !reducedMotion

    // Responsive helpers — called by PageScaffold and components
    function pageMarginFor(width) {
        if (width < Tokens.layout.breakpointSm)
            return Tokens.layout.pageMarginXs;
        if (width < Tokens.layout.breakpointMd)
            return Tokens.layout.pageMarginSm;
        if (width < Tokens.layout.breakpointLg)
            return Tokens.layout.pageMarginMd;
        if (width < Tokens.layout.breakpointXl)
            return Tokens.layout.pageMarginLg;
        return Tokens.layout.pageMarginXl;
    }

    function isNarrowScreen(width) {
        return width < Tokens.layout.breakpointMd;
    }

    function isTablet(width) {
        return width >= Tokens.layout.breakpointSm && width < Tokens.layout.breakpointMd;
    }

    function isDesktop(width) {
        return width >= Tokens.layout.breakpointLg;
    }

    // The sidebar presentation for a given window width. One place decides the
    // three states, so the shell and the sidebar can never disagree.
    function sidebarModeFor(width) {
        if (width < Tokens.layout.breakpointNarrow)
            return Tokens.layout.sidebarModeNarrow;
        if (width < Tokens.layout.breakpointLg)
            return Tokens.layout.sidebarModeCompact;
        return Tokens.layout.sidebarModeWide;
    }

    function isNarrowWindow(width) {
        return width < Tokens.layout.breakpointNarrow;
    }
}
