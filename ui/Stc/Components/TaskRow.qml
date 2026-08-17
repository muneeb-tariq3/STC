import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * One task in the list.
 *
 * Anatomy: checkbox, title with metadata beneath, priority and project chips,
 * then edit/delete actions that appear on hover. Hiding row actions until
 * hover is what keeps a long list calm — the design's "confident restraint"
 * applied to a data row.
 *
 * The completion checkbox animates its tick and strikes the title through, so
 * completing something reads as a state change rather than a disappearance.
 */
Rectangle {
    id: root

    property var task: ({})
    property bool showProject: true

    signal toggled()
    signal editRequested()
    signal deleteRequested()

    readonly property bool done: task.isDone === true
    readonly property bool overdue: !done && task.dueOn !== undefined
                                    && task.dueOn !== null && task.dueOn !== ""
                                    && task.dueOn < Qt.formatDate(new Date(), "yyyy-MM-dd")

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

        // --- checkbox ------------------------------------------------------
        Rectangle {
            id: checkbox
            Layout.alignment: Qt.AlignVCenter
            width: 22; height: 22
            radius: Theme.radius.sm
            antialiasing: true
            color: root.done ? Theme.success : "transparent"
            border.width: root.done ? 0 : 2
            border.color: checkMouse.containsMouse ? Theme.primary : Theme.border

            Behavior on color {
                ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
            }
            Behavior on border.color {
                ColorAnimation { duration: Theme.durationFast }
            }

            Icon {
                anchors.centerIn: parent
                name: "check"
                size: 16
                // The tick sits on the success fill, so it takes the same
                // on-accent colour the primary button uses rather than a
                // literal white the dark scheme could never override.
                color: Theme.textOnPrimary
                opacity: root.done ? 1 : 0
                scale: root.done ? 1 : 0.4

                Behavior on opacity {
                    NumberAnimation { duration: Theme.durationNormal }
                }
                Behavior on scale {
                    NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
                }
            }

            MouseArea {
                id: checkMouse
                anchors.fill: parent
                anchors.margins: -6
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.toggled()
            }
        }

        // --- title + meta --------------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 1

            StcText {
                Layout.fillWidth: true
                text: root.task.title || ""
                variant: "body-sm"
                font.weight: Font.Medium
                font.strikeout: root.done
                color: root.done ? Theme.textSubtle : Theme.text
                Behavior on color { ColorAnimation { duration: Theme.durationNormal } }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.space.sm
                visible: dueLabel.text !== "" || projectLabel.text !== ""

                StcText {
                    id: dueLabel
                    text: {
                        if (!root.task.dueOn) return "";
                        var base = root.overdue ? "Overdue · " : "Due ";
                        return base + root.task.dueOn
                               + (root.task.dueTime ? " " + root.task.dueTime : "");
                    }
                    variant: "label-md"
                    color: root.overdue ? Theme.dangerText : Theme.textSubtle
                    font.weight: root.overdue ? Font.DemiBold : Font.Medium
                }

                StcText {
                    id: projectLabel
                    text: root.showProject && root.task.projectName
                          ? root.task.projectName : ""
                    variant: "label-md"
                    subtle: true
                }
            }
        }

        // --- priority ------------------------------------------------------
        Badge {
            Layout.alignment: Qt.AlignVCenter
            visible: root.task.priority !== undefined
                     && root.task.priority !== "normal" && !root.done
            label: root.task.priorityLabel || ""
            tone: root.task.priority === "urgent" ? "danger"
                : root.task.priority === "high" ? "warning"
                : "neutral"
        }

        // --- row actions ---------------------------------------------------
        // Revealed on hover; always reachable by keyboard because the buttons
        // stay in the focus chain even at zero opacity.
        RowLayout {
            Layout.alignment: Qt.AlignVCenter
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
                iconName: "delete"
                iconSize: 18
                tooltip: "Delete"
                iconColor: hovered ? Theme.danger : Theme.textMuted
                onClicked: root.deleteRequested()
            }
        }
    }

    Accessible.role: Accessible.CheckBox
    Accessible.name: root.task.title || ""
    Accessible.checked: root.done
    Accessible.onToggleAction: root.toggled()
}
