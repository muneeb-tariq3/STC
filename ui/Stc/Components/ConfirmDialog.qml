import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Stc.Theme

/*
 * The destructive-action confirmation.
 *
 * Deliberately small and deliberately blunt: it names the thing being deleted,
 * says the change can't be undone, and puts the danger action on the right.
 * There is no "don't ask again" — the confirmation *is* the safety mechanism
 * that `RiskLevel.DESTRUCTIVE` relies on.
 */
Item {
    id: root

    // Stable handle for UI tests probing the reparented overlay.
    objectName: "stcConfirmDialog"

    property string title: "Are you sure?"
    property string message: ""
    property string subject: ""
    property string confirmText: "Delete"
    property string cancelText: "Cancel"

    property bool _open: false
    readonly property bool open: _open

    signal confirmed()
    signal cancelled()

    function ask(subjectText, messageText) {
        subject = subjectText || "";
        message = messageText || "";
        _open = true;
    }
    function close() { _open = false; }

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
    z: 320

    Behavior on opacity {
        NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
    }

    Rectangle {
        anchors.fill: parent
        color: Theme.overlayScrim
        MouseArea {
            anchors.fill: parent
            onClicked: root.cancelled()
        }
    }

    Surface {
        elevation: 3
        radius: Theme.radius.md
        borderColor: Theme.border
        width: Math.min(440, root.width - Theme.space.xl * 2)
        implicitHeight: column.implicitHeight + Theme.space.lg * 2
        anchors.centerIn: parent

        scale: root._open ? 1.0 : 0.97
        Behavior on scale {
            NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }

        ColumnLayout {
            id: column
            anchors.fill: parent
            anchors.margins: Theme.space.lg
            spacing: Theme.space.md

            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.space.md

                Rectangle {
                    width: 40; height: 40; radius: 20
                    color: Theme.dangerFill
                    Icon {
                        anchors.centerIn: parent
                        name: "delete"
                        size: 20
                        color: Theme.dangerText
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2

                    StcText {
                        Layout.fillWidth: true
                        text: root.title
                        variant: "headline-md"
                        font.weight: Font.DemiBold
                    }
                    StcText {
                        Layout.fillWidth: true
                        text: root.subject
                        variant: "body-sm"
                        muted: true
                        visible: root.subject !== ""
                    }
                }
            }

            StcText {
                Layout.fillWidth: true
                text: root.message !== "" ? root.message : "This can't be undone."
                variant: "body-sm"
                muted: true
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: Theme.space.xs
                spacing: Theme.space.sm

                Item { Layout.fillWidth: true }

                StcButton {
                    text: root.cancelText
                    variant: "secondary"
                    onClicked: root.cancelled()
                }
                StcButton {
                    text: root.confirmText
                    variant: "danger"
                    onClicked: root.confirmed()
                }
            }
        }
    }

    Keys.onEscapePressed: root.cancelled()

    Accessible.role: Accessible.Dialog
    Accessible.name: root.title + " " + root.subject
}
