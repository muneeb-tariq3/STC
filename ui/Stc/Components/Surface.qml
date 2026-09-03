import QtQuick
import QtQuick.Effects
import Stc.Theme

/*
 * A rectangle that knows the design's elevation model, in both themes.
 *
 *   Normal Mode   a soft "product shadow" + a faint top bevel highlight, so
 *                 cards read as crisp paper rather than floaty.
 *   Advanced Mode a tighter, darker drop of the same shape, plus a hairline
 *                 accent edge along the top of every raised panel — the
 *                 command-centre "lit panel" cue.
 *
 * The drop shadow is always a neutral dark shadow (a modal must separate
 * cleanly from the scrim); the blue in Advanced Mode is carried by the top
 * edge line, never a coloured glow that would pool at one edge.
 *
 * On reduced motion (Theme.effectsEnabled === false) every effect is dropped
 * and the 1px border carries the layering. This is the single biggest
 * performance lever in the UI.
 *
 * API is unchanged: elevation 0 | 1 | 3, showBorder, borderColor.
 */
Rectangle {
    id: root

    property int elevation: 0
    property bool showBorder: true
    property color borderColor: Theme.borderSubtle
    /* Opt a panel into the Advanced-Mode top accent edge even at elevation 0
     * (used by inline tinted panels that still want the lit-edge cue). */
    property bool edgeAccent: elevation > 0

    color: Theme.surfaceCard
    radius: Theme.radius.base
    border.width: showBorder ? 1 : 0
    border.color: borderColor
    antialiasing: radius > 0

    readonly property real _shadowOpacity: {
        var base = elevation >= 3 ? Theme.elevation.level3.opacity
                                  : Theme.elevation.level2.opacity;
        return Theme.advanced ? Math.min(base * 2.6, 0.5) : base;
    }

    layer.enabled: Theme.effectsEnabled && elevation > 0
    layer.effect: MultiEffect {
        shadowEnabled: true
        shadowColor: Qt.rgba(0, 0, 0, root._shadowOpacity)
        shadowBlur: root.elevation >= 3 ? 0.75 : 0.3
        shadowVerticalOffset: root.elevation >= 3 ? 10 : Theme.elevation.level2.y
        shadowHorizontalOffset: 0
    }

    // Top edge highlight — a 1px bevel in Normal Mode, a lit accent hairline in
    // Advanced Mode. Sits inside the border, follows the corner radius.
    Rectangle {
        visible: root.edgeAccent && root.radius > 0 && root.radius < 40
        anchors {
            left: parent.left; right: parent.right; top: parent.top
            leftMargin: Math.min(root.radius * 0.5, 14)
            rightMargin: Math.min(root.radius * 0.5, 14)
            topMargin: root.border.width
        }
        height: 1
        radius: 0.5
        color: Theme.panelEdge
        antialiasing: true
    }
}
