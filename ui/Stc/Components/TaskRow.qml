import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * One task in the list: a completion checkbox, the title with metadata beneath,
 * priority and project chips, and edit/delete actions that fade in on hover.
 * Hiding row actions until hover keeps a long list calm.
 *
 * Completing a task animates the tick and strikes the title through, so it
 * reads as a state change rather than a disappearance.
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

    implicitHeight: 62
    radius: Theme.radius.base
    color: hover.hovered ? Theme.surfaceHover : "transparent"
    antialiasing: true

    Behavior on color {
        ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
    }

    HoverHandler { id: hover }

    // Hover accent — a short leading tick, clearer than a fill alone.
    Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        x: 0
        width: 3
        height: hover.hovered ? 22 : 0
        radius: 1.5
        color: root.overdue ? Theme.danger : Theme.primary
        antialiasing: true
        Behavior on height {
            NumberAnimation { duration: Theme.durationFast; easing.type: Theme.easing }
        }
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: Theme.space.md
        anchors.rightMargin: Theme.space.sm
        spacing: Theme.space.md

        Rectangle {
            id: checkbox
            Layout.alignment: Qt.AlignVCenter
            width: 22; height: 22
            radius: Theme.radius.sm
            antialiasing: true
            color: root.done ? Theme.success : "transparent"
            border.width: root.done ? 0 : 2
            border.color: checkMouse.containsMouse ? Theme.primary : Theme.borderStrong

            Behavior on color {
                ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
            }
            Behavior on border.color {
                ColorAnimation { duration: Theme.durationFast }
            }

            Icon {
                anchors.centerIn: parent
                name: "check"
                size: 15
                color: Theme.textOnPrimary
                opacity: root.done ? 1 : 0
                scale: root.done ? 1 : 0.4

                Behavior on opacity { NumberAnimation { duration: Theme.durationNormal } }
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
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.space.sm
                visible: dueLabel.text !== "" || projectLabel.text !== ""

                Icon {
                    name: root.overdue ? "event_busy" : "schedule"
                    size: 12
                    color: root.overdue ? Theme.dangerText : Theme.textSubtle
                    visible: dueLabel.text !== ""
                }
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

                Rectangle {
                    visible: dueLabel.text !== "" && projectLabel.text !== ""
                    width: 3; height: 3; radius: 1.5
                    color: Theme.textSubtle
                    Layout.alignment: Qt.AlignVCenter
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

        Badge {
            Layout.alignment: Qt.AlignVCenter
            visible: root.task.priority !== undefined
                     && root.task.priority !== "normal" && !root.done
            label: root.task.priorityLabel || ""
            tone: root.task.priority === "urgent" ? "danger"
                : root.task.priority === "high" ? "warning"
                : "neutral"
        }

        RowLayout {
            Layout.alignment: Qt.AlignVCenter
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
                iconName: "delete"
                iconSize: 17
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
