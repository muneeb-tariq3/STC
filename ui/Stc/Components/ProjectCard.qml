import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * A project card, following the Projects Hub design.
 *
 * Anatomy from the supplied screen: a rounded icon tile and a status chip on
 * the top row, then the name and description, then a progress row with the
 * label on the left and the percentage right-aligned above a thin track, and a
 * due date in the footer.
 *
 * The card lifts 2px on hover. That is the one liberty taken beyond the
 * design's stated 150ms colour transition, and it is what makes a grid of
 * cards feel clickable rather than printed.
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

    // Hover lift.
    transform: Translate {
        y: hover.hovered ? -2 : 0
        Behavior on y {
            NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }
    }
    borderColor: hover.hovered ? Theme.border : Theme.borderSubtle
    Behavior on borderColor {
        ColorAnimation { duration: Theme.durationNormal }
    }

    HoverHandler { id: hover }

    TapHandler {
        // Opening is the primary action, so the whole card is the target.
        onTapped: root.opened()
    }

    ColumnLayout {
        id: layout
        anchors.fill: parent
        anchors.margins: Theme.space.lg
        spacing: Theme.space.md

        // --- top row -------------------------------------------------------
        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.md

            Rectangle {
                width: 40; height: 40
                radius: Theme.radius.base
                color: Theme.primarySoft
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

            // Row actions, revealed on hover like the task list.
            RowLayout {
                spacing: 0
                opacity: hover.hovered ? 1 : 0
                Behavior on opacity {
                    NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
                }

                IconButton {
                    iconName: "edit"
                    iconSize: 18
                    tooltip: "Edit"
                    onClicked: root.editRequested()
                }
                IconButton {
                    iconName: root.archived ? "unarchive" : "archive"
                    iconSize: 18
                    tooltip: root.archived ? "Restore" : "Archive"
                    onClicked: root.archiveRequested()
                }
                IconButton {
                    iconName: "delete"
                    iconSize: 18
                    tooltip: "Delete"
                    iconColor: hovered ? Theme.danger : Theme.textMuted
                    onClicked: root.deleteRequested()
                }
            }
        }

        // --- name + description --------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2

            StcText {
                Layout.fillWidth: true
                text: root.project.name || ""
                variant: "headline-md"
                font.pixelSize: 18
                font.weight: Font.DemiBold
            }
            StcText {
                Layout.fillWidth: true
                text: root.project.description || "No description"
                variant: "body-sm"
                muted: true
                maximumLineCount: 2
                wrapMode: Text.WordWrap
                visible: true
            }
        }

        // --- progress -------------------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            spacing: Theme.space.xs

            RowLayout {
                Layout.fillWidth: true
                StcText { text: "Progress"; variant: "label-md"; muted: true }
                Item { Layout.fillWidth: true }
                StcText {
                    text: (root.project.progress || 0) + "%"
                    variant: "label-md"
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

        // --- footer ---------------------------------------------------------
        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.xs

            Icon {
                name: "event"
                size: 14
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
