import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * Notifications — Phase 8.
 *
 * What STC wanted to tell you: a reminder that came due, a task dated today.
 * These live in memory rather than SQLite, deliberately — their durable
 * counterpart is the activity log, and a restart should not resurrect a week of
 * stale nudges. That is why this page can clear the list without destroying any
 * record of what happened.
 *
 * Clicking a notification runs the action it carries, which is always a
 * navigation — the same closed vocabulary as everything else, so a notification
 * cannot become a way to execute something unusual.
 */
PageScaffold {
    id: root

    title: "Notifications"
    subtitle: "Reminders and alerts raised while STC was running."

    property var items: []
    property bool unreadOnly: false

    readonly property int unread: Notifications.unreadCount

    function refresh() { items = Notifications.list(unreadOnly); }

    Component.onCompleted: refresh()
    onUnreadOnlyChanged: refresh()

    Connections {
        target: Notifications
        function onNotificationsChanged() { root.refresh(); }
    }

    actions: [
        StcButton {
            text: "Mark all read"
            variant: "secondary"
            compact: true
            enabled: root.unread > 0
            onClicked: Notifications.markAllRead()
        },
        StcButton {
            text: "Clear"
            variant: "ghost"
            compact: true
            enabled: root.items.length > 0
            onClicked: Notifications.clear()
        }
    ]

    RowLayout {
        Layout.fillWidth: true
        spacing: Theme.space.md

        SegmentedControl {
            options: [
                { value: false, label: "All",    count: root.items.length },
                { value: true,  label: "Unread", count: root.unread },
            ]
            value: root.unreadOnly
            onSelected: function (v) { root.unreadOnly = v; }
        }

        Item { Layout.fillWidth: true }
    }

    Surface {
        Layout.fillWidth: true
        elevation: 1
        implicitHeight: Math.max(220, list.contentHeight + Theme.space.sm * 2)

        ListView {
            id: list
            anchors.fill: parent
            anchors.margins: Theme.space.sm
            model: root.items
            interactive: false
            spacing: 2

            remove: Transition {
                NumberAnimation {
                    properties: "opacity"; to: 0
                    duration: Theme.durationFast; easing.type: Theme.easing
                }
            }
            displaced: Transition {
                NumberAnimation {
                    properties: "x,y"
                    duration: Theme.durationNormal; easing.type: Theme.easing
                }
            }

            delegate: Rectangle {
                id: row
                required property var modelData

                readonly property bool unread: modelData.read !== true
                readonly property string severity: modelData.severity || "info"

                readonly property color tint: {
                    switch (severity) {
                    case "success": return Theme.successText;
                    case "warning": return Theme.warningText;
                    case "error":   return Theme.dangerText;
                    default:        return Theme.primary;
                    }
                }
                readonly property color fill: {
                    switch (severity) {
                    case "success": return Theme.successFill;
                    case "warning": return Theme.warningFill;
                    case "error":   return Theme.dangerFill;
                    default:        return Theme.primarySoft;
                    }
                }

                width: list.width
                implicitHeight: 68
                radius: Theme.radius.base
                antialiasing: true
                color: rowHover.hovered ? Theme.surfaceHover : "transparent"

                Behavior on color {
                    ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
                }

                HoverHandler { id: rowHover }

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: Theme.space.md
                    anchors.rightMargin: Theme.space.sm
                    spacing: Theme.space.md

                    Rectangle {
                        Layout.alignment: Qt.AlignVCenter
                        width: 34; height: 34; radius: 17
                        antialiasing: true
                        color: row.fill

                        Icon {
                            anchors.centerIn: parent
                            name: row.severity === "warning" ? "schedule"
                                : row.severity === "error" ? "error"
                                : row.severity === "success" ? "check_circle"
                                : "notifications"
                            size: 18
                            color: row.tint
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1

                        StcText {
                            Layout.fillWidth: true
                            text: row.modelData.title || ""
                            variant: "body-sm"
                            font.weight: row.unread ? Font.DemiBold : Font.Medium
                        }
                        StcText {
                            Layout.fillWidth: true
                            text: row.modelData.body || ""
                            variant: "label-md"
                            subtle: true
                            visible: text !== ""
                        }
                    }

                    StcText {
                        Layout.alignment: Qt.AlignVCenter
                        text: (row.modelData.createdAt || "").substring(11, 16)
                        variant: "label-md"
                        subtle: true
                    }

                    // An unread marker, not a button: reading happens by
                    // opening the thing, or by "mark all read".
                    Rectangle {
                        Layout.alignment: Qt.AlignVCenter
                        width: 8; height: 8; radius: 4
                        antialiasing: true
                        visible: row.unread
                        color: Theme.primary
                    }

                    IconButton {
                        Layout.alignment: Qt.AlignVCenter
                        iconName: "close"
                        iconSize: 16
                        tooltip: "Dismiss"
                        opacity: rowHover.hovered ? 1 : 0
                        onClicked: Notifications.dismiss(row.modelData.id)

                        Behavior on opacity {
                            NumberAnimation { duration: Theme.durationNormal }
                        }
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    z: -1
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.activate(row.modelData)
                }
            }
        }

        EmptyState {
            anchors.centerIn: parent
            width: parent.width
            visible: root.items.length === 0
            iconName: "notifications_off"
            title: root.unreadOnly ? "Nothing unread" : "No notifications"
            description: root.unreadOnly
                         ? ""
                         : "Reminders you set and tasks due today appear here."
        }
    }

    function activate(notification) {
        Notifications.markRead(notification.id);
        if (notification.action && notification.payload)
            Commands.runAction(notification.action, notification.payload);
    }
}
