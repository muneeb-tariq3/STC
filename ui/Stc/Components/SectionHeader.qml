import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * A section title with an optional right-hand action link — the
 * "Pulse Feed … View All" pattern. A short accent tick precedes the title so
 * sections have a consistent left anchor down a long page.
 */
RowLayout {
    id: root

    property string title: ""
    property string actionText: ""
    property string variant: "headline-md"

    signal actionTriggered()

    spacing: Theme.space.sm
    // Qt Quick Layouts fixes this row's minimum width once from the title's
    // unwrapped implicit width; `Layout.maximumWidth` is the hard clamp it
    // re-applies every pass and is what actually keeps the row inside its
    // container after a resize. See Card.qml's header comment.
    Layout.preferredWidth: 0
    Layout.minimumWidth: 0
    Layout.maximumWidth: parent ? parent.width : implicitWidth

    Rectangle {
        Layout.alignment: Qt.AlignVCenter
        width: 3
        height: root.variant === "headline-lg" ? 20 : 15
        radius: 1.5
        color: Theme.primary
        antialiasing: true
    }

    StcText {
        Layout.fillWidth: true
        Layout.preferredWidth: 0
        Layout.minimumWidth: 0
        text: root.title
        variant: root.variant
        elide: Text.ElideRight
    }

    StcText {
        text: root.actionText
        variant: "body-sm"
        visible: root.actionText !== ""
        color: linkArea.containsMouse ? Theme.primaryHover : Theme.primary
        font.weight: Font.DemiBold

        MouseArea {
            id: linkArea
            anchors.fill: parent
            anchors.margins: -Theme.space.xs
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: root.actionTriggered()
        }
    }
}
