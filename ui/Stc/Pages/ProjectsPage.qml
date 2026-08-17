import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * Projects Hub — Phase 5.
 *
 * Follows the supplied Projects Hub design: a title block, a segmented filter
 * top-right, and a responsive card grid. Full manual CRUD, plus archive as the
 * reversible alternative to deletion.
 *
 * As on the Tasks page, every write goes through `Commands.runAction(...)` and
 * the grid refreshes from `Data.projectsChanged` rather than from the click.
 */
PageScaffold {
    id: root

    title: "Projects Hub"
    subtitle: "Manage and monitor active workstreams."

    property var projects: []
    property string filter: "active"
    property var editing: null

    // Measured against the *content* width, which is the window minus the
    // 280px sidebar and the page margins — not the window width.
    readonly property int columns: width > 1100 ? 3 : (width > 760 ? 2 : 1)

    function _count(status) {
        var n = 0;
        for (var i = 0; i < projects.length; ++i)
            if (projects[i].status === status) n++;
        return n;
    }

    readonly property var visibleProjects: {
        if (filter === "all") return projects;
        var out = [];
        for (var i = 0; i < projects.length; ++i)
            if (projects[i].status === filter) out.push(projects[i]);
        return out;
    }

    function refresh() {
        // `Data.projects("")` excludes archived; the archived filter asks for
        // them explicitly, which is why this passes the status through.
        projects = filter === "archived" ? Data.projects("archived") : Data.projects();
    }

    Component.onCompleted: refresh()
    onFilterChanged: refresh()

    Connections {
        target: Data
        function onProjectsChanged() { root.refresh(); }
    }

    actions: [
        StcButton {
            text: "New Project"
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
            options: [
                { value: "active",    label: "Active",    count: root._count("active") },
                { value: "on_hold",   label: "On Hold",   count: root._count("on_hold") },
                { value: "completed", label: "Completed" },
                { value: "archived",  label: "Archived" },
            ]
            value: root.filter
            onSelected: function (v) { root.filter = v; }
        }

        Item { Layout.fillWidth: true }

        StcText {
            text: root.visibleProjects.length + " project"
                  + (root.visibleProjects.length === 1 ? "" : "s")
            variant: "body-sm"
            muted: true
        }
    }

    // --- grid -------------------------------------------------------------
    GridLayout {
        Layout.fillWidth: true
        columns: root.columns
        columnSpacing: Theme.space.md
        rowSpacing: Theme.space.md

        Repeater {
            model: root.visibleProjects

            ProjectCard {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignTop
                project: modelData

                // A staggered fade-in. The delay is capped so the last card in
                // a long grid never waits noticeably, and collapses to zero
                // under reduced motion along with the fade itself.
                opacity: 0
                SequentialAnimation on opacity {
                    PauseAnimation {
                        duration: Theme.reducedMotion ? 0 : Math.min(index * 40, 320)
                    }
                    NumberAnimation {
                        to: 1
                        duration: Theme.durationSlow
                        easing.type: Theme.easing
                    }
                }

                onOpened: root.openEdit(modelData)
                onEditRequested: root.openEdit(modelData)
                onDeleteRequested: root.askDelete(modelData)
                onArchiveRequested: root.toggleArchive(modelData)
            }
        }
    }

    EmptyState {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space.xxl
        visible: root.visibleProjects.length === 0
        iconName: "folder_open"
        title: root.filter === "archived" ? "Nothing archived"
             : root.filter === "active" ? "No active projects"
             : "Nothing here"
        description: root.filter === "active"
                     ? "Create a project to group your tasks."
                     : ""
        actionText: root.filter === "active" ? "New Project" : ""
        onActionTriggered: root.openCreate()
    }

    // ======================================================================
    // Create / edit
    // ======================================================================

    function openCreate() {
        editing = null;
        form.reset();
        form.title = "New Project";
        form.subtitle = "";
        form.submitText = "Create";
        form.show();
    }

    function openEdit(project) {
        editing = project;
        form.reset();
        form.nameValue = project.name || "";
        form.descriptionValue = project.description || "";
        form.statusValue = project.status || "active";
        form.dateValue = project.dueOn || "";
        form.title = "Edit Project";
        form.subtitle = project.name || "";
        form.submitText = "Save changes";
        form.show();
    }

    function submitForm() {
        if (form.nameValue.trim() === "") {
            form.nameError = "A project needs a name.";
            return;
        }
        var payload = {
            description: form.descriptionValue,
            status: form.statusValue,
        };
        if (form.dateValue !== "") payload.date = form.dateValue;

        if (root.editing) {
            payload.project = root.editing.id;
            payload.name = form.nameValue.trim();
            Commands.runAction("UPDATE_PROJECT", payload);
        } else {
            payload.name = form.nameValue.trim();
            Commands.runAction("CREATE_PROJECT", payload);
        }
        form.hide();
    }

    function toggleArchive(project) {
        Commands.runAction("UPDATE_PROJECT", {
            project: project.id,
            status: project.status === "archived" ? "active" : "archived",
        });
    }

    function askDelete(project) {
        root.editing = project;
        confirm.ask(
            project.name,
            "The project will be removed permanently. Its tasks are kept, but "
            + "they'll no longer belong to a project. Archiving keeps everything."
        );
    }

    overlays: [
        FormDialog {
            id: form

            property string nameValue: ""
            property string descriptionValue: ""
            property string statusValue: "active"
            property string dateValue: ""
            property string nameError: ""

            function reset() {
                nameValue = ""; descriptionValue = "";
                statusValue = "active"; dateValue = "";
                nameError = ""; errorText = "";
            }

            onSubmitted: root.submitForm()
            onCancelled: form.hide()

            FormField {
                label: "Name"
                required: true
                placeholder: "e.g. Infrastructure Migration"
                text: form.nameValue
                error: form.nameError
                onTextChanged: { form.nameValue = text; form.nameError = ""; }
                onAccepted: root.submitForm()
            }

            FormTextArea {
                label: "Description"
                placeholder: "What is this project for?"
                minimumLines: 3
                text: form.descriptionValue
                onTextChanged: form.descriptionValue = text
            }

            FormSelect {
                label: "Status"
                options: [
                    { value: "active",    label: "Active" },
                    { value: "on_hold",   label: "On Hold" },
                    { value: "completed", label: "Completed" },
                    { value: "archived",  label: "Archived" },
                ]
                value: form.statusValue
                onValueChosen: function (v) { form.statusValue = v; }
            }

            FormDateField {
                label: "Due date"
                value: form.dateValue
                onValueChanged: form.dateValue = value
            }
        },

        ConfirmDialog {
            id: confirm
            title: "Delete project?"
            confirmText: "Delete project"

            onConfirmed: {
                if (root.editing)
                    Commands.runAction("DELETE_PROJECT", { project: root.editing.id }, true);
                confirm.close();
                root.editing = null;
            }
            onCancelled: { confirm.close(); root.editing = null; }
        }
    ]
}
