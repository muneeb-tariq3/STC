import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * Empty state.
 *
 * NOT SPECIFIED by the supplied design — none of the four screens shows an
 * empty collection. This follows the design's established language: muted
 * icon, headline-md title, body-sm explanation, and a single primary action.
 */
Item {
    id: root

    property string iconName: "inbox"
    property string title: "Nothing here yet"
    property string description: ""
    property string actionText: ""

    signal actionTriggered()

    implicitHeight: column.implicitHeight
    implicitWidth: 320

    ColumnLayout {
        id: column
        anchors.centerIn: parent
        width: Math.min(parent.width - Theme.space.xl * 2, 360)
        spacing: Theme.space.md

        Icon {
            Layout.alignment: Qt.AlignHCenter
            name: root.iconName
            size: 40
            color: Theme.textSubtle
        }

        StcText {
            Layout.fillWidth: true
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
            visible: root.actionText !== ""
            onClicked: root.actionTriggered()
        }
    }
}
