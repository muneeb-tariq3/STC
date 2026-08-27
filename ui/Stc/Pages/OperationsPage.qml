import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * Operations Center — Phase 10 of the original plan, built here alongside the
 * rest of the pages.
 *
 * Follows the supplied Operations Center design: summary figures across the
 * top, then the Finance & Cashflow table — no vertical rules, right-aligned
 * numbers, status chips in the last column. Per docs/DESIGN_ANALYSIS.md the
 * design's client list and avatar stacks are dropped (STC is single-user and
 * fetches nothing), while the table component itself is kept exactly.
 *
 * Money is never a float here: the service stores signed minor units and hands
 * back a formatted string, so this page displays `amountDisplay` and does no
 * arithmetic of its own.
 */
PageScaffold {
    id: root

    title: "Operations Center"
    subtitle: "Intelligence and control over business vitals."

    property var operations: []
    property var summary: ({})
    property var categories: []
    property var projectOptions: []
    property string statusFilter: ""
    property string categoryFilter: ""
    property var editing: null

    function refresh() {
        operations = Data.operations();
        summary = Data.operationSummary();
        categories = Data.operationCategories();
        projectOptions = Data.projectOptions();
    }

    Component.onCompleted: refresh()

    Connections {
        target: Data
        function onOperationsChanged() { root.refresh(); }
        function onProjectsChanged() { root.projectOptions = Data.projectOptions(); }
    }

    readonly property var visibleOperations: {
        var out = [];
        for (var i = 0; i < operations.length; ++i) {
            var entry = operations[i];
            if (statusFilter !== "" && entry.status !== statusFilter) continue;
            if (categoryFilter !== "" && entry.category !== categoryFilter) continue;
            out.push(entry);
        }
        return out;
    }

    function money(value) {
        return (value === undefined || value === null)
               ? "—"
               : Number(value).toLocaleString(Qt.locale(), "f", 2);
    }

    actions: [
        StcButton {
            text: "Log Entry"
            iconName: "add"
            variant: "primary"
            onClicked: root.openCreate()
        }
    ]

    // --- summary figures -----------------------------------------------------
    GridLayout {
        Layout.fillWidth: true
        columns: root.width > 1100 ? 4 : (root.width > 700 ? 2 : 1)
        columnSpacing: Theme.space.md
        rowSpacing: Theme.space.md

        StatCard {
            Layout.fillWidth: true
            Layout.fillHeight: true
            label: "Inflow"
            value: root.money(root.summary.inflow)
            iconName: "trending_up"
            iconColor: Theme.success
            caption: "Recorded across all entries"
        }

        StatCard {
            Layout.fillWidth: true
            Layout.fillHeight: true
            label: "Outflow"
            value: root.money(root.summary.outflow)
            iconName: "trending_down"
            iconColor: Theme.warning
            caption: "Recorded across all entries"
        }

        StatCard {
            Layout.fillWidth: true
            Layout.fillHeight: true
            label: "Net"
            value: root.money(root.summary.net)
            iconName: "account_balance"
            iconColor: (root.summary.net || 0) >= 0 ? Theme.success : Theme.danger
            trend: (root.summary.net || 0) === 0 ? "none"
                 : (root.summary.net || 0) > 0 ? "up" : "down"
            trendText: (root.summary.net || 0) >= 0 ? "In surplus" : "In deficit"
        }

        StatCard {
            Layout.fillWidth: true
            Layout.fillHeight: true
            label: "Open"
            value: ((root.summary.pending || 0) + (root.summary.planned || 0)).toString()
            iconName: "pending_actions"
            iconColor: Theme.primary
            caption: (root.summary.completed || 0) + " completed"
        }
    }

    // --- filters -------------------------------------------------------------
    RowLayout {
        Layout.fillWidth: true
        spacing: Theme.space.md

        SegmentedControl {
            options: [
                { value: "",          label: "All" },
                { value: "planned",   label: "Planned" },
                { value: "pending",   label: "Pending" },
                { value: "completed", label: "Completed" },
                { value: "cancelled", label: "Cancelled" },
            ]
            value: root.statusFilter
            onSelected: function (v) { root.statusFilter = v; }
        }

        Item { Layout.fillWidth: true }

        StcText {
            text: root.visibleOperations.length + " entr"
                  + (root.visibleOperations.length === 1 ? "y" : "ies")
            variant: "body-sm"
            muted: true
        }
    }

    // Category chips. Rendered from the categories actually in use rather than
    // a fixed list, because the category field is free text by design.
    Flow {
        Layout.fillWidth: true
        // A Flow's implicitWidth is its contents *unwrapped*, which a
        // ColumnLayout would otherwise adopt as the width it wants — so past a
        // handful of categories this row would stop wrapping and push the page
        // wider than the window instead. Latent until someone has enough
        // categories; stated here so it stays latent.
        Layout.preferredWidth: 0
        Layout.preferredHeight: implicitHeight
        spacing: Theme.space.xs
        visible: root.categories.length > 0

        Repeater {
            model: [""].concat(root.categories)

            Rectangle {
                id: chip
                required property var modelData

                readonly property bool selected: root.categoryFilter === chip.modelData

                implicitWidth: chipLabel.implicitWidth + Theme.space.md
                implicitHeight: 26
                radius: Theme.radius.pill
                antialiasing: true
                color: selected ? Theme.primarySoft
                     : chipMouse.containsMouse ? Theme.surfaceHover
                     : "transparent"
                border.width: 1
                border.color: selected ? Theme.primary : Theme.border

                Behavior on color {
                    ColorAnimation { duration: Theme.durationFast; easing.type: Theme.easing }
                }

                StcText {
                    id: chipLabel
                    anchors.centerIn: parent
                    text: chip.modelData === "" ? "Every category" : chip.modelData
                    variant: "label-md"
                    color: chip.selected ? Theme.textOnPrimarySoft : Theme.textMuted
                }

                MouseArea {
                    id: chipMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.categoryFilter = chip.modelData
                }
            }
        }
    }

    // --- the table -----------------------------------------------------------
    Surface {
        Layout.fillWidth: true
        elevation: 1
        implicitHeight: tableColumn.implicitHeight + Theme.space.lg * 2

        ColumnLayout {
            id: tableColumn
            anchors.fill: parent
            anchors.margins: Theme.space.lg
            spacing: Theme.space.sm

            SectionHeader {
                Layout.fillWidth: true
                title: "Ledger"
                variant: "headline-md"
            }

            // The six columns need ~570px at their stated widths -- narrower
            // than that, this scrolls horizontally rather than crushing a
            // column unreadable. See tests/pages/test_every_page_layout.py.
            ScrollView {
                id: ledgerScroll
                Layout.fillWidth: true
                Layout.preferredHeight: ledgerRows.implicitHeight
                visible: root.visibleOperations.length > 0
                clip: true
                ScrollBar.vertical.policy: ScrollBar.AlwaysOff

                ColumnLayout {
                    id: ledgerRows
                    width: Math.max(ledgerScroll.width, 618)
                    spacing: Theme.space.sm

                    // header row
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: Theme.space.md

                        StcText { Layout.preferredWidth: 96; text: "Date";     variant: "label-md"; subtle: true }
                        StcText { Layout.fillWidth: true;    text: "Entry";    variant: "label-md"; subtle: true }
                        StcText { Layout.preferredWidth: 140; text: "Category"; variant: "label-md"; subtle: true }
                        StcText {
                            Layout.preferredWidth: 130
                            text: "Amount"
                            variant: "label-md"
                            subtle: true
                            horizontalAlignment: Text.AlignRight
                        }
                        StcText { Layout.preferredWidth: 100; text: "Status"; variant: "label-md"; subtle: true }
                        Item { Layout.preferredWidth: 72 }
                    }

                    Divider { Layout.fillWidth: true }

                    Repeater {
                        model: root.visibleOperations

                        Rectangle {
                            id: entryRow
                            required property var modelData

                            Layout.fillWidth: true
                            implicitHeight: 48
                            radius: Theme.radius.base
                            antialiasing: true
                            color: entryHover.hovered ? Theme.surfaceHover : "transparent"

                            Behavior on color {
                                ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
                            }

                            HoverHandler { id: entryHover }

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: Theme.space.xs
                                anchors.rightMargin: Theme.space.xs
                                spacing: Theme.space.md

                                StcText {
                                    Layout.preferredWidth: 96
                                    text: entryRow.modelData.occurredOn || ""
                                    variant: "body-sm"
                                    muted: true
                                }

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 0

                                    StcText {
                                        Layout.fillWidth: true
                                        text: entryRow.modelData.title || ""
                                        variant: "body-sm"
                                        font.weight: Font.Medium
                                    }
                                    StcText {
                                        Layout.fillWidth: true
                                        text: entryRow.modelData.projectName || ""
                                        variant: "label-md"
                                        subtle: true
                                        visible: text !== ""
                                    }
                                }

                                StcText {
                                    Layout.preferredWidth: 140
                                    text: entryRow.modelData.category || "—"
                                    variant: "body-sm"
                                    muted: true
                                }

                                // Numbers right-aligned and tinted by direction, as the
                                // design's cashflow table shows.
                                StcText {
                                    Layout.preferredWidth: 130
                                    text: entryRow.modelData.amountDisplay || "—"
                                    variant: "body-sm"
                                    horizontalAlignment: Text.AlignRight
                                    font.weight: Font.Medium
                                    color: entryRow.modelData.amountMinor === null
                                           || entryRow.modelData.amountMinor === undefined
                                           ? Theme.textMuted
                                         : entryRow.modelData.isInflow ? Theme.successText
                                         : Theme.dangerText
                                }

                                Badge {
                                    Layout.preferredWidth: 100
                                    Layout.alignment: Qt.AlignVCenter
                                    label: entryRow.modelData.statusLabel || ""
                                    tone: entryRow.modelData.statusTone || "neutral"
                                }

                                RowLayout {
                                    Layout.preferredWidth: 72
                                    Layout.alignment: Qt.AlignVCenter
                                    spacing: 0
                                    opacity: entryHover.hovered ? 1 : 0

                                    Behavior on opacity {
                                        NumberAnimation {
                                            duration: Theme.durationNormal; easing.type: Theme.easing
                                        }
                                    }

                                    IconButton {
                                        iconName: "edit"
                                        iconSize: 18
                                        tooltip: "Edit"
                                        onClicked: root.openEdit(entryRow.modelData)
                                    }
                                    IconButton {
                                        iconName: "delete"
                                        iconSize: 18
                                        tooltip: "Delete"
                                        iconColor: hovered ? Theme.danger : Theme.textMuted
                                        onClicked: root.askDelete(entryRow.modelData)
                                    }
                                }
                            }
                        }
                    }
                }
            }

            EmptyState {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space.lg
                visible: root.visibleOperations.length === 0
                iconName: "settings_input_component"
                title: root.operations.length === 0 ? "Nothing logged yet" : "Nothing matches"
                description: root.operations.length === 0
                             ? "Record an operational entry — a cost, a payment, a milestone."
                             : ""
                actionText: root.operations.length === 0 ? "Log Entry" : ""
                onActionTriggered: root.openCreate()
            }
        }
    }

    // ======================================================================
    // Create / edit
    // ======================================================================

    function openCreate() {
        editing = null;
        form.reset();
        form.dateValue = Qt.formatDate(new Date(), "yyyy-MM-dd");
        form.title = "Log Entry";
        form.subtitle = "";
        form.submitText = "Log it";
        form.show();
    }

    function openEdit(operation) {
        editing = operation;
        form.reset();
        form.titleValue = operation.title || "";
        form.categoryValue = operation.category || "";
        form.statusValue = operation.status || "pending";
        form.amountValue = operation.amount !== null && operation.amount !== undefined
                           ? String(operation.amount) : "";
        form.currencyValue = operation.currency || "";
        form.dateValue = operation.occurredOn || "";
        form.notesValue = operation.notes || "";
        form.projectValue = operation.projectId || 0;
        form.title = "Edit Entry";
        form.subtitle = operation.title || "";
        form.submitText = "Save changes";
        form.show();
    }

    function submitForm() {
        if (form.titleValue.trim() === "") {
            form.titleError = "An entry needs a title.";
            return;
        }

        var payload = {
            title: form.titleValue.trim(),
            category: form.categoryValue.trim(),
            status: form.statusValue,
            notes: form.notesValue,
        };
        if (form.amountValue.trim() !== "") payload.amount = form.amountValue.trim();
        if (form.currencyValue.trim() !== "") payload.currency = form.currencyValue.trim();
        if (form.dateValue !== "") payload.date = form.dateValue;
        if (form.projectValue) payload.project = form.projectValue;

        if (root.editing) {
            payload.operation = root.editing.id;
            Commands.runAction("UPDATE_OPERATION", payload);
        } else {
            Commands.runAction("CREATE_OPERATION", payload);
        }
        form.hide();
    }

    function askDelete(operation) {
        root.editing = operation;
        confirm.ask(operation.title, "This ledger entry will be removed permanently.");
    }

    overlays: [
        FormDialog {
            id: form

            property string titleValue: ""
            property string categoryValue: ""
            property string statusValue: "pending"
            property string amountValue: ""
            property string currencyValue: ""
            property string dateValue: ""
            property string notesValue: ""
            property int projectValue: 0
            property string titleError: ""

            function reset() {
                titleValue = ""; categoryValue = ""; statusValue = "pending";
                amountValue = ""; currencyValue = ""; dateValue = "";
                notesValue = ""; projectValue = 0; titleError = ""; errorText = "";
            }

            onSubmitted: root.submitForm()
            onCancelled: form.hide()

            FormField {
                label: "Entry"
                required: true
                placeholder: "e.g. Server renewal"
                text: form.titleValue
                error: form.titleError
                onTextChanged: { form.titleValue = text; form.titleError = ""; }
                onAccepted: root.submitForm()
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.space.md

                FormField {
                    Layout.fillWidth: true
                    label: "Amount"
                    placeholder: "-1200.00"
                    hint: "Negative for money out."
                    text: form.amountValue
                    onTextChanged: form.amountValue = text
                }

                FormField {
                    Layout.preferredWidth: 110
                    label: "Currency"
                    placeholder: "USD"
                    maximumLength: 8
                    text: form.currencyValue
                    onTextChanged: form.currencyValue = text
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.space.md

                FormField {
                    Layout.fillWidth: true
                    label: "Category"
                    placeholder: "Infrastructure, Payroll…"
                    text: form.categoryValue
                    onTextChanged: form.categoryValue = text
                }

                FormSelect {
                    Layout.fillWidth: true
                    label: "Status"
                    options: [
                        { value: "planned",   label: "Planned" },
                        { value: "pending",   label: "Pending" },
                        { value: "completed", label: "Completed" },
                        { value: "cancelled", label: "Cancelled" },
                    ]
                    value: form.statusValue
                    onValueChosen: function (v) { form.statusValue = v; }
                }
            }

            FormSelect {
                label: "Project"
                options: root.projectOptions
                value: form.projectValue
                onValueChosen: function (v) { form.projectValue = v; }
            }

            FormDateField {
                label: "Date"
                value: form.dateValue
                hint: "Defaults to today."
                onValueChanged: form.dateValue = value
            }

            FormTextArea {
                label: "Notes"
                placeholder: "Invoice number, contact, anything worth keeping"
                minimumLines: 2
                text: form.notesValue
                onTextChanged: form.notesValue = text
            }
        },

        ConfirmDialog {
            id: confirm
            title: "Delete entry?"
            confirmText: "Delete entry"

            onConfirmed: {
                if (root.editing)
                    Commands.runAction("DELETE_OPERATION", { operation: root.editing.id }, true);
                confirm.close();
                root.editing = null;
            }
            onCancelled: { confirm.close(); root.editing = null; }
        }
    ]
}
