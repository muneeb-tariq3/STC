import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * One note in the grid. A note is mostly its text, so the card gives the body
 * four lines and elides. The whole card opens the editor; pin and delete
 * appear on hover. A pinned note carries an accent edge.
 */
Surface {
    id: root

    property var note: ({})

    signal opened()
    signal pinRequested()
    signal deleteRequested()

    readonly property bool pinned: note.pinned === true

    elevation: 1
    implicitHeight: Math.max(156, layout.implicitHeight + Theme.space.lg * 2)
    borderColor: pinned ? Theme.primary
               : hover.hovered ? Theme.borderStrong
               : Theme.borderSubtle
    Behavior on borderColor { ColorAnimation { duration: Theme.durationNormal } }

    color: hover.hovered ? Theme.surfaceHover : Theme.surfaceCard
    Behavior on color {
        ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
    }

    transform: Translate {
        y: hover.hovered ? -2 : 0
        Behavior on y { NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing } }
    }

    HoverHandler { id: hover }

    // Pinned accent edge.
    Rectangle {
        visible: root.pinned
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
        anchors.margins: 1
        width: 3
        radius: 1.5
        color: Theme.primary
    }

    ColumnLayout {
        id: layout
        anchors.fill: parent
        anchors.margins: Theme.space.lg
        anchors.leftMargin: root.pinned ? Theme.space.lg + 4 : Theme.space.lg
        spacing: Theme.space.sm

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.xs

            Icon {
                name: "push_pin"
                size: 13
                color: Theme.primary
                visible: root.pinned
            }

            StcText {
                Layout.fillWidth: true
                text: root.note.title || "Untitled note"
                variant: "body-md"
                font.weight: Font.DemiBold
            }

            RowLayout {
                spacing: 0
                opacity: hover.hovered ? 1 : 0
                Behavior on opacity {
                    NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
                }

                IconButton {
                    iconName: "push_pin"
                    iconSize: 15
                    tooltip: root.pinned ? "Unpin" : "Pin"
                    iconColor: root.pinned ? Theme.primary
                             : hovered ? Theme.text : Theme.textMuted
                    onClicked: root.pinRequested()
                }
                IconButton {
                    iconName: "delete"
                    iconSize: 15
                    tooltip: "Delete"
                    iconColor: hovered ? Theme.danger : Theme.textMuted
                    onClicked: root.deleteRequested()
                }
            }
        }

        StcText {
            Layout.fillWidth: true
            Layout.fillHeight: true
            text: root.note.body || ""
            variant: "body-sm"
            muted: true
            wrapMode: Text.WordWrap
            maximumLineCount: 4
            elide: Text.ElideRight
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.xs
            Icon { name: "schedule"; size: 12; color: Theme.textSubtle }
            StcText {
                Layout.fillWidth: true
                text: (root.note.updatedAt || "").substring(0, 16).replace("T", "  ")
                variant: "label-md"
                subtle: true
            }
        }
    }

    MouseArea {
        anchors.fill: parent
        z: -1
        cursorShape: Qt.PointingHandCursor
        onClicked: root.opened()
    }

    Accessible.role: Accessible.Button
    Accessible.name: root.note.title || "Untitled note"
    Accessible.onPressAction: root.opened()
}
