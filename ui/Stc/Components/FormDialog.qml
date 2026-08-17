import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Stc.Theme

/*
 * The modal shell every create/edit form uses.
 *
 * Follows the design's Layer-3 treatment, which the Universal Search screen
 * establishes: a scrim over the app, a centred panel with a 16px radius and the
 * deep floating shadow.
 *
 * Motion is the design's own restraint — a 150ms fade with a small rise and a
 * 0.97→1 scale. No spring, no bounce. Under reduced motion every duration
 * becomes 0 and the dialog simply appears.
 *
 * The shell owns *presentation and lifecycle* only. It knows nothing about the
 * entity being edited: pages supply the fields and handle `submitted`.
 */
Item {
    id: root

    // Stable handle for UI tests probing the reparented overlay.
    objectName: "stcFormDialog"

    property string title: ""
    property string subtitle: ""
    property string submitText: "Save"
    property string cancelText: "Cancel"
    property bool submitEnabled: true
    property bool busy: false
    property string errorText: ""

    /* Fields go here; laid out in a ColumnLayout. */
    default property alias content: fieldColumn.data

    readonly property bool open: _open
    property bool _open: false

    signal submitted()
    signal cancelled()
    signal openedChanged(bool isOpen)

    anchors.fill: parent

    // Modality is window-wide, not page-wide: the supplied design's modal
    // treatment dims the whole application, and a scrim that leaves the
    // sidebar lit reads as an unfinished overlay rather than a dialog.
    // Reparenting to the window overlay also puts this above the header and
    // the sidebar without any z-index arithmetic.
    Component.onCompleted: {
        if (typeof Overlay !== "undefined" && Overlay.overlay)
            parent = Overlay.overlay;
    }
    visible: opacity > 0
    enabled: _open
    opacity: _open ? 1 : 0
    z: 300

    Behavior on opacity {
        NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
    }

    function show() {
        errorText = "";
        _open = true;
        openedChanged(true);
        // Focus lands on the first field so the form is usable from the
        // keyboard the moment it appears.
        Qt.callLater(function () {
            if (fieldColumn.children.length > 0 && fieldColumn.children[0].focusField)
                fieldColumn.children[0].focusField();
        });
    }

    function hide() {
        _open = false;
        openedChanged(false);
    }

    // --- scrim ------------------------------------------------------------
    Rectangle {
        anchors.fill: parent
        color: Theme.overlayScrim

        MouseArea {
            anchors.fill: parent
            // Clicking away cancels rather than saves: a half-filled form
            // dismissed by accident must not write anything.
            onClicked: root.cancelled()
        }
    }

    // --- panel ------------------------------------------------------------
    Surface {
        id: panel
        elevation: 3
        radius: Theme.radius.lg
        borderColor: Theme.border

        width: Math.min(560, root.width - Theme.space.xl * 2)
        implicitHeight: layout.implicitHeight
        height: Math.min(implicitHeight, root.height - Theme.space.xl * 2)
        anchors.centerIn: parent

        scale: root._open ? 1.0 : 0.97
        Behavior on scale {
            NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }
        transform: Translate {
            y: root._open ? 0 : 8
            Behavior on y {
                NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
            }
        }

        ColumnLayout {
            id: layout
            anchors.fill: parent
            spacing: 0

            // --- header ---
            ColumnLayout {
                Layout.fillWidth: true
                Layout.margins: Theme.space.lg
                Layout.bottomMargin: Theme.space.md
                spacing: 2

                StcText {
                    Layout.fillWidth: true
                    text: root.title
                    variant: "headline-md"
                    font.weight: Font.DemiBold
                }
                StcText {
                    Layout.fillWidth: true
                    text: root.subtitle
                    variant: "body-sm"
                    muted: true
                    visible: root.subtitle !== ""
                    wrapMode: Text.WordWrap
                    elide: Text.ElideNone
                }
            }

            Divider { Layout.fillWidth: true }

            // --- fields ---
            Flickable {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredHeight: fieldColumn.implicitHeight + Theme.space.lg * 2
                contentHeight: fieldColumn.implicitHeight + Theme.space.lg * 2
                clip: true
                boundsBehavior: Flickable.StopAtBounds

                ColumnLayout {
                    id: fieldColumn
                    width: parent.width - Theme.space.lg * 2
                    x: Theme.space.lg
                    y: Theme.space.lg
                    spacing: Theme.space.md
                }
            }

            // --- error ---
            Rectangle {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.space.lg
                Layout.rightMargin: Theme.space.lg
                Layout.bottomMargin: Theme.space.sm
                implicitHeight: errorRow.implicitHeight + Theme.space.sm * 2
                radius: Theme.radius.base
                color: Theme.dangerFill
                visible: root.errorText !== ""

                RowLayout {
                    id: errorRow
                    anchors.fill: parent
                    anchors.margins: Theme.space.sm
                    spacing: Theme.space.sm

                    Icon { name: "error"; size: 18; color: Theme.dangerText }
                    StcText {
                        Layout.fillWidth: true
                        text: root.errorText
                        variant: "body-sm"
                        color: Theme.dangerText
                        wrapMode: Text.WordWrap
                        elide: Text.ElideNone
                    }
                }
            }

            Divider { Layout.fillWidth: true }

            // --- actions ---
            RowLayout {
                Layout.fillWidth: true
                Layout.margins: Theme.space.lg
                spacing: Theme.space.sm

                Item { Layout.fillWidth: true }

                StcButton {
                    text: root.cancelText
                    variant: "secondary"
                    onClicked: root.cancelled()
                }
                StcButton {
                    text: root.busy ? "Saving…" : root.submitText
                    variant: "primary"
                    enabled: root.submitEnabled && !root.busy
                    onClicked: root.submitted()
                }
            }
        }
    }

    Keys.onEscapePressed: root.cancelled()

    Accessible.role: Accessible.Dialog
    Accessible.name: root.title
}
