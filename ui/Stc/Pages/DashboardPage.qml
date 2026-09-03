import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * The Home / Command Center page.
 *
 * A dated greeting, a primary-objective banner, a row of metric tiles, then a
 * two-column split of the activity feed and quick actions. Everything comes
 * from `Data.summary` / `Data.activity` — nothing is computed here.
 */
PageScaffold {
    id: root

    readonly property var summary: Data.summary
    readonly property var taskStats: summary && summary.tasks ? summary.tasks : ({})
    readonly property var projectStats: summary && summary.projects ? summary.projects : ({})

    readonly property int _hour: new Date().getHours()
    readonly property string _greeting: _hour < 12 ? "Good morning"
                                      : _hour < 18 ? "Good afternoon"
                                      : "Good evening"

    overline: Qt.formatDate(new Date(), "dddd, MMMM d")
    title: App.userName !== "" ? _greeting + ", " + App.userName : "Command Center"
    subtitle: "Everything that needs your attention, in one place."

    // --- primary objective banner -----------------------------------------
    Surface {
        Layout.fillWidth: true
        elevation: 1
        implicitHeight: bannerLayout.implicitHeight + Theme.space.lg * 2

        // Accent wash along the leading edge.
        Rectangle {
            anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
            anchors.margins: 1
            width: 4
            radius: 2
            color: root.taskStats.overdue > 0 ? Theme.danger : Theme.primary
        }

        RowLayout {
            id: bannerLayout
            anchors.fill: parent
            anchors.margins: Theme.space.lg
            anchors.leftMargin: Theme.space.lg + 6
            spacing: Theme.space.lg

            Rectangle {
                Layout.alignment: Qt.AlignTop
                width: 40; height: 40
                radius: Theme.radius.md
                color: root.taskStats.overdue > 0 ? Theme.dangerFill : Theme.primarySoft
                Icon {
                    anchors.centerIn: parent
                    name: root.taskStats.overdue > 0 ? "priority_high" : "target"
                    size: 20
                    color: root.taskStats.overdue > 0 ? Theme.dangerText : Theme.primary
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 3

                StcText {
                    text: "Primary Objective"
                    variant: "label-md"
                    color: Theme.primary
                    font.weight: Font.DemiBold
                    font.capitalization: Font.AllUppercase
                    font.letterSpacing: 0.9
                }

                StcText {
                    Layout.fillWidth: true
                    text: root.taskStats.dueToday > 0
                          ? root.taskStats.dueToday + " task" + (root.taskStats.dueToday === 1 ? "" : "s") + " due today"
                          : "Nothing due today"
                    variant: "headline-md"
                }

                StcText {
                    Layout.fillWidth: true
                    text: root.taskStats.overdue > 0
                          ? root.taskStats.overdue + " overdue and blocking your schedule."
                          : "You're on top of your schedule."
                    variant: "body-sm"
                    muted: true
                    wrapMode: Text.WordWrap
                    elide: Text.ElideNone
                }
            }

            StcButton {
                Layout.alignment: Qt.AlignVCenter
                text: "Review Tasks"
                iconName: "arrow_forward"
                variant: "primary"
                onClicked: Nav.navigate("tasks")
            }
        }
    }

    // --- metric tiles ------------------------------------------------------
    GridLayout {
        Layout.fillWidth: true
        columns: root.width > 1100 ? 4 : (root.width > 640 ? 2 : 1)
        columnSpacing: Theme.space.md
        rowSpacing: Theme.space.md

        StatCard {
            Layout.fillWidth: true
            Layout.fillHeight: true
            label: "Open Tasks"
            value: (root.taskStats.open !== undefined ? root.taskStats.open : 0).toString()
            iconName: "checklist"
            iconColor: Theme.primary
            accentColor: Theme.primary
            caption: "Across all projects"
        }

        StatCard {
            Layout.fillWidth: true
            Layout.fillHeight: true
            label: "Overdue"
            value: (root.taskStats.overdue !== undefined ? root.taskStats.overdue : 0).toString()
            iconName: "error"
            iconColor: root.taskStats.overdue > 0 ? Theme.danger : Theme.textMuted
            accentColor: root.taskStats.overdue > 0 ? Theme.danger : Theme.secondary
            caption: root.taskStats.overdue > 0 ? "Requires attention" : "All clear"
        }

        StatCard {
            Layout.fillWidth: true
            Layout.fillHeight: true
            label: "Active Projects"
            value: (root.projectStats.active !== undefined ? root.projectStats.active : 0).toString()
            iconName: "folder_special"
            iconColor: Theme.secondary
            accentColor: Theme.secondary
            caption: (root.projectStats.total || 0) + " total"
        }

        StatCard {
            Layout.fillWidth: true
            Layout.fillHeight: true
            label: "Completion"
            value: root.taskStats.total > 0
                   ? Math.round((root.taskStats.done / root.taskStats.total) * 100) + "%"
                   : "—"
            iconName: "trending_up"
            iconColor: Theme.success
            accentColor: Theme.success
            progress: root.taskStats.total > 0
                      ? root.taskStats.done / root.taskStats.total : 0
        }
    }

    // --- feed + quick actions ---------------------------------------------
    GridLayout {
        Layout.fillWidth: true
        columns: root.width > 1100 ? 3 : 1
        columnSpacing: Theme.space.md
        rowSpacing: Theme.space.md

        Card {
            Layout.fillWidth: true
            Layout.columnSpan: root.width > 1100 ? 2 : 1
            Layout.minimumHeight: 300

            SectionHeader {
                Layout.fillWidth: true
                title: "Pulse Feed"
                actionText: "View all"
                onActionTriggered: Nav.navigate("activity")
            }

            Divider { Layout.fillWidth: true }

            ListView {
                id: feed
                Layout.fillWidth: true
                Layout.preferredHeight: 220
                clip: true
                model: activityModel
                boundsBehavior: Flickable.StopAtBounds
                spacing: Theme.space.xs

                delegate: Rectangle {
                    width: feed.width
                    height: feedRow.implicitHeight + Theme.space.sm * 2
                    radius: Theme.radius.base
                    color: feedHover.hovered ? Theme.surfaceHover : "transparent"
                    Behavior on color { ColorAnimation { duration: Theme.durationFast } }
                    HoverHandler { id: feedHover }

                    RowLayout {
                        id: feedRow
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.leftMargin: Theme.space.sm
                        anchors.rightMargin: Theme.space.sm
                        spacing: Theme.space.md

                        Rectangle {
                            Layout.alignment: Qt.AlignTop
                            width: 28; height: 28
                            radius: Theme.radius.base
                            color: Theme.primarySoft
                            Icon {
                                anchors.centerIn: parent
                                name: "bolt"
                                size: 15
                                color: Theme.primary
                            }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0
                            StcText {
                                Layout.fillWidth: true
                                text: modelData.summary || ""
                                variant: "body-sm"
                            }
                            StcText {
                                Layout.fillWidth: true
                                text: modelData.occurredAt || ""
                                variant: "label-md"
                                mono: true
                                subtle: true
                            }
                        }
                    }
                }

                EmptyState {
                    anchors.centerIn: parent
                    width: parent.width
                    visible: feed.count === 0
                    iconName: "history"
                    title: "No activity yet"
                    description: "Anything you do will show up here."
                }
            }
        }

        Card {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
            title: "Quick Actions"
            iconName: "bolt"

            GridLayout {
                Layout.fillWidth: true
                columns: 2
                columnSpacing: Theme.space.sm
                rowSpacing: Theme.space.sm

                StcButton {
                    Layout.fillWidth: true
                    text: "New Task"
                    iconName: "add_task"
                    variant: "secondary"
                    onClicked: Commands.runAction("NAVIGATE", { target: "tasks" })
                }
                StcButton {
                    Layout.fillWidth: true
                    text: "New Project"
                    iconName: "create_new_folder"
                    variant: "secondary"
                    onClicked: Commands.runAction("NAVIGATE", { target: "projects" })
                }
                StcButton {
                    Layout.fillWidth: true
                    text: "Schedule"
                    iconName: "calendar_month"
                    variant: "secondary"
                    onClicked: Nav.navigate("calendar")
                }
                StcButton {
                    Layout.fillWidth: true
                    text: "Note"
                    iconName: "edit_note"
                    variant: "secondary"
                    onClicked: Nav.navigate("notes")
                }
            }
        }
    }

    property var activityModel: []
    function refresh() { activityModel = Data.activity(8); }

    Component.onCompleted: refresh()

    Connections {
        target: Data
        function onActivityChanged() { root.refresh(); }
    }
}
