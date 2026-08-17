import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * Universal Search — the full-page counterpart to the command palette.
 *
 * The palette (Ctrl+K) is the design's Universal Search screen and stays the
 * primary route; this page exists because a search can also arrive from a
 * command ("find the migration notes in Titan Controls"), and a modal is the
 * wrong home for a result set you want to sit and read.
 *
 * Both surfaces call the same `Data.searchGrouped`, and both activate a result
 * by running the action it carries — so a row cannot do anything the closed
 * vocabulary does not already allow.
 */
PageScaffold {
    id: root

    title: "Search"
    subtitle: "Everything in Titan Controls, in one place."

    property string query: ""
    property var grouped: ({})

    // The order the design's palette lists categories in.
    readonly property var categoryOrder: ["Commands", "Projects", "Tasks", "Notes", "Resources"]

    readonly property var sections: {
        var out = [];
        for (var i = 0; i < categoryOrder.length; ++i) {
            var name = categoryOrder[i];
            var rows = grouped[name];
            if (rows && rows.length > 0)
                out.push({ category: name, rows: rows });
        }
        return out;
    }

    readonly property int resultCount: {
        var n = 0;
        for (var i = 0; i < sections.length; ++i) n += sections[i].rows.length;
        return n;
    }

    function search() {
        // Below two characters the service returns nothing by design; asking
        // anyway would just be a wasted round trip per keystroke.
        grouped = query.trim().length >= 2 ? Data.searchGrouped(query) : ({});
    }

    onQueryChanged: search()

    // A result may have been renamed or deleted since the last search.
    Connections {
        target: Data
        function onTasksChanged() { root.search(); }
        function onProjectsChanged() { root.search(); }
        function onNotesChanged() { root.search(); }
        function onResourcesChanged() { root.search(); }
    }

    // --- the field -----------------------------------------------------------
    StcTextField {
        id: field
        Layout.fillWidth: true
        Layout.maximumWidth: 720
        placeholderText: "Search Titan Controls…"
        iconName: "search"
        text: root.query
        onTextChanged: root.query = text

        Component.onCompleted: forceActiveFocus()
    }

    StcText {
        Layout.fillWidth: true
        text: root.query.trim().length === 0 ? ""
            : root.query.trim().length < 2 ? "Keep typing…"
            : root.resultCount + " result" + (root.resultCount === 1 ? "" : "s")
              + " for “" + root.query.trim() + "”"
        variant: "body-sm"
        muted: true
        visible: text !== ""
    }

    // --- results -------------------------------------------------------------
    Repeater {
        model: root.sections

        Card {
            id: section
            required property var modelData

            Layout.fillWidth: true
            title: section.modelData.category
            subtitle: section.modelData.rows.length + " match"
                      + (section.modelData.rows.length === 1 ? "" : "es")

            Divider { Layout.fillWidth: true }

            Repeater {
                model: section.modelData.rows

                Rectangle {
                    id: resultRow
                    required property var modelData

                    Layout.fillWidth: true
                    implicitHeight: 52
                    radius: Theme.radius.base
                    antialiasing: true
                    color: resultHover.hovered ? Theme.surfaceHover : "transparent"

                    Behavior on color {
                        ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
                    }

                    HoverHandler { id: resultHover }

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Theme.space.sm
                        anchors.rightMargin: Theme.space.sm
                        spacing: Theme.space.md

                        Icon {
                            name: resultRow.modelData.icon || "search"
                            size: 20
                            color: resultHover.hovered ? Theme.primary : Theme.textMuted
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0

                            StcText {
                                Layout.fillWidth: true
                                text: resultRow.modelData.title || ""
                                variant: "body-sm"
                                font.weight: Font.Medium
                            }
                            StcText {
                                Layout.fillWidth: true
                                text: resultRow.modelData.subtitle || ""
                                variant: "label-md"
                                subtle: true
                                visible: text !== ""
                            }
                        }

                        Icon {
                            name: "arrow_forward"
                            size: 16
                            color: Theme.textSubtle
                            opacity: resultHover.hovered ? 1 : 0

                            Behavior on opacity {
                                NumberAnimation { duration: Theme.durationFast }
                            }
                        }
                    }

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.activate(resultRow.modelData)
                    }

                    Accessible.role: Accessible.Button
                    Accessible.name: resultRow.modelData.title || ""
                }
            }
        }
    }

    EmptyState {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space.xxl
        visible: root.query.trim().length >= 2 && root.resultCount === 0
        iconName: "search_off"
        title: "Nothing matched"
        description: "Try fewer words, or a different spelling."
    }

    EmptyState {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space.xxl
        visible: root.query.trim().length < 2
        iconName: "search"
        title: "Search everything"
        description: "Projects, tasks, notes and resources — and the commands "
                     + "that create them. Ctrl+K opens the same search anywhere."
    }

    function activate(result) {
        if (!result.action)
            return;
        // Some rows are pure navigation, others are commands that need their
        // page open first; the pipeline handles both, and the NAVIGATE inside
        // the payload is what moves the user.
        Commands.runAction(result.action, result.payload || ({}));
    }
}
