import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * Activity — Phase 8.
 *
 * The audit trail. Every state-changing service records here, so this page is
 * the answer to "what did STC actually do" — including everything it did on a
 * spoken command, which is the case where the user did not watch it happen.
 *
 * It is strictly read-only. There is no edit, no delete and no "clear log"
 * button: a record the application can erase on request is not evidence of
 * anything. Entries age out on the retention window set in Settings, and
 * nowhere else.
 */
PageScaffold {
    id: root

    title: "Activity"
    subtitle: "A record of everything Titan Controls did."

    property var entries: []
    property string category: ""
    property int limit: 100

    function refresh() { entries = Data.activity(limit, category); }

    Component.onCompleted: refresh()
    onCategoryChanged: refresh()
    onLimitChanged: refresh()

    Connections {
        target: Data
        function onActivityChanged() { root.refresh(); }
    }

    /* Entries grouped under a date heading. The log is dense and uniform, so
     * without day separators it reads as one undifferentiated wall. */
    readonly property var days: {
        var out = [];
        var current = null;
        for (var i = 0; i < entries.length; ++i) {
            var day = (entries[i].occurredAt || "").substring(0, 10);
            if (current === null || current.day !== day) {
                current = { day: day, items: [] };
                out.push(current);
            }
            current.items.push(entries[i]);
        }
        return out;
    }

    function dayLabel(iso) {
        var today = Qt.formatDate(new Date(), "yyyy-MM-dd");
        var yesterday = new Date();
        yesterday.setDate(yesterday.getDate() - 1);
        if (iso === today) return "Today";
        if (iso === Qt.formatDate(yesterday, "yyyy-MM-dd")) return "Yesterday";
        return Qt.formatDate(new Date(iso), "dddd d MMMM");
    }

    // --- filters -------------------------------------------------------------
    RowLayout {
        Layout.fillWidth: true
        spacing: Theme.space.md

        SegmentedControl {
            options: [
                { value: "",         label: "Everything" },
                { value: "task",     label: "Tasks" },
                { value: "project",  label: "Projects" },
                { value: "schedule", label: "Schedule" },
                { value: "resource", label: "Resources" },
                { value: "system",   label: "System" },
            ]
            value: root.category
            onSelected: function (v) { root.category = v; }
        }

        Item { Layout.fillWidth: true }

        StcText {
            text: root.entries.length + " entr" + (root.entries.length === 1 ? "y" : "ies")
            variant: "body-sm"
            muted: true
        }
    }

    // --- timeline ------------------------------------------------------------
    Repeater {
        model: root.days

        Card {
            id: dayCard
            required property var modelData

            Layout.fillWidth: true
            title: root.dayLabel(dayCard.modelData.day)
            subtitle: dayCard.modelData.items.length + " event"
                      + (dayCard.modelData.items.length === 1 ? "" : "s")

            Divider { Layout.fillWidth: true }

            Repeater {
                model: dayCard.modelData.items

                ActivityRow {
                    Layout.fillWidth: true
                    Layout.topMargin: Theme.space.xs
                    entry: modelData
                    showDate: false
                }
            }
        }
    }

    EmptyState {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space.xxl
        visible: root.entries.length === 0
        iconName: "history"
        title: root.category === "" ? "No activity yet" : "Nothing in this category"
        description: root.category === ""
                     ? "Anything you or STC does will be recorded here."
                     : ""
    }

    // --- load more -----------------------------------------------------------
    // A page-sized step rather than infinite scroll: the log is bounded by the
    // retention window, and re-reading it is a database round trip.
    StcButton {
        Layout.alignment: Qt.AlignHCenter
        text: "Show more"
        variant: "secondary"
        visible: root.entries.length >= root.limit
        onClicked: root.limit += 100
    }

    StcText {
        Layout.fillWidth: true
        text: "Entries older than the retention window set in Settings are removed "
              + "automatically at startup."
        variant: "label-md"
        subtle: true
        horizontalAlignment: Text.AlignHCenter
    }
}
