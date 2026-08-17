import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * A section title with an optional right-hand action link — the
 * "Pulse Feed … View All" and "Critical Path … View Full Roadmap" pattern
 * from the designs.
 */
RowLayout {
    id: root

    property string title: ""
    property string actionText: ""
    property string variant: "headline-md"

    signal actionTriggered()

    spacing: Theme.space.md

    StcText {
        Layout.fillWidth: true
        text: root.title
        variant: root.variant
    }

    StcText {
        text: root.actionText
        variant: "body-sm"
        visible: root.actionText !== ""
        color: linkArea.containsMouse ? Theme.primaryHover : Theme.primary
        font.weight: Font.Medium

        MouseArea {
            id: linkArea
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: root.actionTriggered()
        }
    }
}
