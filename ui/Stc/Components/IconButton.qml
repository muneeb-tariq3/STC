import QtQuick
import QtQuick.Controls.Basic
import Stc.Theme

/*
 * A circular icon-only button, as used in the design's header
 * (notifications, settings, account).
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

    scale: pressed ? 0.92 : 1.0
    Behavior on scale {
        NumberAnimation { duration: Theme.durationFast; easing.type: Theme.easing }
    }

    background: Rectangle {
        radius: width / 2
        antialiasing: true
        color: root.hovered ? Theme.surfaceHover : "transparent"
        Behavior on color {
            ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }
    }

    contentItem: Icon {
        name: root.iconName
        size: root.iconSize
        color: root.enabled ? root.iconColor : Theme.textSubtle
        anchors.centerIn: parent
    }

    // Visible keyboard focus, matching the button and input treatment.
    Rectangle {
        anchors.fill: parent
        anchors.margins: -2
        radius: width / 2
        color: "transparent"
        border.width: 2
        border.color: Theme.primary
        visible: root.visualFocus
    }

    ToolTip.visible: tooltip !== "" && hovered
    ToolTip.text: tooltip
    ToolTip.delay: 600
}
