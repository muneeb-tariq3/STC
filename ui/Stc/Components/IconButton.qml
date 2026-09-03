import QtQuick
import QtQuick.Controls.Basic
import Stc.Theme

/*
 * A circular icon-only action — header controls, row actions, toolbar buttons.
 * Hover paints a soft circular fill; press scales; focus shows the ring.
 */
Button {
    id: root

    property string iconName: ""
    property int iconSize: 20
    property color iconColor: hovered ? Theme.text : Theme.textMuted
    property string tooltip: ""

    implicitWidth: 36
    implicitHeight: 36
    padding: 0
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus

    scale: pressed && enabled ? 0.9 : 1.0
    Behavior on scale {
        NumberAnimation { duration: Theme.durationFast; easing.type: Theme.easing }
    }

    background: Rectangle {
        radius: width / 2
        antialiasing: true
        color: !root.enabled ? "transparent"
             : root.pressed ? Theme.surfaceHover
             : root.hovered ? Theme.surfaceHover
             : "transparent"
        border.width: root.hovered && root.enabled ? 1 : 0
        border.color: Theme.borderSubtle
        Behavior on color {
            ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }
    }

    contentItem: Icon {
        name: root.iconName
        size: root.iconSize
        color: root.enabled ? root.iconColor : Theme.disabledText
        anchors.centerIn: parent
        Behavior on color {
            ColorAnimation { duration: Theme.durationFast; easing.type: Theme.easing }
        }
    }

    // Visible keyboard focus, matching the button and input treatment.
    Rectangle {
        anchors.fill: parent
        anchors.margins: -2
        radius: width / 2
        color: "transparent"
        border.width: 2
        border.color: Theme.focusRing
        visible: root.visualFocus
    }

    ToolTip.visible: tooltip !== "" && hovered
    ToolTip.text: tooltip
    ToolTip.delay: 500
}
