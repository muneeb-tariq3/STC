import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * One note in the notes grid.
 *
 * A note is mostly its text, so the card gives the body four lines and elides:
 * enough to recognise the note, never enough for one long capture to dominate
 * the grid. The whole card opens the editor; the pin and delete actions appear
 * on hover, as everywhere else.
 */
Surface {
    id: root

    property var note: ({})

    signal opened()
    signal pinRequested()
    signal deleteRequested()

    readonly property bool pinned: note.pinned === true

    elevation: 1
    implicitHeight: Math.max(160, layout.implicitHeight + Theme.space.lg * 2)
    borderColor: pinned ? Theme.primary : Theme.borderSubtle

    color: hover.hovered ? Theme.surfaceHover : Theme.surfaceCard
    Behavior on color {
        ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
    }

    HoverHandler { id: hover }

    ColumnLayout {
        id: layout
        anchors.fill: parent
        anchors.margins: Theme.space.lg
        spacing: Theme.space.sm

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.xs

            Icon {
                name: "push_pin"
                size: 14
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
                    iconSize: 16
                    tooltip: root.pinned ? "Unpin" : "Pin"
                    iconColor: root.pinned ? Theme.primary
                             : hovered ? Theme.text : Theme.textMuted
                    onClicked: root.pinRequested()
                }
                IconButton {
                    iconName: "delete"
                    iconSize: 16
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

        StcText {
            Layout.fillWidth: true
            text: (root.note.updatedAt || "").substring(0, 16)
            variant: "label-md"
            subtle: true
        }
    }

    // Below the action buttons in stacking order, so a click on the pin does
    // not also open the editor.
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
