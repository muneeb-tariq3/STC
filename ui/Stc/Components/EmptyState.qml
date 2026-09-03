import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * Empty state: a haloed icon, a headline, an explanation, and at most one
 * primary action. Follows the design's established hierarchy — muted, calm,
 * never an error.
 */
Item {
    id: root

    property string iconName: "inbox"
    property string title: "Nothing here yet"
    property string description: ""
    property string actionText: ""
    property string actionIcon: ""

    signal actionTriggered()

    implicitHeight: column.implicitHeight
    implicitWidth: 320

    ColumnLayout {
        id: column
        anchors.centerIn: parent
        width: Math.min(parent.width - Theme.space.xl * 2, 380)
        spacing: Theme.space.md

        Item {
            Layout.alignment: Qt.AlignHCenter
            implicitWidth: 64
            implicitHeight: 64

            Rectangle {
                anchors.fill: parent
                radius: Theme.radius.lg
                color: Theme.surfaceHover
                border.width: 1
                border.color: Theme.borderSubtle
                antialiasing: true
            }
            Icon {
                anchors.centerIn: parent
                name: root.iconName
                size: 30
                color: Theme.textSubtle
            }
        }

        StcText {
            Layout.fillWidth: true
            Layout.topMargin: Theme.space.xs
            text: root.title
            variant: "headline-md"
            horizontalAlignment: Text.AlignHCenter
        }

        StcText {
            Layout.fillWidth: true
            text: root.description
            variant: "body-sm"
            muted: true
            visible: root.description !== ""
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideNone
        }

        StcButton {
            Layout.alignment: Qt.AlignHCenter
            Layout.topMargin: Theme.space.sm
            text: root.actionText
            iconName: root.actionIcon
            visible: root.actionText !== ""
            onClicked: root.actionTriggered()
        }
    }
}
