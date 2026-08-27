import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * Notes — Phase 8.
 *
 * A card grid, pinned notes first. Notes are the one place in STC where the
 * user's own words are the content, so the editor is deliberately plain: a
 * title, a large body, and nothing that reformats what they typed.
 *
 * A note created without a title takes its first line as a heading — that rule
 * lives in `NoteService`, not here, so a note captured by voice is titled the
 * same way as one typed into this form.
 */
PageScaffold {
    id: root

    title: "Notes"
    subtitle: "Quick captures and longer thinking."

    property var notes: []
    property string query: ""
    property var editing: null

    readonly property int columns: width > 1100 ? 3 : (width > 720 ? 2 : 1)
    readonly property int pinnedCount: {
        var n = 0;
        for (var i = 0; i < notes.length; ++i)
            if (notes[i].pinned === true) n++;
        return n;
    }

    function refresh() { notes = Data.notes(); }

    Component.onCompleted: refresh()

    Connections {
        target: Data
        function onNotesChanged() { root.refresh(); }
    }

    readonly property var visibleNotes: {
        var needle = query.trim().toLowerCase();
        var out = [];
        for (var i = 0; i < notes.length; ++i) {
            var note = notes[i];
            if (needle !== "") {
                var haystack = ((note.title || "") + " " + (note.body || "")).toLowerCase();
                if (haystack.indexOf(needle) < 0) continue;
            }
            out.push(note);
        }
        // Pinned first; within each group the repository's newest-first order
        // is preserved, so a fresh capture is always near the top.
        out.sort(function (a, b) {
            if ((a.pinned === true) !== (b.pinned === true))
                return a.pinned === true ? -1 : 1;
            return 0;
        });
        return out;
    }

    actions: [
        StcButton {
            text: "New Note"
            iconName: "add"
            variant: "primary"
            onClicked: root.openCreate()
        }
    ]

    // --- filter --------------------------------------------------------------
    // The 320px search field alone is most of a 360px window, so the counts
    // wrap onto their own row instead of the RowLayout pushing them past the
    // window edge.
    Flow {
        Layout.fillWidth: true
        Layout.preferredWidth: 0
        Layout.minimumWidth: 0
        Layout.maximumWidth: parent.width
        Layout.preferredHeight: implicitHeight
        spacing: Theme.space.md

        StcTextField {
            width: Math.min(320, parent.width)
            placeholderText: "Search notes…"
            iconName: "search"
            text: root.query
            onTextChanged: root.query = text
        }

        Badge {
            visible: root.pinnedCount > 0
            label: root.pinnedCount + " pinned"
            tone: "info"
        }

        StcText {
            text: root.visibleNotes.length + " note"
                  + (root.visibleNotes.length === 1 ? "" : "s")
            variant: "body-sm"
            muted: true
        }
    }

    // --- grid ----------------------------------------------------------------
    GridLayout {
        Layout.fillWidth: true
        Layout.preferredWidth: 0
        Layout.minimumWidth: 0
        Layout.maximumWidth: parent.width
        columns: root.columns
        columnSpacing: Theme.space.md
        rowSpacing: Theme.space.md

        Repeater {
            model: root.visibleNotes

            NoteCard {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignTop
                note: modelData

                opacity: 0
                SequentialAnimation on opacity {
                    PauseAnimation {
                        duration: Theme.reducedMotion ? 0 : Math.min(index * 35, 280)
                    }
                    NumberAnimation {
                        to: 1
                        duration: Theme.durationSlow
                        easing.type: Theme.easing
                    }
                }

                onOpened: root.openEdit(modelData)
                onPinRequested: root.togglePin(modelData)
                onDeleteRequested: root.askDelete(modelData)
            }
        }
    }

    EmptyState {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space.xxl
        visible: root.visibleNotes.length === 0
        iconName: "edit_note"
        title: root.notes.length === 0 ? "Nothing written down yet" : "Nothing matches"
        description: root.notes.length === 0
                     ? "Capture a thought. You can also say “note that…” at any time."
                     : ""
        actionText: root.notes.length === 0 ? "New Note" : ""
        onActionTriggered: root.openCreate()
    }

    // ======================================================================
    // Create / edit
    // ======================================================================

    function openCreate() {
        editing = null;
        form.reset();
        form.title = "New Note";
        form.subtitle = "";
        form.submitText = "Save";
        form.show();
    }

    function openEdit(note) {
        editing = note;
        form.reset();
        form.titleValue = note.title || "";
        form.bodyValue = note.body || "";
        form.title = "Edit Note";
        form.subtitle = (note.updatedAt || "").substring(0, 16);
        form.submitText = "Save changes";
        form.show();
    }

    function submitForm() {
        if (form.bodyValue.trim() === "") {
            form.bodyError = "A note needs some text.";
            return;
        }

        if (root.editing) {
            Commands.runAction("UPDATE_NOTE", {
                note: root.editing.id,
                // An emptied title falls back to the note's own first line,
                // the same rule the service applies on create.
                title: form.titleValue.trim() !== ""
                       ? form.titleValue.trim()
                       : form.bodyValue.trim().split("\n")[0].substring(0, 80),
                body: form.bodyValue,
            });
        } else {
            var payload = { body: form.bodyValue };
            if (form.titleValue.trim() !== "") payload.title = form.titleValue.trim();
            Commands.runAction("CREATE_NOTE", payload);
        }
        form.hide();
    }

    function togglePin(note) {
        Commands.runAction("UPDATE_NOTE", {
            note: note.id,
            pinned: note.pinned !== true,
        });
    }

    function askDelete(note) {
        root.editing = note;
        confirm.ask(note.title || "Untitled note", "This note will be removed permanently.");
    }

    overlays: [
        FormDialog {
            id: form

            property string titleValue: ""
            property string bodyValue: ""
            property string bodyError: ""

            function reset() {
                titleValue = ""; bodyValue = ""; bodyError = ""; errorText = "";
            }

            onSubmitted: root.submitForm()
            onCancelled: form.hide()

            FormField {
                label: "Title"
                placeholder: "Optional — the first line is used if you leave this blank"
                text: form.titleValue
                onTextChanged: form.titleValue = text
            }

            FormTextArea {
                label: "Note"
                placeholder: "Write it down before it's gone."
                minimumLines: 10
                text: form.bodyValue
                error: form.bodyError
                onTextChanged: { form.bodyValue = text; form.bodyError = ""; }
            }
        },

        ConfirmDialog {
            id: confirm
            title: "Delete note?"
            confirmText: "Delete note"

            onConfirmed: {
                if (root.editing)
                    Commands.runAction("DELETE_NOTE", { note: root.editing.id }, true);
                confirm.close();
                root.editing = null;
            }
            onCancelled: { confirm.close(); root.editing = null; }
        }
    ]
}
