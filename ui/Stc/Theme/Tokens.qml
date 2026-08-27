pragma Singleton
import QtQuick

/*
 * Design tokens — transcribed from design/titan_controls_core/DESIGN.md.
 *
 * These are the RAW values from the supplied design system. Do not read them
 * directly from components; read `Theme`, which resolves the light/dark role
 * for the active scheme. Keeping raw values separate from resolved roles is
 * what makes a dark scheme possible without touching a single component.
 *
 * Every colour, size and duration below appears in the supplied design. Where
 * the design did not specify something, it is marked NOT SPECIFIED and the
 * chosen fallback is justified in docs/DESIGN_SYSTEM.md.
 */
QtObject {
    id: tokens

    // ---------------------------------------------------------------------
    // COLOUR — Material 3 role names, exactly as the design file supplies them
    // ---------------------------------------------------------------------
    readonly property QtObject color: QtObject {
        // surfaces
        readonly property color surface: "#f7f9fb"
        readonly property color surfaceDim: "#d8dadc"
        readonly property color surfaceBright: "#f7f9fb"
        readonly property color surfaceContainerLowest: "#ffffff"
        readonly property color surfaceContainerLow: "#f2f4f6"
        readonly property color surfaceContainer: "#eceef0"
        readonly property color surfaceContainerHigh: "#e6e8ea"
        readonly property color surfaceContainerHighest: "#e0e3e5"
        readonly property color surfaceVariant: "#e0e3e5"
        readonly property color surfaceTint: "#4d44e3"
        readonly property color background: "#f7f9fb"

        // content
        readonly property color textOnSurface: "#191c1e"
        readonly property color textOnSurfaceVariant: "#464555"
        readonly property color textOnBackground: "#191c1e"
        readonly property color inverseSurface: "#2d3133"
        readonly property color inverseOnSurface: "#eff1f3"

        // outline
        readonly property color outline: "#777587"
        readonly property color outlineVariant: "#c7c4d8"

        // primary (indigo)
        readonly property color primary: "#3525cd"
        readonly property color textOnPrimary: "#ffffff"
        readonly property color primaryContainer: "#4f46e5"
        readonly property color textOnPrimaryContainer: "#dad7ff"
        readonly property color inversePrimary: "#c3c0ff"
        readonly property color primaryFixed: "#e2dfff"
        readonly property color primaryFixedDim: "#c3c0ff"
        readonly property color textOnPrimaryFixed: "#0f0069"
        readonly property color textOnPrimaryFixedVariant: "#3323cc"

        // secondary (slate)
        readonly property color secondary: "#505f76"
        readonly property color textOnSecondary: "#ffffff"
        readonly property color secondaryContainer: "#d0e1fb"
        readonly property color textOnSecondaryContainer: "#54647a"
        readonly property color secondaryFixed: "#d3e4fe"
        readonly property color secondaryFixedDim: "#b7c8e1"
        readonly property color textOnSecondaryFixed: "#0b1c30"
        readonly property color textOnSecondaryFixedVariant: "#38485d"

        // tertiary (burnt orange)
        readonly property color tertiary: "#7e3000"
        readonly property color textOnTertiary: "#ffffff"
        readonly property color tertiaryContainer: "#a44100"
        readonly property color textOnTertiaryContainer: "#ffd2be"
        readonly property color tertiaryFixed: "#ffdbcc"
        readonly property color tertiaryFixedDim: "#ffb695"
        readonly property color textOnTertiaryFixed: "#351000"
        readonly property color textOnTertiaryFixedVariant: "#7b2f00"

        // error
        readonly property color error: "#ba1a1a"
        readonly property color textOnError: "#ffffff"
        readonly property color errorContainer: "#ffdad6"
        readonly property color textOnErrorContainer: "#93000a"

        // Status colours. Success/warning come from the status chips in the
        // Operations Center design (bg-[#16a34a]/10 + text-[#15803d];
        // amber-500/10 + amber-700). The design system file has no success or
        // warning role, so they are recorded here as page-level values.
        readonly property color success: "#16a34a"
        readonly property color textOnSuccessContainer: "#15803d"
        readonly property color successContainer: Qt.rgba(0.086, 0.639, 0.290, 0.10)
        readonly property color warning: "#f59e0b"          // amber-500
        readonly property color textOnWarningContainer: "#b45309" // amber-700
        readonly property color warningContainer: Qt.rgba(0.961, 0.620, 0.043, 0.10)
    }

    // ---------------------------------------------------------------------
    // TYPOGRAPHY — Inter throughout, per the design system
    // ---------------------------------------------------------------------
    readonly property string fontFamily: "Inter"
    readonly property string fontFamilyFallback: "Segoe UI"

    readonly property QtObject type: QtObject {
        // name: [size, lineHeight, weight, letterSpacing(em)]
        readonly property QtObject displayLg: QtObject {
            readonly property int size: 48
            readonly property int lineHeight: 56
            readonly property int weight: Font.DemiBold   // 600
            readonly property real tracking: -0.02
        }
        readonly property QtObject headlineLg: QtObject {
            readonly property int size: 32
            readonly property int lineHeight: 40
            readonly property int weight: Font.DemiBold   // 600
            readonly property real tracking: -0.01
        }
        readonly property QtObject headlineMd: QtObject {
            readonly property int size: 24
            readonly property int lineHeight: 32
            readonly property int weight: Font.Medium     // 500
            readonly property real tracking: -0.01
        }
        readonly property QtObject bodyLg: QtObject {
            readonly property int size: 18
            readonly property int lineHeight: 28
            readonly property int weight: Font.Normal     // 400
            readonly property real tracking: 0
        }
        readonly property QtObject bodyMd: QtObject {
            readonly property int size: 16
            readonly property int lineHeight: 24
            readonly property int weight: Font.Normal
            readonly property real tracking: 0
        }
        // The workhorse for grids and sidebars, per the design system.
        readonly property QtObject bodySm: QtObject {
            readonly property int size: 14
            readonly property int lineHeight: 20
            readonly property int weight: Font.Normal
            readonly property real tracking: 0
        }
        readonly property QtObject labelMd: QtObject {
            readonly property int size: 12
            readonly property int lineHeight: 16
            readonly property int weight: Font.Medium     // 500
            readonly property real tracking: 0.02
        }
    }

    // ---------------------------------------------------------------------
    // SPACING — strict 8px linear grid
    // ---------------------------------------------------------------------
    readonly property QtObject space: QtObject {
        readonly property int xs: 4
        readonly property int sm: 8
        readonly property int base: 8
        readonly property int md: 16
        readonly property int lg: 24
        readonly property int xl: 32
        readonly property int xxl: 48    // design token "2xl"
        readonly property int xxxl: 64   // design token "3xl"
    }

    // ---------------------------------------------------------------------
    // RADIUS
    // ---------------------------------------------------------------------
    readonly property QtObject radius: QtObject {
        readonly property int sm: 4      // 0.25rem — checkboxes, tags
        readonly property int base: 8    // 0.5rem  — cards, inputs, buttons
        readonly property int md: 12     // 0.75rem
        readonly property int lg: 16     // 1rem    — large containers
        readonly property int xl: 24     // 1.5rem
        readonly property int pill: 9999
    }

    // ---------------------------------------------------------------------
    // ELEVATION — the design's dual-shadow "product shadow" approach
    //
    // Qt Quick has no CSS box-shadow. These describe the intent; the Elevated
    // component renders them with a MultiEffect shadow (or a flat border on
    // low-end hardware — see Theme.effectsEnabled).
    // ---------------------------------------------------------------------
    readonly property QtObject elevation: QtObject {
        // Layer 1: sidebar / sub-navigation — no shadow at all
        readonly property QtObject level0: QtObject {
            readonly property real blur: 0
            readonly property real y: 0
            readonly property real opacity: 0
        }
        // Layer 2: cards and panels — 0 1px 2px rgba(0,0,0,.05)
        //                           + 0 4px 12px rgba(0,0,0,.03)
        readonly property QtObject level1: QtObject {
            readonly property real blur: 2
            readonly property real y: 1
            readonly property real opacity: 0.05
        }
        readonly property QtObject level2: QtObject {
            readonly property real blur: 12
            readonly property real y: 4
            readonly property real opacity: 0.03
        }
        // Layer 3: modals and popovers — 0 20px 40px rgba(0,0,0,.1)
        readonly property QtObject level3: QtObject {
            readonly property real blur: 40
            readonly property real y: 20
            readonly property real opacity: 0.10
        }
    }

    // ---------------------------------------------------------------------
    // MOTION — 150ms ease-in-out hover; 0.98 scale on press
    // ---------------------------------------------------------------------
    readonly property QtObject motion: QtObject {
        readonly property int instant: 0
        readonly property int fast: 120
        readonly property int normal: 150     // the design's stated hover duration
        readonly property int slow: 250
        readonly property int easing: Easing.InOutQuad
        readonly property real pressScale: 0.98
    }

    // ---------------------------------------------------------------------
    // LAYOUT — responsive breakpoints, sidebar, and spacing
    // ---------------------------------------------------------------------
    readonly property QtObject layout: QtObject {
        readonly property int sidebarWidth: 280
        readonly property int sidebarCollapsedWidth: 72   // NOT SPECIFIED by design
        readonly property int headerHeight: 56            // h-14 in the page designs
        readonly property int contentMaxWidth: 1440

        // Responsive breakpoints (width thresholds)
        readonly property int breakpointXs: 320      // mobile
        readonly property int breakpointSm: 640      // tablet
        readonly property int breakpointNarrow: 768  // narrow window — sidebar hides
        readonly property int breakpointMd: 1024     // laptop/compact
        readonly property int breakpointLg: 1280     // desktop
        readonly property int breakpointXl: 1600     // large desktop
        readonly property int breakpointXxl: 1920    // extra large

        // Sidebar modes:
        //   wide    >= breakpointLg  — 280px rail, icon + label
        //   compact <  breakpointLg  —  72px icon rail
        //   narrow  <  breakpointNarrow — hidden; the header menu opens a drawer
        readonly property string sidebarModeWide: "wide"
        readonly property string sidebarModeCompact: "compact"
        readonly property string sidebarModeNarrow: "narrow"

        // Responsive margins (scale with breakpoint)
        readonly property int pageMarginXs: 12
        readonly property int pageMarginSm: 16
        readonly property int pageMarginMd: 24
        readonly property int pageMarginLg: 32
        readonly property int pageMarginXl: 48

        // Legacy properties for compatibility
        readonly property int pageMarginDesktop: 32
        readonly property int pageMarginWide: 48
        readonly property int gridColumns: 12
        readonly property int gridGutter: 24
        readonly property int controlHeight: 40           // min input height
        readonly property int compactBreakpoint: 1024
    }
}
