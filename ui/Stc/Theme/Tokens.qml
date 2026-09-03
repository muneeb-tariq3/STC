pragma Singleton
import QtQuick

/*
 * Design tokens.
 *
 * Two complete semantic palettes with an identical shape — `normal` and
 * `advanced` — plus the shared, mode-independent scales (type, spacing, radius,
 * elevation, motion, layout). `Theme.qml` picks one palette per the active mode
 * and exposes flat role names; components read `Theme`, never `Tokens`.
 *
 * The two palettes are the "two distinct themes" the product ships:
 *
 *   normal    — Normal Mode. A refined light productivity environment: calm
 *               near-white canvas, graphite text, one restrained indigo accent,
 *               low visual noise, hairline separation. Maps to ui.theme "light".
 *
 *   advanced  — Advanced Mode. A high-end technical command centre: deep
 *               blue-black planes, cool off-white text, an electric-blue accent
 *               with controlled glow, brighter status colours, technical panel
 *               treatments (edge highlight, faint grid). Maps to ui.theme
 *               "dark". Not a "hacker" look — restrained, data-forward.
 *
 * The light values still trace back to design/titan_controls_core/DESIGN.md
 * (indigo family, 8px grid, Inter, the elevation model). The advanced palette
 * is a deliberate second identity built on the same relationships: the tonal
 * step between layers, the muted-vs-primary text ratio, and the "status is
 * never colour alone" rule are all preserved.
 */
