import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * Tasks — Phase 4.
 *
 * Full manual CRUD: create, edit, complete, delete, filter.
 *
 * Every mutation goes through `Commands.runAction(...)`, never through a
 * service directly. A button and a spoken sentence therefore travel the same
 * validated pipeline and produce the same activity and history records —
 * which is why the list refresh below is driven by `Data.tasksChanged` rather
 * than by the click handler. The UI does not assume its own writes succeeded.
 */
PageScaffold {
    id: root

    title: "Tasks"
    subtitle: "Everything on your plate, in one list."

    property var tasks: []
    property var projectOptions: []
    property string filter: "open"

    // The task being edited, or null when the dialog is creating.
    property var editing: null

    readonly property int openCount: _count(function (t) { return !t.isDone && t.status !== "cancelled"; })
    readonly property int doneCount: _count(function (t) { return t.isDone; })
    readonly property int overdueCount: _count(function (t) {
        return !t.isDone && t.dueOn && t.dueOn < Qt.formatDate(new Date(), "yyyy-MM-dd");
    })

    function _count(predicate) {
        var n = 0;
        for (var i = 0; i < tasks.length; ++i)
            if (predicate(tasks[i])) n++;
        return n;
    }

    function refresh() {
        tasks = Data.allTasks();
        projectOptions = Data.projectOptions();
    }

    readonly property var visibleTasks: {
        var out = [];
        var today = Qt.formatDate(new Date(), "yyyy-MM-dd");
        for (var i = 0; i < tasks.length; ++i) {
            var t = tasks[i];
            var keep = false;
            switch (filter) {
            case "open":    keep = !t.isDone && t.status !== "cancelled"; break;
            case "today":   keep = !t.isDone && !!t.dueOn && t.dueOn <= today; break;
            case "done":    keep = t.isDone; break;
            default:        keep = true;
            }
            if (keep) out.push(t);
        }
        return out;
    }

    Component.onCompleted: refresh()

    Connections {
        target: Data
        function onTasksChanged() { root.refresh(); }
        function onProjectsChanged() { root.projectOptions = Data.projectOptions(); }
    }

    // --- header actions ---------------------------------------------------
    actions: [
        StcButton {
            text: "New Task"
            iconName: "add"
            variant: "primary"
            onClicked: root.openCreate()
        }
    ]

    // --- filters ----------------------------------------------------------
    RowLayout {
        Layout.fillWidth: true
        spacing: Theme.space.md

        SegmentedControl {
            id: filterControl
            options: [
                { value: "open",  label: "Open",    count: root.openCount },
                { value: "today", label: "Today" },
                { value: "done",  label: "Done",    count: root.doneCount },
                { value: "all",   label: "All" },
            ]
            value: root.filter
            onSelected: function (v) { root.filter = v; }
        }

        Item { Layout.fillWidth: true }

        Badge {
            visible: root.overdueCount > 0
            label: root.overdueCount + " overdue"
            tone: "danger"
        }
    }

    // --- list -------------------------------------------------------------
    Surface {
        Layout.fillWidth: true
        elevation: 1
        implicitHeight: Math.max(200, list.contentHeight + Theme.space.sm * 2)

        ListView {
            id: list
            anchors.fill: parent
            anchors.margins: Theme.space.sm
            model: root.visibleTasks
            interactive: false
            spacing: 2

            // Entering rows fade and rise; removed rows fade out. `displaced`
            // is what makes the gap close smoothly after a delete instead of
            // the remaining rows jumping.
            add: Transition {
                NumberAnimation {
                    properties: "opacity"; from: 0; to: 1
                    duration: Theme.durationNormal; easing.type: Theme.easing
                }
                NumberAnimation {
                    properties: "y"; from: 12
                    duration: Theme.durationNormal; easing.type: Theme.easing
                }
            }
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

            delegate: TaskRow {
                width: list.width
                task: modelData
                onToggled: root.toggleDone(modelData)
                onEditRequested: root.openEdit(modelData)
                onDeleteRequested: root.askDelete(modelData)
            }
        }

        EmptyState {
            anchors.centerIn: parent
            width: parent.width
            visible: root.visibleTasks.length === 0
            iconName: root.filter === "done" ? "check_circle" : "task_alt"
            title: {
                switch (root.filter) {
                case "done":  return "Nothing completed yet";
                case "today": return "Nothing due today";
                case "open":  return "All clear";
                default:      return "No tasks yet";
                }
            }
            description: root.filter === "open" || root.filter === "all"
                         ? "Create your first task to get started."
                         : ""
            actionText: root.filter === "open" || root.filter === "all" ? "New Task" : ""
            onActionTriggered: root.openCreate()
        }
    }

    // ======================================================================
    // Create / edit
    // ======================================================================

    function openCreate() {
        editing = null;
        form.reset();
        form.title = "New Task";
        form.subtitle = "";
        form.submitText = "Create";
        form.show();
    }

    function openEdit(task) {
        editing = task;
        form.reset();
        form.titleValue = task.title || "";
        form.notesValue = task.notes || "";
        form.dateValue = task.dueOn || "";
        form.timeValue = task.dueTime || "";
        form.priorityValue = task.priority || "normal";
        form.projectValue = task.projectId || 0;
        form.title = "Edit Task";
        form.subtitle = task.title || "";
        form.submitText = "Save changes";
        form.show();
    }

    function submitForm() {
        if (form.titleValue.trim() === "") {
            form.titleError = "A task needs a title.";
            return;
        }
        var payload = {
            title: form.titleValue.trim(),
            notes: form.notesValue,
            priority: form.priorityValue,
        };
        if (form.dateValue !== "") payload.date = form.dateValue;
        if (form.timeValue !== "") payload.time = form.timeValue;
        // 0 is the "No project" sentinel; the handler treats absent as none.
        if (form.projectValue) payload.project = form.projectValue;

        if (root.editing) {
            payload.task = root.editing.id;
            Commands.runAction("UPDATE_TASK", payload);
        } else {
            Commands.runAction("CREATE_TASK", payload);
        }
        form.hide();
    }

    function toggleDone(task) {
        // COMPLETE_TASK has no inverse in the vocabulary, so reopening is an
        // UPDATE_TASK back to "todo" rather than a second action.
        if (task.isDone)
            Commands.runAction("UPDATE_TASK", { task: task.id, status: "todo" });
        else
            Commands.runAction("COMPLETE_TASK", { task: task.id });
    }

    function askDelete(task) {
        root.editing = task;
        confirm.ask(task.title, "This task will be removed permanently.");
    }

    overlays: [
        FormDialog {
            id: form

            property string titleValue: ""
            property string notesValue: ""
            property string dateValue: ""
            property string timeValue: ""
            property string priorityValue: "normal"
            property int projectValue: 0
            property string titleError: ""

            function reset() {
                titleValue = ""; notesValue = ""; dateValue = "";
                timeValue = ""; priorityValue = "normal"; projectValue = 0;
                titleError = ""; errorText = "";
            }

            onSubmitted: root.submitForm()
            onCancelled: form.hide()

            FormField {
                label: "Title"
                required: true
                placeholder: "What needs doing?"
                text: form.titleValue
                error: form.titleError
                onTextChanged: { form.titleValue = text; form.titleError = ""; }
                onAccepted: root.submitForm()
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.space.md

                FormSelect {
                    Layout.fillWidth: true
                    label: "Priority"
                    options: [
                        { value: "low",    label: "Low" },
                        { value: "normal", label: "Normal" },
                        { value: "high",   label: "High" },
                        { value: "urgent", label: "Urgent" },
                    ]
                    value: form.priorityValue
                    onValueChosen: function (v) { form.priorityValue = v; }
                }

                FormSelect {
                    Layout.fillWidth: true
                    label: "Project"
                    options: root.projectOptions
                    value: form.projectValue
                    onValueChosen: function (v) { form.projectValue = v; }
                }
            }

            FormDateField {
                label: "Due date"
                value: form.dateValue
                onValueChanged: form.dateValue = value
            }

            FormField {
                label: "Due time"
                placeholder: "HH:MM"
                hint: "24-hour, e.g. 17:00"
                maximumLength: 5
                text: form.timeValue
                onTextChanged: form.timeValue = text
            }

            FormTextArea {
                label: "Notes"
                placeholder: "Anything else worth remembering"
                minimumLines: 3
                text: form.notesValue
                onTextChanged: form.notesValue = text
            }
        },

        ConfirmDialog {
            id: confirm
            title: "Delete task?"
            confirmText: "Delete task"

            onConfirmed: {
                // The third argument carries this dialog's confirmation, so the
                // pipeline doesn't refuse and prompt a second time in the shell.
                if (root.editing)
                    Commands.runAction("DELETE_TASK", { task: root.editing.id }, true);
                confirm.close();
                root.editing = null;
            }
            onCancelled: { confirm.close(); root.editing = null; }
        }
    ]
}
