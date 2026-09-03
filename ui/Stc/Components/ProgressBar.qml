import QtQuick
import Stc.Theme

/*
 * The slim progress track from the project cards and the System Health tile.
 * In Advanced Mode the fill carries a faint leading-edge glow so a bar in
 * motion reads as live telemetry rather than a static rule.
 */
Item {
    id: root

    property real value: 0          // 0.0 - 1.0
    property color fillColor: Theme.primary
    property int thickness: 6

    readonly property real _v: Math.max(0, Math.min(1, value))

    implicitHeight: thickness
    implicitWidth: 200

    Rectangle {
        id: track
        anchors.fill: parent
        radius: height / 2
        color: Theme.surfaceSunken
        antialiasing: true
        border.width: Theme.advanced ? 1 : 0
        border.color: Theme.borderSubtle

        Rectangle {
            id: fill
            width: root._v * track.width
            height: parent.height
            radius: parent.radius
            color: root.fillColor
            antialiasing: true

            Behavior on width {
                NumberAnimation { duration: Theme.durationSlow; easing.type: Theme.easing }
            }

            // Leading-edge highlight — a small brighter cap on the fill.
            Rectangle {
                visible: Theme.glowEnabled && root._v > 0.02 && root._v < 0.99
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                width: parent.height * 1.6
                height: parent.height * 1.6
                radius: height / 2
                color: root.fillColor
                opacity: 0.5
            }
        }
    }
}