QtObject {
    id: tokens

    // =====================================================================
    // NORMAL MODE — light, productivity
    // =====================================================================
    readonly property QtObject normal: QtObject {
        // --- surfaces (canvas -> raised) ---
        readonly property color background:      "#f4f5f7"
        readonly property color surface:         "#fafbfc"
        readonly property color surfaceLow:      "#eef0f3"   // sidebar / sub-nav plane
        readonly property color surfaceCard:     "#ffffff"   // cards, panels
        readonly property color surfaceElevated: "#ffffff"   // modals, popovers (carried by shadow)
        readonly property color surfaceHover:    "#eceef2"
        readonly property color surfaceSunken:   "#e9ebef"   // tracks, insets
        readonly property color surfaceInput:    "#ffffff"

        // --- text ---
        readonly property color text:            "#1b1f24"
        readonly property color textMuted:       "#565d67"
        readonly property color textSubtle:      "#828a95"
        readonly property color textOnAccent:    "#ffffff"
        readonly property color textOnAccentSoft:"#3730a3"

        // --- lines ---
        readonly property color border:          "#dfe3e9"
        readonly property color borderStrong:    "#ccd2db"
        readonly property color borderSubtle:    Qt.rgba(0.086, 0.098, 0.129, 0.07)
        readonly property color divider:         Qt.rgba(0.086, 0.098, 0.129, 0.09)

        // --- accent (indigo) ---
        readonly property color accent:          "#4f46e5"
        readonly property color accentHover:     "#4338ca"
        readonly property color accentSoft:      "#ecebfd"
        readonly property color navActiveFill:   "#4f46e5"
        readonly property color navActiveText:   "#ffffff"
        readonly property color navActiveBar:    "#312bb0"
        readonly property color secondary:       "#5b6572"
        readonly property color secondarySoft:   "#e7ebf1"

        // --- status ---
        readonly property color success:         "#15803d"
        readonly property color successText:     "#15703a"
        readonly property color successFill:     Qt.rgba(0.082, 0.502, 0.239, 0.11)
        readonly property color warning:         "#c2670c"
        readonly property color warningText:     "#9a4d07"
        readonly property color warningFill:     Qt.rgba(0.761, 0.404, 0.047, 0.12)
        readonly property color danger:          "#dc2626"
        readonly property color dangerText:      "#c01d1d"
        readonly property color dangerFill:      Qt.rgba(0.863, 0.149, 0.149, 0.10)
        readonly property color info:            "#2563eb"
        readonly property color infoText:        "#1d4ed8"
        readonly property color infoFill:        Qt.rgba(0.145, 0.388, 0.922, 0.10)

        // --- interaction ---
        readonly property color pressedOverlay:  Qt.rgba(0.086, 0.098, 0.129, 0.07)
        readonly property color selectedFill:    "#ecebfd"
        readonly property color focusRing:       "#4f46e5"
        readonly property color disabledFill:    "#eceef2"
        readonly property color disabledText:    "#a6acb6"

        readonly property color scrim:           Qt.rgba(0.07, 0.08, 0.11, 0.34)

        // --- mode character (mostly inert in Normal Mode) ---
        readonly property color glow:            "transparent"
        readonly property color gridLine:        "transparent"
        readonly property color panelEdge:       Qt.rgba(1, 1, 1, 0.55)
    }

    // =====================================================================
    // ADVANCED MODE — dark, technical command centre
    // =====================================================================
    readonly property QtObject advanced: QtObject {
        // --- surfaces (canvas -> raised) ---
        readonly property color background:      "#0a0d13"
        readonly property color surface:         "#0e121a"
        readonly property color surfaceLow:      "#0c0f16"   // sidebar / sub-nav plane
        readonly property color surfaceCard:     "#141a24"   // cards, panels
        readonly property color surfaceElevated: "#1a2130"   // modals, popovers
        readonly property color surfaceHover:    "#1c2432"
        readonly property color surfaceSunken:   "#080a10"
        readonly property color surfaceInput:    "#10151e"

        // --- text ---
        readonly property color text:            "#e6ebf3"
        readonly property color textMuted:       "#97a4ba"
        readonly property color textSubtle:      "#6b7994"
        readonly property color textOnAccent:    "#08111f"
        readonly property color textOnAccentSoft:"#aecaff"

        // --- lines ---
        readonly property color border:          "#252f41"
        readonly property color borderStrong:    "#35435e"
        readonly property color borderSubtle:    Qt.rgba(0.44, 0.56, 0.8, 0.12)
        readonly property color divider:         Qt.rgba(0.44, 0.56, 0.8, 0.10)

        // --- accent (electric blue) ---
        readonly property color accent:          "#5b8cff"
        readonly property color accentHover:     "#79a4ff"
        readonly property color accentSoft:      Qt.rgba(0.357, 0.549, 1.0, 0.14)
        readonly property color navActiveFill:   Qt.rgba(0.357, 0.549, 1.0, 0.13)
        readonly property color navActiveText:   "#d6e2ff"
        readonly property color navActiveBar:    "#5b8cff"
        readonly property color secondary:       "#8ea3c4"
        readonly property color secondarySoft:   "#1b2536"

        // --- status (brighter, still paired with an icon/label everywhere) ---
        readonly property color success:         "#35d492"
        readonly property color successText:     "#63e3ac"
        readonly property color successFill:     Qt.rgba(0.208, 0.831, 0.573, 0.15)
        readonly property color warning:         "#f5b13c"
        readonly property color warningText:     "#ffc873"
        readonly property color warningFill:     Qt.rgba(0.961, 0.694, 0.235, 0.15)
        readonly property color danger:          "#ff6b6b"
        readonly property color dangerText:      "#ff9d9d"
        readonly property color dangerFill:      Qt.rgba(1.0, 0.42, 0.42, 0.15)
        readonly property color info:            "#5b8cff"
        readonly property color infoText:        "#aecaff"
        readonly property color infoFill:        Qt.rgba(0.357, 0.549, 1.0, 0.14)

        // --- interaction ---
        readonly property color pressedOverlay:  Qt.rgba(1, 1, 1, 0.05)
        readonly property color selectedFill:    Qt.rgba(0.357, 0.549, 1.0, 0.12)
        readonly property color focusRing:       "#5b8cff"
        readonly property color disabledFill:    "#161c27"
        readonly property color disabledText:    "#4d596e"

        readonly property color scrim:           Qt.rgba(0.02, 0.03, 0.05, 0.64)

        // --- mode character ---
        readonly property color glow:            Qt.rgba(0.357, 0.549, 1.0, 0.38)
        readonly property color gridLine:        Qt.rgba(0.44, 0.56, 0.8, 0.05)
        readonly property color panelEdge:       Qt.rgba(0.357, 0.549, 1.0, 0.22)
    }

    // =====================================================================
    // TYPOGRAPHY — Inter throughout; a mono family for numeric / technical text.
    // Sizes stay at or above the 12px accessibility floor for label-md and 14px
    // for body-sm (docs/QML_ARCHITECTURE.md §9); headings are tightened a step
    // so the UI reads as an application rather than a marketing page.
    // =====================================================================
    readonly property string fontFamily: "Inter"
    readonly property string fontFamilyFallback: "Segoe UI"
    readonly property string monoFamily: "Cascadia Mono"
    readonly property string monoFamilyFallback: "Consolas"

    readonly property QtObject type: QtObject {
        readonly property QtObject displayLg: QtObject {
            readonly property int size: 44
            readonly property int lineHeight: 52
            readonly property int weight: Font.DemiBold
            readonly property real tracking: -0.02
        }
        readonly property QtObject headlineLg: QtObject {
            readonly property int size: 30
            readonly property int lineHeight: 38
            readonly property int weight: Font.DemiBold
            readonly property real tracking: -0.015
        }
        readonly property QtObject headlineMd: QtObject {
            readonly property int size: 22
            readonly property int lineHeight: 30
            readonly property int weight: Font.DemiBold
            readonly property real tracking: -0.01
        }
        readonly property QtObject bodyLg: QtObject {
            readonly property int size: 17
            readonly property int lineHeight: 27
            readonly property int weight: Font.Normal
            readonly property real tracking: 0
        }
        readonly property QtObject bodyMd: QtObject {
            readonly property int size: 15
            readonly property int lineHeight: 23
            readonly property int weight: Font.Normal
            readonly property real tracking: 0
        }
        // The workhorse for grids, sidebars and secondary text.
        readonly property QtObject bodySm: QtObject {
            readonly property int size: 14
            readonly property int lineHeight: 20
            readonly property int weight: Font.Normal
            readonly property real tracking: 0
        }
        readonly property QtObject labelMd: QtObject {
            readonly property int size: 12
            readonly property int lineHeight: 16
            readonly property int weight: Font.Medium
            readonly property real tracking: 0.02
        }
    }

    // =====================================================================
    // SPACING — strict 8px linear grid
    // =====================================================================
    readonly property QtObject space: QtObject {
        readonly property int xs: 4
        readonly property int sm: 8
        readonly property int base: 8
        readonly property int md: 16
        readonly property int lg: 24
        readonly property int xl: 32
        readonly property int xxl: 48
        readonly property int xxxl: 64
    }

    // =====================================================================
    // RADIUS
    // =====================================================================
    readonly property QtObject radius: QtObject {
        readonly property int sm: 5
        readonly property int base: 9      // cards, inputs, buttons
        readonly property int md: 13
        readonly property int lg: 18       // modals, large containers
        readonly property int xl: 26
        readonly property int pill: 9999
    }

    // =====================================================================
    // ELEVATION — the dual "product shadow" intent. Surface renders it with a
    // single MultiEffect pass (or a hairline under reduced motion).
    // =====================================================================
    readonly property QtObject elevation: QtObject {
        readonly property QtObject level0: QtObject {
            readonly property real blur: 0
            readonly property real y: 0
            readonly property real opacity: 0
        }
        readonly property QtObject level1: QtObject {
            readonly property real blur: 2
            readonly property real y: 1
            readonly property real opacity: 0.05
        }
        readonly property QtObject level2: QtObject {
            readonly property real blur: 12
            readonly property real y: 4
            readonly property real opacity: 0.04
        }
        readonly property QtObject level3: QtObject {
            readonly property real blur: 40
            readonly property real y: 18
            readonly property real opacity: 0.12
        }
    }

    // =====================================================================
    // MOTION — 150ms hover; ~0.98 press. Advanced Mode keeps the same base
    // durations (productivity) and adds a slow glow pulse for live states.
    // =====================================================================
    readonly property QtObject motion: QtObject {
        readonly property int instant: 0
        readonly property int fast: 110
        readonly property int normal: 150
        readonly property int slow: 240
        readonly property int emphasis: 320
        readonly property int pulse: 1600
        readonly property int easing: Easing.OutCubic
        readonly property int easingInOut: Easing.InOutQuad
        readonly property real pressScale: 0.985
    }

    // =====================================================================
    // LAYOUT — responsive breakpoints, sidebar, spacing
    // =====================================================================
    readonly property QtObject layout: QtObject {
        readonly property int sidebarWidth: 264
        readonly property int sidebarCollapsedWidth: 72
        readonly property int headerHeight: 60
        readonly property int contentMaxWidth: 1440

        readonly property int breakpointXs: 320
        readonly property int breakpointSm: 640
        readonly property int breakpointNarrow: 768
        readonly property int breakpointMd: 1024
        readonly property int breakpointLg: 1280
        readonly property int breakpointXl: 1600
        readonly property int breakpointXxl: 1920

        readonly property string sidebarModeWide: "wide"
        readonly property string sidebarModeCompact: "compact"
        readonly property string sidebarModeNarrow: "narrow"

        readonly property int pageMarginXs: 12
        readonly property int pageMarginSm: 16
        readonly property int pageMarginMd: 24
        readonly property int pageMarginLg: 32
        readonly property int pageMarginXl: 48

        readonly property int pageMarginDesktop: 32
        readonly property int pageMarginWide: 48
        readonly property int gridColumns: 12
        readonly property int gridGutter: 24
        readonly property int controlHeight: 40
        readonly property int compactBreakpoint: 1024
    }
}
