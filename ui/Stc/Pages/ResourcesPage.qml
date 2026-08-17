import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * Resources — Phase 7.
 *
 * The registry of folders, files, sites and applications STC is allowed to
 * open. This page is a security surface as much as a convenience: every row
 * here is a standing permission, which is why the target path is shown in full
 * and why the copy says so plainly.
 *
 * Opening goes through the command pipeline like everything else. Files,
 * folders and applications are opened *by name* so the handler re-resolves them
 * against this same table; a website is opened by its address, because
 * OPEN_URL has no allow-list to resolve against.
 */
PageScaffold {
    id: root

    title: "Resources"
    subtitle: "Folders, files, sites and apps STC can open."

    property var resources: []
    property string filter: "all"
    property string query: ""
    property var editing: null

    function refresh() { resources = Data.resources(); }

    Component.onCompleted: refresh()

    Connections {
        target: Data
        function onResourcesChanged() { root.refresh(); }
    }

    function _count(kind) {
        var n = 0;
        for (var i = 0; i < resources.length; ++i)
            if (resources[i].kind === kind) n++;
        return n;
    }

    /* Pinned first, then by name — a pin is a statement about what matters. */
    readonly property var visibleResources: {
        var needle = query.trim().toLowerCase();
        var out = [];
        for (var i = 0; i < resources.length; ++i) {
            var r = resources[i];
            if (filter !== "all" && r.kind !== filter) continue;
            if (needle !== "") {
                var haystack = ((r.name || "") + " " + (r.target || "")
                                + " " + (r.description || "")).toLowerCase();
                if (haystack.indexOf(needle) < 0) continue;
            }
            out.push(r);
        }
        out.sort(function (a, b) {
            if ((a.pinned === true) !== (b.pinned === true))
                return a.pinned === true ? -1 : 1;
            return (a.name || "").localeCompare(b.name || "");
        });
        return out;
    }

    actions: [
        StcButton {
            text: "Add Resource"
            iconName: "add"
            variant: "primary"
            onClicked: root.openCreate()
        }
    ]

    // --- filters -------------------------------------------------------------
    RowLayout {
        Layout.fillWidth: true
        spacing: Theme.space.md

        SegmentedControl {
            options: [
                { value: "all",         label: "All",    count: root.resources.length },
                { value: "folder",      label: "Folders", count: root._count("folder") },
                { value: "file",        label: "Files",   count: root._count("file") },
                { value: "url",         label: "Sites",   count: root._count("url") },
                { value: "application", label: "Apps",    count: root._count("application") },
            ]
            value: root.filter
            onSelected: function (v) { root.filter = v; }
        }

        Item { Layout.fillWidth: true }

        StcTextField {
            Layout.preferredWidth: 240
            placeholderText: "Filter resources…"
            iconName: "search"
            text: root.query
            onTextChanged: root.query = text
        }
    }

    // --- list ----------------------------------------------------------------
    Surface {
        Layout.fillWidth: true
        elevation: 1
        implicitHeight: Math.max(220, list.contentHeight + Theme.space.sm * 2)

        ListView {
            id: list
            anchors.fill: parent
            anchors.margins: Theme.space.sm
            model: root.visibleResources
            interactive: false
            spacing: 2

            add: Transition {
                NumberAnimation {
                    properties: "opacity"; from: 0; to: 1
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

            delegate: ResourceRow {
                width: list.width
                resource: modelData
                onOpenRequested: root.open(modelData)
                onEditRequested: root.openEdit(modelData)
                onDeleteRequested: root.askDelete(modelData)
                onPinRequested: root.togglePin(modelData)
            }
        }

        EmptyState {
            anchors.centerIn: parent
            width: parent.width
            visible: root.visibleResources.length === 0
            iconName: "link"
            title: root.resources.length === 0 ? "No resources yet" : "Nothing matches"
            description: root.resources.length === 0
                         ? "Register a folder, file, site or app and STC can open it "
                           + "by name — including by voice."
                         : ""
            actionText: root.resources.length === 0 ? "Add Resource" : ""
            onActionTriggered: root.openCreate()
        }
    }

    StcText {
        Layout.fillWidth: true
        text: "STC will only open what is registered here. Nothing else on this "
              + "machine is reachable by a typed or spoken command."
        variant: "label-md"
        subtle: true
        wrapMode: Text.WordWrap
        elide: Text.ElideNone
    }

    // ======================================================================
    // Actions
    // ======================================================================

    function open(resource) {
        switch (resource.kind) {
        case "folder":      Commands.runAction("OPEN_FOLDER", { target: resource.name }); break;
        case "file":        Commands.runAction("OPEN_FILE", { target: resource.name }); break;
        case "application": Commands.runAction("OPEN_APPLICATION", { target: resource.name }); break;
        // A website is opened by address: OPEN_URL resolves nothing, so the
        // name would be sent to the browser verbatim.
        case "url":         Commands.runAction("OPEN_URL", { target: resource.target }); break;
        default:            Nav.navigate("notes");
        }
    }

    function togglePin(resource) {
        Commands.runAction("UPDATE_RESOURCE", {
            resource: resource.id,
            pinned: resource.pinned !== true,
        });
    }

    function openCreate() {
        editing = null;
        form.reset();
        form.title = "Add Resource";
        form.subtitle = "";
        form.submitText = "Add";
        form.show();
    }

    function openEdit(resource) {
        editing = resource;
        form.reset();
        form.nameValue = resource.name || "";
        form.kindValue = resource.kind || "folder";
        form.targetValue = resource.target || "";
        form.descriptionValue = resource.description || "";
        form.title = "Edit Resource";
        form.subtitle = resource.name || "";
        form.submitText = "Save changes";
        form.show();
    }

    function submitForm() {
        if (form.nameValue.trim() === "") {
            form.nameError = "A resource needs a name.";
            return;
        }
        if (form.targetValue.trim() === "") {
            form.targetError = "Where should this point?";
            return;
        }

        var payload = {
            name: form.nameValue.trim(),
            kind: form.kindValue,
            target: form.targetValue.trim(),
            description: form.descriptionValue,
        };

        if (root.editing) {
            payload.resource = root.editing.id;
            Commands.runAction("UPDATE_RESOURCE", payload);
        } else {
            Commands.runAction("CREATE_RESOURCE", payload);
        }
        form.hide();
    }

    function askDelete(resource) {
        root.editing = resource;
        confirm.ask(
            resource.name,
            "STC will forget this shortcut. The folder, file or site itself is "
            + "left exactly as it is."
        );
    }

    overlays: [
        FormDialog {
            id: form

            property string nameValue: ""
            property string kindValue: "folder"
            property string targetValue: ""
            property string descriptionValue: ""
            property string nameError: ""
            property string targetError: ""

            function reset() {
                nameValue = ""; kindValue = "folder"; targetValue = "";
                descriptionValue = ""; nameError = ""; targetError = "";
                errorText = "";
            }

            onSubmitted: root.submitForm()
            onCancelled: form.hide()

            FormField {
                label: "Name"
                required: true
                placeholder: "What you'll call it — “design folder”"
                hint: "This is the name you'll say or type to open it."
                text: form.nameValue
                error: form.nameError
                onTextChanged: { form.nameValue = text; form.nameError = ""; }
                onAccepted: root.submitForm()
            }

            FormSelect {
                label: "Kind"
                options: [
                    { value: "folder",      label: "Folder" },
                    { value: "file",        label: "File" },
                    { value: "url",         label: "Website" },
                    { value: "application", label: "Application" },
                ]
                value: form.kindValue
                onValueChosen: function (v) { form.kindValue = v; }
            }

            FormField {
                label: "Target"
                required: true
                placeholder: form.kindValue === "url"
                             ? "https://example.com"
                             : "C:\\Users\\you\\Documents\\Design"
                hint: form.kindValue === "url"
                      ? "http and https addresses only."
                      : "The full path. Network paths and system folders are refused."
                text: form.targetValue
                error: form.targetError
                onTextChanged: { form.targetValue = text; form.targetError = ""; }
            }

            FormTextArea {
                label: "Description"
                placeholder: "What is this for?"
                minimumLines: 2
                text: form.descriptionValue
                onTextChanged: form.descriptionValue = text
            }
        },

        ConfirmDialog {
            id: confirm
            title: "Remove resource?"
            confirmText: "Remove"

            onConfirmed: {
                if (root.editing)
                    Commands.runAction("DELETE_RESOURCE", { resource: root.editing.id }, true);
                confirm.close();
                root.editing = null;
            }
            onCancelled: { confirm.close(); root.editing = null; }
        }
    ]
}
