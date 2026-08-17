import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * The Home / Command Center page.
 *
 * Follows the supplied dashboard design: a dated greeting above a display-size
 * headline, a full-width primary-objective banner, a row of metric tiles, then
 * a two-column split of the activity feed and quick actions.
 *
 * Data comes from `Data.summary`; nothing is computed here. This page is the
 * one real page in the foundation phase — the rest are placeholders — because
 * it exercises the whole stack: bridge properties, event-driven refresh, cards,
 * type scale, and the command pipeline via Quick Actions.
 */
PageScaffold {
    id: root

    readonly property var summary: Data.summary
    readonly property var taskStats: summary && summary.tasks ? summary.tasks : ({})
    readonly property var projectStats: summary && summary.projects ? summary.projects : ({})

    overline: Qt.formatDate(new Date(), "dddd, MMMM d")
    title: "Precision Engineering for High-Performance Business."

    // --- primary objective banner -----------------------------------------
    Surface {
        Layout.fillWidth: true
        elevation: 1
        implicitHeight: bannerLayout.implicitHeight + Theme.space.lg * 2

        RowLayout {
            id: bannerLayout
            anchors.fill: parent
            anchors.margins: Theme.space.lg
            spacing: Theme.space.lg

            ColumnLayout {
                Layout.fillWidth: true
                spacing: Theme.space.xs

                RowLayout {
                    spacing: Theme.space.sm
                    Icon { name: "target"; size: 18; color: Theme.primary }
                    StcText {
                        text: "PRIMARY OBJECTIVE"
                        variant: "label-md"
                        color: Theme.primary
                        font.letterSpacing: 0.8
                    }
                }

                StcText {
                    Layout.fillWidth: true
                    text: root.taskStats.dueToday > 0
                          ? root.taskStats.dueToday + " task" + (root.taskStats.dueToday === 1 ? "" : "s") + " due today"
                          : "Nothing due today"
                    variant: "headline-md"
                    font.weight: Font.DemiBold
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
                text: "Review Tasks"
                variant: "primary"
                onClicked: Nav.navigate("tasks")
            }
        }
    }

    // --- metric tiles ------------------------------------------------------
    GridLayout {
        Layout.fillWidth: true
        columns: root.width > 1100 ? 4 : (root.width > 700 ? 2 : 1)
        columnSpacing: Theme.space.md
        rowSpacing: Theme.space.md

        StatCard {
            Layout.fillWidth: true
            Layout.fillHeight: true
            label: "Open Tasks"
            value: (root.taskStats.open !== undefined ? root.taskStats.open : 0).toString()
            iconName: "rocket_launch"
            iconColor: Theme.primary
            caption: "Across all projects"
        }

        StatCard {
            Layout.fillWidth: true
            Layout.fillHeight: true
            label: "Overdue"
            value: (root.taskStats.overdue !== undefined ? root.taskStats.overdue : 0).toString()
            iconName: "error"
            iconColor: root.taskStats.overdue > 0 ? Theme.danger : Theme.textMuted
            caption: root.taskStats.overdue > 0 ? "Requires immediate attention" : "All clear"
        }

        StatCard {
            Layout.fillWidth: true
            Layout.fillHeight: true
            label: "Active Projects"
            value: (root.projectStats.active !== undefined ? root.projectStats.active : 0).toString()
            iconName: "folder_special"
            iconColor: Theme.secondary
            caption: (root.projectStats.total || 0) + " total"
        }

        StatCard {
            Layout.fillWidth: true
            Layout.fillHeight: true
            label: "Completion"
            value: root.taskStats.total > 0
                   ? Math.round((root.taskStats.done / root.taskStats.total) * 100) + "%"
                   : "—"
            iconName: "check_circle"
            iconColor: Theme.success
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
                actionText: "View All"
                onActionTriggered: Nav.navigate("activity")
            }

            Divider { Layout.fillWidth: true }

            ListView {
                id: feed
                Layout.fillWidth: true
                Layout.preferredHeight: 200
                clip: true
                model: activityModel
                boundsBehavior: Flickable.StopAtBounds
                spacing: Theme.space.sm

                delegate: RowLayout {
                    width: feed.width
                    spacing: Theme.space.md

                    Rectangle {
                        Layout.alignment: Qt.AlignTop
                        width: 28; height: 28; radius: 14
                        color: Theme.primarySoft
                        Icon {
                            anchors.centerIn: parent
                            name: "bolt"
                            size: 16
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
                            subtle: true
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

            GridLayout {
                Layout.fillWidth: true
                columns: 2
                columnSpacing: Theme.space.sm
                rowSpacing: Theme.space.sm

                StcButton {
                    Layout.fillWidth: true
                    text: "New Task"
                    iconName: "add_circle"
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

    // Refreshed only when the data actually changes — no polling timer.
    property var activityModel: []
    function refresh() { activityModel = Data.activity(8); }

    Component.onCompleted: refresh()

    Connections {
        target: Data
        function onActivityChanged() { root.refresh(); }
    }
}
