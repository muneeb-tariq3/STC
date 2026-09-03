pragma Singleton
import QtQuick
import Stc.Theme

/*
 * Resolved theme.
 *
 * Components read `Theme.*`, never `Tokens.*`. This indirection is what lets
 * the same component tree render either mode: only the palette pointer below
 * changes.
 *
 * STC ships two visually distinct themes on one architecture:
 *
 *   Normal Mode   (isDark === false)  refined light productivity environment
 *   Advanced Mode (isDark === true)   futuristic technical command centre
 *
 * They are selected through the existing `ui.theme` preference — "light" is
 * Normal, "dark" is Advanced, "system" follows the OS. `Theme.isDark` follows
 * the Python-side ThemeBridge, which owns the persisted choice; `Main.qml`
 * binds it here at startup because a singleton cannot reach a context property.
 *
 * `Theme.mode` / `Theme.advanced` are the names components use when a treatment
 * genuinely differs between the two (a glow, a panel edge, a grid overlay) —
 * never for colour, which always comes from a role below.
 */
QtObject {
    id: theme

    // Written by Main.qml from the ThemeCtl bridge. Defaults keep this file
    // loadable standalone in a QML preview tool.
    property bool isDark: false
    property bool reducedMotion: false

    readonly property string mode: isDark ? "advanced" : "normal"
    readonly property bool advanced: isDark
    readonly property QtObject _p: isDark ? Tokens.advanced : Tokens.normal

    // ---------------------------------------------------------------------
    // Surfaces — canvas up to the highest floating panel
    // ---------------------------------------------------------------------
    readonly property color background:      _p.background
    readonly property color surface:         _p.surface
    readonly property color surfaceLow:      _p.surfaceLow
    readonly property color surfaceCard:     _p.surfaceCard
    readonly property color surfaceElevated: _p.surfaceElevated
    readonly property color surfaceHover:    _p.surfaceHover
    readonly property color surfaceSunken:   _p.surfaceSunken
    readonly property color surfaceInput:    _p.surfaceInput

    // ---------------------------------------------------------------------
    // Content
    // ---------------------------------------------------------------------
    readonly property color text:              _p.text
    readonly property color textMuted:         _p.textMuted
    readonly property color textSubtle:        _p.textSubtle
    readonly property color textOnPrimary:     _p.textOnAccent
    readonly property color textOnPrimarySoft: _p.textOnAccentSoft

    // ---------------------------------------------------------------------
    // Lines
    // ---------------------------------------------------------------------
    readonly property color border:       _p.border
    readonly property color borderStrong: _p.borderStrong
    readonly property color borderSubtle: _p.borderSubtle
    readonly property color divider:      _p.divider

    // ---------------------------------------------------------------------
    // Brand / accent
    // ---------------------------------------------------------------------
    readonly property color primary:      _p.accent
    readonly property color primaryHover: _p.accentHover
    readonly property color primarySoft:  _p.accentSoft
    readonly property color accent:       _p.accent

    readonly property color navActiveFill: _p.navActiveFill
    readonly property color navActiveText: _p.navActiveText
    readonly property color navActiveBar:  _p.navActiveBar

    readonly property color secondary:     _p.secondary
    readonly property color secondarySoft: _p.secondarySoft

    // ---------------------------------------------------------------------
    // Status
    // ---------------------------------------------------------------------
    readonly property color success:     _p.success
    readonly property color successText: _p.successText
    readonly property color successFill: _p.successFill

    readonly property color warning:     _p.warning
    readonly property color warningText: _p.warningText
    readonly property color warningFill: _p.warningFill

    readonly property color danger:      _p.danger
    readonly property color dangerText:  _p.dangerText
    readonly property color dangerFill:  _p.dangerFill

    readonly property color info:        _p.info
    readonly property color infoText:    _p.infoText
    readonly property color infoFill:    _p.infoFill

    // ---------------------------------------------------------------------
    // Interaction states
    // ---------------------------------------------------------------------
    readonly property color pressedOverlay: _p.pressedOverlay
    readonly property color selectedFill:   _p.selectedFill
    readonly property color focusRing:      _p.focusRing
    readonly property color disabledFill:   _p.disabledFill
    readonly property color disabledText:   _p.disabledText

    readonly property color overlayScrim:   _p.scrim

    // ---------------------------------------------------------------------
    // Mode character — a glow, a panel edge highlight, a faint technical grid.
    // Inert in Normal Mode (transparent / white hairline); the command-centre
    // treatment in Advanced Mode.
    // ---------------------------------------------------------------------
    readonly property color glow:      _p.glow
    readonly property color gridLine:  _p.gridLine
    readonly property color panelEdge: _p.panelEdge
    readonly property bool glowEnabled: advanced && effectsEnabled

    // ---------------------------------------------------------------------
    // Pass-through scales — components read these from Theme so they never
    // need to import Tokens.
    // ---------------------------------------------------------------------
    readonly property var space: Tokens.space
    readonly property var radius: Tokens.radius
    readonly property var type: Tokens.type
    readonly property var layout: Tokens.layout
    readonly property var elevation: Tokens.elevation

    readonly property var _installedFonts: Qt.fontFamilies()
    readonly property string fontFamily:
        _installedFonts.indexOf(Tokens.fontFamily) >= 0 ? Tokens.fontFamily
                                                        : Tokens.fontFamilyFallback
    readonly property string monoFamily:
        _installedFonts.indexOf(Tokens.monoFamily) >= 0 ? Tokens.monoFamily
      : _installedFonts.indexOf(Tokens.monoFamilyFallback) >= 0 ? Tokens.monoFamilyFallback
      : "monospace"
    readonly property string iconFontFamily: "Material Symbols Outlined"
    readonly property bool iconFontAvailable:
        _installedFonts.indexOf(iconFontFamily) >= 0

    // ---------------------------------------------------------------------
    // Motion — every duration flows through here so "reduced motion" is a
    // single switch. Advanced Mode uses the same base timings (productivity)
    // and only differs in the pulse/glow envelope.
    // ---------------------------------------------------------------------
    readonly property int durationFast:     reducedMotion ? 0 : Tokens.motion.fast
    readonly property int durationNormal:   reducedMotion ? 0 : Tokens.motion.normal
    readonly property int durationSlow:     reducedMotion ? 0 : Tokens.motion.slow
    readonly property int durationEmphasis: reducedMotion ? 0 : Tokens.motion.emphasis
    readonly property int pulseDuration:    Tokens.motion.pulse
    readonly property int easing: Tokens.motion.easing
    readonly property int easingInOut: Tokens.motion.easingInOut
    readonly property real pressScale: reducedMotion ? 1.0 : Tokens.motion.pressScale

    // Drop shadows and the Advanced-Mode glow are the most expensive things the
    // design asks for. On reduced motion (which STC also enables on low-end
    // hardware) they are replaced by a hairline border — the layering is
    // preserved without the per-frame blur cost.
    readonly property bool effectsEnabled: !reducedMotion

    // ---------------------------------------------------------------------
    // Responsive helpers — called by PageScaffold and components
    // ---------------------------------------------------------------------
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
