import QtQuick
import Stc.Theme

/*
 * Loading indicator.
 *
 * NOT SPECIFIED by the supplied design. A three-dot pulse is used rather than
 * a spinner or a shimmering skeleton: skeleton shimmer repaints a large area
 * every frame, which is exactly the kind of idle cost the performance rules
 * forbid on the baseline machine.
 *
 * The animation stops entirely when the component is hidden, and is replaced
 * by static text under reduced motion.
 */
Item {
    id: root

    property string message: ""
    property bool running: visible

    implicitWidth: 120
    implicitHeight: 32

    Row {
        anchors.centerIn: parent
        spacing: Theme.space.sm
        visible: !Theme.reducedMotion

        Repeater {
            model: 3
            Rectangle {
                width: 8; height: 8
                radius: 4
                color: Theme.primary
                opacity: 0.3

                SequentialAnimation on opacity {
                    running: root.running && !Theme.reducedMotion
                    loops: Animation.Infinite
                    PauseAnimation { duration: index * 140 }
                    NumberAnimation { to: 1.0; duration: 380; easing.type: Easing.InOutQuad }
                    NumberAnimation { to: 0.3; duration: 380; easing.type: Easing.InOutQuad }
                    PauseAnimation { duration: (2 - index) * 140 }
                }
            }
        }
    }

    StcText {
        anchors.centerIn: parent
        text: root.message !== "" ? root.message : "Loading…"
        variant: "body-sm"
        muted: true
        visible: Theme.reducedMotion
    }
}
