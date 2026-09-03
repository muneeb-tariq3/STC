import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * One registered resource.
 *
 * A resource is not merely a bookmark: the resources table is the allow-list
 * that OPEN_* commands resolve against, so this row shows the *target* as
 * plainly as the name. If STC will open it on a spoken word, the user should
 * be able to read exactly what "it" is.
 *
 * The kind icon is the only affordance that differs per row; everything else —
 * hover fill, revealed actions — matches TaskRow and EventRow.
 */
Rectangle {
    id: root

    property var resource: ({})

    signal openRequested()
    signal editRequested()
    signal deleteRequested()
    signal pinRequested()

    readonly property string _kind: resource.kind || "file"
    readonly property bool pinned: resource.pinned === true

    readonly property string _icon: {
        switch (_kind) {
        case "folder":      return "folder";
        case "url":         return "language";
        case "application": return "apps";
        case "note_link":   return "description";
        default:            return "draft";
        }
    }

    readonly property string _kindLabel: {
        switch (_kind) {
        case "folder":      return "Folder";
        case "url":         return "Website";
        case "application": return "Application";
        case "note_link":   return "Note";
        default:            return "File";
        }
    }

    implicitHeight: 64
    radius: Theme.radius.base
    color: hover.hovered ? Theme.surfaceHover : "transparent"
    antialiasing: true

    Behavior on color {
        ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
    }

    HoverHandler { id: hover }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: Theme.space.md
        anchors.rightMargin: Theme.space.sm
        spacing: Theme.space.md

        Rectangle {
            Layout.alignment: Qt.AlignVCenter
            width: 36; height: 36; radius: Theme.radius.base
            antialiasing: true
            color: Theme.primarySoft
            border.width: 1
            border.color: Qt.rgba(Theme.primary.r, Theme.primary.g, Theme.primary.b, 0.2)

            Icon {
                anchors.centerIn: parent
                name: root._icon
                size: 19
                color: Theme.primary
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 1

            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.space.xs

                StcText {
                    text: root.resource.name || ""
                    variant: "body-sm"
                    font.weight: Font.Medium
                }

                Icon {
                    name: "push_pin"
                    size: 13
                    color: Theme.primary
                    visible: root.pinned
                }

                Item { Layout.fillWidth: true }
            }

            StcText {
                Layout.fillWidth: true
                text: root.resource.target || ""
                variant: "label-md"
                subtle: true
            }
        }

        Badge {
            Layout.alignment: Qt.AlignVCenter
            label: root._kindLabel
            tone: "neutral"
        }

        StcText {
            Layout.alignment: Qt.AlignVCenter
            text: root.resource.useCount > 0
                  ? "used " + root.resource.useCount + "×" : ""
            variant: "label-md"
            subtle: true
            visible: text !== ""
        }

        RowLayout {
            Layout.alignment: Qt.AlignVCenter
            spacing: 0

            // Open stays visible: it is the reason the row exists, and hiding
            // the primary action behind a hover is a click people miss.
            IconButton {
                iconName: "open_in_new"
                iconSize: 18
                tooltip: "Open"
                iconColor: hovered ? Theme.primary : Theme.textMuted
                onClicked: root.openRequested()
            }

            RowLayout {
                spacing: 0
                opacity: hover.hovered ? 1 : 0

                Behavior on opacity {
                    NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
                }

                IconButton {
                    iconName: "push_pin"
                    iconSize: 18
                    tooltip: root.pinned ? "Unpin" : "Pin"
                    iconColor: root.pinned ? Theme.primary
                             : hovered ? Theme.text : Theme.textMuted
                    onClicked: root.pinRequested()
                }
                IconButton {
                    iconName: "edit"
                    iconSize: 18
                    tooltip: "Edit"
                    onClicked: root.editRequested()
                }
                IconButton {
                    iconName: "delete"
                    iconSize: 18
                    tooltip: "Remove"
                    iconColor: hovered ? Theme.danger : Theme.textMuted
                    onClicked: root.deleteRequested()
                }
            }
        }
    }

    Accessible.role: Accessible.ListItem
    Accessible.name: (root.resource.name || "") + ", " + root._kindLabel
}
