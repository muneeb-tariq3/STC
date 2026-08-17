import QtQuick
import Stc.Theme

/*
 * The slim progress track from the Projects Hub design (project cards) and the
 * System Health card on the dashboard.
 */
Item {
    id: root

    property real value: 0          // 0.0 - 1.0
    property color fillColor: Theme.primary
    property int thickness: 6

    implicitHeight: thickness
    implicitWidth: 200

    Rectangle {
        id: track
        anchors.fill: parent
        radius: height / 2
        color: Theme.surfaceHover
        antialiasing: true

        Rectangle {
            width: Math.max(0, Math.min(1, root.value)) * track.width
            height: parent.height
            radius: parent.radius
            color: root.fillColor
            antialiasing: true

            Behavior on width {
                NumberAnimation { duration: Theme.durationSlow; easing.type: Theme.easing }
            }
        }
    }
}
