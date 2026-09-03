import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * One calendar entry in an agenda list.
 *
 * A time column on the left, the entry beside it, actions on hover — the same
 * anatomy as TaskRow, because the two appear on the same screens and should
 * scan as one family.
 *
 * The coloured spine encodes the kind: an entry the user created, a block of
 * time reserved for a task, or a bare reminder. It is a 3px rule rather than a
 * chip because a list of agenda items needs its left edge to stay quiet.
 */
Rectangle {
    id: root

    property var event: ({})
    property bool showDate: false

    signal editRequested()
    signal deleteRequested()

    readonly property string _kind: event.kind || "event"
    readonly property string _startClock: (event.startsAt || "").substring(11, 16)
    readonly property string _endClock: event.endsAt ? event.endsAt.substring(11, 16) : ""

    readonly property color _spine: {
        switch (_kind) {
        case "task_block": return Theme.secondary;
        case "reminder":   return Theme.warning;
        default:           return Theme.primary;
        }
    }

    implicitHeight: Math.max(56, layout.implicitHeight + Theme.space.sm * 2)
    radius: Theme.radius.base
    color: hover.hovered ? Theme.surfaceHover : "transparent"
    antialiasing: true

    Behavior on color {
        ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
    }

    HoverHandler { id: hover }

    RowLayout {
        id: layout
        anchors.fill: parent
        anchors.leftMargin: Theme.space.sm
        anchors.rightMargin: Theme.space.xs
        anchors.topMargin: Theme.space.sm
        anchors.bottomMargin: Theme.space.sm
        spacing: Theme.space.sm

        // --- time ------------------------------------------------------
        ColumnLayout {
            Layout.alignment: Qt.AlignTop
            Layout.preferredWidth: 52
            spacing: 0

            StcText {
                text: root.event.allDay ? "All day" : root._startClock
                variant: "body-sm"
                mono: !root.event.allDay
                font.weight: Font.DemiBold
            }
            StcText {
                text: root._endClock
                variant: "label-md"
                mono: true
                subtle: true
                visible: text !== "" && !root.event.allDay
            }
        }

        Rectangle {
            Layout.fillHeight: true
            Layout.topMargin: Theme.space.xs
            Layout.bottomMargin: Theme.space.xs
            Layout.preferredWidth: 3
            radius: 1.5
            color: root._spine
            antialiasing: true
            opacity: hover.hovered ? 1 : 0.75
        }

        // --- body ------------------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 1

            StcText {
                Layout.fillWidth: true
                text: root.event.title || ""
                variant: "body-sm"
                font.weight: Font.Medium
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.space.sm
                visible: dateLabel.visible || description.text !== "" || reminder.visible

                StcText {
                    id: dateLabel
                    text: (root.event.startsAt || "").substring(0, 10)
                    variant: "label-md"
                    subtle: true
                    visible: root.showDate
                }

                Icon {
                    name: "notifications"
                    size: 13
                    color: Theme.textSubtle
                    visible: reminder.visible
                }
                StcText {
                    id: reminder
                    text: root.event.reminderAt
                          ? root.event.reminderAt.substring(11, 16) : ""
                    variant: "label-md"
                    subtle: true
                    visible: text !== ""
                }

                StcText {
                    id: description
                    Layout.fillWidth: true
                    text: root.event.description || ""
                    variant: "label-md"
                    subtle: true
                }
            }
        }

        // --- actions ---------------------------------------------------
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

    Accessible.role: Accessible.ListItem
    Accessible.name: (root.event.title || "") + " at " + root._startClock
}
