import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * A project card: a rounded icon tile and a status chip on the top row, the
 * name and description, a progress row, and a due date in the footer.
 *
 * The card lifts 2px and its border warms on hover — the one liberty beyond
 * the design's 150ms colour transition, and what makes a grid of cards feel
 * clickable rather than printed.
 */
Surface {
    id: root

    property var project: ({})

    signal opened()
    signal editRequested()
    signal deleteRequested()
    signal archiveRequested()

    readonly property real progress: (project.progress || 0) / 100
    readonly property bool archived: project.status === "archived"

    elevation: 1
    implicitHeight: layout.implicitHeight + Theme.space.lg * 2
    opacity: archived ? 0.72 : 1

    transform: Translate {
        y: hover.hovered ? -2 : 0
        Behavior on y {
            NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }
    }
    borderColor: hover.hovered ? Theme.primary : Theme.borderSubtle
    Behavior on borderColor {
        ColorAnimation { duration: Theme.durationNormal }
    }

    HoverHandler { id: hover }

    TapHandler {
        onTapped: root.opened()
    }

    ColumnLayout {
        id: layout
        anchors.fill: parent
        anchors.margins: Theme.space.lg
        spacing: Theme.space.md

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.md

            Rectangle {
                width: 42; height: 42
                radius: Theme.radius.md
                color: Theme.primarySoft
                border.width: 1
                border.color: Qt.rgba(Theme.primary.r, Theme.primary.g, Theme.primary.b, 0.22)
                antialiasing: true

                Icon {
                    anchors.centerIn: parent
                    name: root.project.icon || "folder_special"
                    size: 20
                    color: Theme.primary
                }
            }

            Item { Layout.fillWidth: true }

            Badge {
                label: root.project.statusLabel || ""
                uppercase: true
                tone: {
                    switch (root.project.status) {
                    case "active":    return "success";
                    case "on_hold":   return "warning";
                    case "completed": return "info";
                    default:          return "neutral";
                    }
                }
            }

            RowLayout {
                spacing: 0
                opacity: hover.hovered ? 1 : 0
                Behavior on opacity {
                    NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
                }

                IconButton {
                    iconName: "edit"
                    iconSize: 17
                    tooltip: "Edit"
                    onClicked: root.editRequested()
                }
                IconButton {
                    iconName: root.archived ? "unarchive" : "archive"
                    iconSize: 17
                    tooltip: root.archived ? "Restore" : "Archive"
                    onClicked: root.archiveRequested()
                }
                IconButton {
                    iconName: "delete"
                    iconSize: 17
                    tooltip: "Delete"
                    iconColor: hovered ? Theme.danger : Theme.textMuted
                    onClicked: root.deleteRequested()
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 3

            StcText {
                Layout.fillWidth: true
                text: root.project.name || ""
                variant: "body-lg"
                font.weight: Font.DemiBold
            }
            StcText {
                Layout.fillWidth: true
                text: root.project.description || "No description"
                variant: "body-sm"
                muted: true
                maximumLineCount: 2
                wrapMode: Text.WordWrap
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.topMargin: Theme.space.xs
            spacing: Theme.space.xs

            RowLayout {
                Layout.fillWidth: true
                StcText {
                    text: "Progress"
                    variant: "label-md"
                    muted: true
                    font.capitalization: Font.AllUppercase
                    font.letterSpacing: 0.6
                }
                Item { Layout.fillWidth: true }
                StcText {
                    text: (root.project.progress || 0) + "%"
                    variant: "label-md"
                    mono: true
                    font.weight: Font.DemiBold
                }
            }

            ProgressBar {
                Layout.fillWidth: true
                thickness: 6
                value: root.progress
                fillColor: root.progress >= 1 ? Theme.success : Theme.primary
            }
        }

        Divider { Layout.fillWidth: true }

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.xs

            Icon {
                name: "event"
                size: 13
                color: Theme.textSubtle
                visible: !!root.project.dueOn
            }
            StcText {
                Layout.fillWidth: true
                text: root.project.dueOn ? "Due " + root.project.dueOn : "No due date"
                variant: "label-md"
                subtle: true
            }
        }
    }

    Accessible.role: Accessible.Button
    Accessible.name: root.project.name || ""
    Accessible.onPressAction: root.opened()
}
