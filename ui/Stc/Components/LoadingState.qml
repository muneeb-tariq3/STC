import QtQuick
import Stc.Theme

/*
 * Loading indicator: a three-dot pulse (Normal Mode) or a sweeping scan bar
 * (Advanced Mode) — both cheap, both stop entirely when hidden, both replaced
 * by static text under reduced motion. Not a skeleton shimmer: that repaints a
 * large area every frame, which the performance rules forbid.
 */
Item {
    id: root

    property string message: ""
    property bool running: visible

    implicitWidth: 120
    implicitHeight: 32

    readonly property bool _animate: root.running && !Theme.reducedMotion

    // Normal Mode — three dots.
    Row {
        anchors.centerIn: parent
        spacing: Theme.space.sm
        visible: !Theme.reducedMotion && !Theme.advanced

        Repeater {
            model: 3
            Rectangle {
                width: 7; height: 7
                radius: 3.5
                color: Theme.primary
                opacity: 0.3

                SequentialAnimation on opacity {
                    running: root._animate && !Theme.advanced
                    loops: Animation.Infinite
                    PauseAnimation { duration: index * 140 }
                    NumberAnimation { to: 1.0; duration: 360; easing.type: Easing.InOutQuad }
                    NumberAnimation { to: 0.3; duration: 360; easing.type: Easing.InOutQuad }
                    PauseAnimation { duration: (2 - index) * 140 }
                }
            }
        }
    }

    // Advanced Mode — a scan bar.
    Rectangle {
        anchors.centerIn: parent
        width: Math.min(root.width, 96)
        height: 3
        radius: 1.5
        color: Theme.surfaceHover
        visible: !Theme.reducedMotion && Theme.advanced
        clip: true

        Rectangle {
            id: sweep
            width: parent.width * 0.4
            height: parent.height
            radius: parent.radius
            color: Theme.primary
            x: -width

            SequentialAnimation on x {
                running: root._animate && Theme.advanced
                loops: Animation.Infinite
                NumberAnimation {
                    from: -sweep.width; to: sweep.parent.width
                    duration: 1100; easing.type: Easing.InOutQuad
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
