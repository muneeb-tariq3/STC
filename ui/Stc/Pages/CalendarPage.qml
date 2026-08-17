import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * Calendar — Phase 6.
 *
 * A month grid beside the selected day's agenda. The month is the primary
 * surface because the design's language is overview-first; the agenda answers
 * "and what about that day" without a second screen.
 *
 * One read per month, not one per day: `Data.eventsInMonth` fills `monthEvents`
 * and the agenda filters that array by date prefix. Selecting a day is then
 * free, which matters because it happens on every arrow key.
 *
 * Writes go through `Commands.runAction(...)` like everywhere else, and the
 * refresh is driven by `Data.scheduleChanged` — so an entry created by voice
 * appears here without this page knowing voice exists.
 */
PageScaffold {
    id: root

    title: "Calendar"
    subtitle: "Your schedule, week by week."

    property var monthEvents: []
    property string selectedDate: Qt.formatDate(new Date(), "yyyy-MM-dd")
    property var editing: null

    // The month on display, as a first-of-month Date. Kept as a Date rather
    // than a year/month pair so month arithmetic stays in one place.
    property date shownMonth: {
        var now = new Date();
        return new Date(now.getFullYear(), now.getMonth(), 1);
    }

    readonly property string todayIso: Qt.formatDate(new Date(), "yyyy-MM-dd")
    readonly property bool wide: width > 900

    // --- data ---------------------------------------------------------------

    property var upcoming: []

    function refresh() {
        monthEvents = Data.eventsInMonth(shownMonth.getFullYear(), shownMonth.getMonth() + 1);
        upcoming = Data.upcomingEvents(5);
    }

    Component.onCompleted: refresh()
    onShownMonthChanged: refresh()

    Connections {
        target: Data
        function onScheduleChanged() { root.refresh(); }
    }

    /* Grouped once whenever the month's events change, rather than rescanned
     * per lookup. The grid asks `countOn` 42 times on every render — of this
     * month and of every month arrowed through afterwards — and a linear scan
     * of `monthEvents` per cell made that O(42 x events) plus 42 throwaway
     * array allocations just to read a `.length`. Grouping once is O(events). */
    readonly property var eventsByDay: {
        var out = {};
        for (var i = 0; i < monthEvents.length; ++i) {
            var iso = (monthEvents[i].startsAt || "").substring(0, 10);
            (out[iso] || (out[iso] = [])).push(monthEvents[i]);
        }
        return out;
    }

    function eventsOn(iso) { return eventsByDay[iso] || []; }

    function countOn(iso) {
        var day = eventsByDay[iso];
        return day ? day.length : 0;
    }

    readonly property var selectedEvents: eventsOn(selectedDate)

    // --- month arithmetic ---------------------------------------------------

    function shiftMonth(delta) {
        shownMonth = new Date(shownMonth.getFullYear(), shownMonth.getMonth() + delta, 1);
    }

    function goToToday() {
        var now = new Date();
        shownMonth = new Date(now.getFullYear(), now.getMonth(), 1);
        selectedDate = todayIso;
    }

    /* 42 cells: six weeks from the Monday on or before the 1st. A fixed cell
     * count keeps the grid from changing height as the user pages through
     * months, which is far less distracting than a grid that grows a row. */
    readonly property var cells: {
        var first = new Date(shownMonth.getFullYear(), shownMonth.getMonth(), 1);
        // getDay() is Sunday-based; the design's week starts on Monday.
        var lead = (first.getDay() + 6) % 7;
        var start = new Date(first.getFullYear(), first.getMonth(), 1 - lead);

        var out = [];
        for (var i = 0; i < 42; ++i) {
            var day = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
            out.push({
                iso: Qt.formatDate(day, "yyyy-MM-dd"),
                dayNumber: day.getDate(),
                inMonth: day.getMonth() === shownMonth.getMonth(),
            });
        }
        return out;
    }

    // --- header -------------------------------------------------------------

    overline: Qt.formatDate(shownMonth, "MMMM yyyy")

    actions: [
        StcButton {
            text: "Today"
            variant: "secondary"
            compact: true
            onClicked: root.goToToday()
        },
        IconButton {
            iconName: "chevron_left"
            tooltip: "Previous month"
            onClicked: root.shiftMonth(-1)
        },
        IconButton {
            iconName: "chevron_right"
            tooltip: "Next month"
            onClicked: root.shiftMonth(1)
        },
        StcButton {
            text: "New Entry"
            iconName: "add"
            variant: "primary"
            onClicked: root.openCreate(root.selectedDate)
        }
    ]

    // --- month grid + agenda ------------------------------------------------

    RowLayout {
        Layout.fillWidth: true
        spacing: Theme.space.md

        // ---- month ----------------------------------------------------
        Surface {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
            elevation: 1
            implicitHeight: monthColumn.implicitHeight + Theme.space.md * 2

            ColumnLayout {
                id: monthColumn
                anchors.fill: parent
                anchors.margins: Theme.space.md
                spacing: Theme.space.sm

                // weekday header
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 0

                    Repeater {
                        model: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

                        StcText {
                            Layout.fillWidth: true
                            text: modelData
                            variant: "label-md"
                            subtle: true
                            horizontalAlignment: Text.AlignHCenter
                        }
                    }
                }

                Divider { Layout.fillWidth: true }

                GridLayout {
                    Layout.fillWidth: true
                    columns: 7
                    columnSpacing: 2
                    rowSpacing: 2

                    Repeater {
                        model: root.cells

                        Rectangle {
                            id: cell

                            required property var modelData

                            readonly property bool isToday: modelData.iso === root.todayIso
                            readonly property bool isSelected: modelData.iso === root.selectedDate
                            readonly property int eventCount: root.countOn(modelData.iso)

                            Layout.fillWidth: true
                            Layout.preferredHeight: 76
                            radius: Theme.radius.base
                            antialiasing: true

                            color: isSelected ? Theme.primarySoft
                                 : cellMouse.containsMouse ? Theme.surfaceHover
                                 : "transparent"
                            border.width: isToday && !isSelected ? 1 : 0
                            border.color: Theme.primary

                            Behavior on color {
                                ColorAnimation { duration: Theme.durationFast; easing.type: Theme.easing }
                            }

                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: Theme.space.xs
                                spacing: 2

                                StcText {
                                    Layout.fillWidth: true
                                    text: cell.modelData.dayNumber
                                    variant: "body-sm"
                                    horizontalAlignment: Text.AlignHCenter
                                    font.weight: cell.isToday || cell.isSelected
                                                 ? Font.DemiBold : Font.Normal
                                    color: !cell.modelData.inMonth ? Theme.textSubtle
                                         : cell.isSelected ? Theme.textOnPrimarySoft
                                         : cell.isToday ? Theme.primary
                                         : Theme.text
                                }

                                // Up to three dots, then a count. Rendering one
                                // dot per entry would turn a busy day into a
                                // grey smear.
                                RowLayout {
                                    Layout.alignment: Qt.AlignHCenter
                                    spacing: 3
                                    visible: cell.eventCount > 0

                                    Repeater {
                                        model: Math.min(cell.eventCount, 3)

                                        Rectangle {
                                            width: 5; height: 5; radius: 2.5
                                            antialiasing: true
                                            color: cell.isSelected ? Theme.primary : Theme.secondary
                                        }
                                    }
                                }

                                StcText {
                                    Layout.fillWidth: true
                                    visible: cell.eventCount > 3
                                    text: cell.eventCount + " entries"
                                    variant: "label-md"
                                    subtle: true
                                    font.pixelSize: 10
                                    horizontalAlignment: Text.AlignHCenter
                                }

                                Item { Layout.fillHeight: true }
                            }

                            MouseArea {
                                id: cellMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: root.selectedDate = cell.modelData.iso
                                onDoubleClicked: root.openCreate(cell.modelData.iso)
                            }

                            Accessible.role: Accessible.Cell
                            Accessible.name: cell.modelData.iso + ", "
                                             + cell.eventCount + " entries"
                        }
                    }
                }
            }
        }

        // ---- agenda ---------------------------------------------------
        Surface {
            Layout.preferredWidth: 360
            Layout.alignment: Qt.AlignTop
            visible: root.wide
            elevation: 1
            implicitHeight: Math.max(320, agendaColumn.implicitHeight + Theme.space.lg * 2)

            ColumnLayout {
                id: agendaColumn
                anchors.fill: parent
                anchors.margins: Theme.space.lg
                spacing: Theme.space.md

                SectionHeader {
                    Layout.fillWidth: true
                    title: root.selectedDate === root.todayIso
                           ? "Today" : Qt.formatDate(new Date(root.selectedDate), "ddd d MMM")
                    actionText: "Add"
                    onActionTriggered: root.openCreate(root.selectedDate)
                }

                Divider { Layout.fillWidth: true }

                Repeater {
                    model: root.selectedEvents

                    EventRow {
                        Layout.fillWidth: true
                        event: modelData
                        onEditRequested: root.openEdit(modelData)
                        onDeleteRequested: root.askDelete(modelData)
                    }
                }

                EmptyState {
                    Layout.fillWidth: true
                    Layout.topMargin: Theme.space.lg
                    visible: root.selectedEvents.length === 0
                    iconName: "event_available"
                    title: "Nothing scheduled"
                    description: "Double-click a day, or add an entry."
                    actionText: "New Entry"
                    onActionTriggered: root.openCreate(root.selectedDate)
                }
            }
        }
    }

    // --- narrow-window agenda ------------------------------------------------
    // Below the two-column breakpoint the agenda moves under the grid rather
    // than disappearing: the selected day is the point of selecting a day.
    Card {
        Layout.fillWidth: true
        visible: !root.wide
        title: Qt.formatDate(new Date(root.selectedDate), "dddd d MMMM")

        Repeater {
            model: root.selectedEvents

            EventRow {
                Layout.fillWidth: true
                event: modelData
                onEditRequested: root.openEdit(modelData)
                onDeleteRequested: root.askDelete(modelData)
            }
        }

        StcText {
            Layout.fillWidth: true
            visible: root.selectedEvents.length === 0
            text: "Nothing scheduled."
            variant: "body-sm"
            muted: true
        }
    }

    // --- upcoming ------------------------------------------------------------

    Card {
        Layout.fillWidth: true
        title: "Coming up"
        subtitle: "The next five entries, whichever month they fall in."

        Repeater {
            model: root.upcoming

            EventRow {
                Layout.fillWidth: true
                event: modelData
                showDate: true
                onEditRequested: root.openEdit(modelData)
                onDeleteRequested: root.askDelete(modelData)
            }
        }

        StcText {
            Layout.fillWidth: true
            visible: root.upcoming.length === 0
            text: "Nothing on the horizon."
            variant: "body-sm"
            muted: true
        }
    }

    // ======================================================================
    // Create / edit
    // ======================================================================

    function openCreate(iso) {
        editing = null;
        form.reset();
        form.dateValue = iso || root.selectedDate;
        form.title = "New Entry";
        form.subtitle = "";
        form.submitText = "Create";
        form.show();
    }

    function openEdit(event) {
        editing = event;
        form.reset();
        form.titleValue = event.title || "";
        form.descriptionValue = event.description || "";
        form.dateValue = (event.startsAt || "").substring(0, 10);
        form.timeValue = (event.startsAt || "").substring(11, 16);
        form.durationValue = root.durationOf(event);
        form.reminderValue = event.reminderAt ? event.reminderAt.substring(11, 16) : "";
        form.title = "Edit Entry";
        form.subtitle = event.title || "";
        form.submitText = "Save changes";
        form.show();
    }

    function durationOf(event) {
        if (!event.endsAt || !event.startsAt) return 60;
        var start = new Date(event.startsAt.replace(" ", "T"));
        var end = new Date(event.endsAt.replace(" ", "T"));
        var minutes = Math.round((end.getTime() - start.getTime()) / 60000);
        return minutes > 0 ? minutes : 60;
    }

    function submitForm() {
        if (form.titleValue.trim() === "") {
            form.titleError = "An entry needs a title.";
            return;
        }
        if (form.dateValue === "") {
            form.errorText = "Pick a date for this entry.";
            return;
        }

        var payload = {
            title: form.titleValue.trim(),
            date: form.dateValue,
            description: form.descriptionValue,
            duration: form.durationValue,
        };
        if (form.timeValue !== "") payload.time = form.timeValue;
        if (form.reminderValue !== "") payload.reminder = form.reminderValue;

        if (root.editing) {
            payload.event = root.editing.id;
            Commands.runAction("UPDATE_EVENT", payload);
        } else {
            Commands.runAction("CREATE_EVENT", payload);
        }
        form.hide();
    }

    function askDelete(event) {
        root.editing = event;
        confirm.ask(event.title, "This calendar entry will be removed permanently.");
    }

    overlays: [
        FormDialog {
            id: form

            property string titleValue: ""
            property string descriptionValue: ""
            property string dateValue: ""
            property string timeValue: ""
            property string reminderValue: ""
            property int durationValue: 60
            property string titleError: ""

            function reset() {
                titleValue = ""; descriptionValue = ""; dateValue = "";
                timeValue = ""; reminderValue = ""; durationValue = 60;
                titleError = ""; errorText = "";
            }

            onSubmitted: root.submitForm()
            onCancelled: form.hide()

            FormField {
                label: "Title"
                required: true
                placeholder: "What is it?"
                text: form.titleValue
                error: form.titleError
                onTextChanged: { form.titleValue = text; form.titleError = ""; }
                onAccepted: root.submitForm()
            }

            FormDateField {
                label: "Date"
                required: true
                value: form.dateValue
                onValueChanged: form.dateValue = value
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.space.md

                FormField {
                    Layout.fillWidth: true
                    label: "Start time"
                    placeholder: "HH:MM"
                    hint: "24-hour. Defaults to 09:00."
                    maximumLength: 5
                    text: form.timeValue
                    onTextChanged: form.timeValue = text
                }

                FormSelect {
                    Layout.fillWidth: true
                    label: "Length"
                    options: [
                        { value: 15,  label: "15 minutes" },
                        { value: 30,  label: "30 minutes" },
                        { value: 60,  label: "1 hour" },
                        { value: 90,  label: "1½ hours" },
                        { value: 120, label: "2 hours" },
                        { value: 240, label: "Half a day" },
                    ]
                    value: form.durationValue
                    onValueChosen: function (v) { form.durationValue = v; }
                }
            }

            FormField {
                label: "Remind me at"
                placeholder: "HH:MM"
                hint: "On the day of the entry. Leave blank for no reminder."
                maximumLength: 5
                text: form.reminderValue
                onTextChanged: form.reminderValue = text
            }

            FormTextArea {
                label: "Notes"
                placeholder: "Agenda, dial-in, anything useful"
                minimumLines: 3
                text: form.descriptionValue
                onTextChanged: form.descriptionValue = text
            }
        },

        ConfirmDialog {
            id: confirm
            title: "Delete entry?"
            confirmText: "Delete entry"

            onConfirmed: {
                if (root.editing)
                    Commands.runAction("DELETE_EVENT", { event: root.editing.id }, true);
                confirm.close();
                root.editing = null;
            }
            onCancelled: { confirm.close(); root.editing = null; }
        }
    ]
}
