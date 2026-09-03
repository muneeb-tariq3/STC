import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * The voice overlay.
 *
 * NO VOICE UI WAS SUPPLIED IN design/. This is extrapolated, and the anchor is
 * chosen rather than invented: the Projects Hub and Operations Center markup
 * both contain a docked, pill-shaped, backdrop-blurred floating bar pinned to
 * bottom-centre —
 *
 *     class="docked fixed bottom-4 left-1/2 -translate-x-1/2 w-fit rounded-full
 *            px-lg bg-surface/90 backdrop-blur-md border border-outline-variant/30
 *            shadow-2xl"
 *
 * — so STC's listening surface reuses that exact component language: pill
 * radius, translucent surface, hairline border, level-3 shadow, bottom-centred.
 *
 * Why a docked bar rather than a modal: dictation happens *while looking at a
 * page*. A scrim would hide the very content the user is talking about, and
 * "delete the budget task" is far safer to confirm when you can still see the
 * list behind the prompt.
 *
 * States, in order of precedence:
 *
 *   confirming  a destructive command is waiting — "yes" or "cancel"
 *   working     the pipeline is running (the model may be loading)
 *   heard       a final transcript, being acted on
 *   listening   live, showing the partial transcript
 *   idle        hidden
 */
Item {
    id: root

    property bool listening: false
    property bool busy: false
    property string partialText: ""
    property string confirmQuestion: ""

    signal stopRequested()
    signal confirmRequested()
    signal cancelRequested()

    readonly property bool confirming: confirmQuestion !== ""
    readonly property bool active: listening || busy || confirming

    implicitHeight: 56
    implicitWidth: pill.implicitWidth

    visible: opacity > 0
    opacity: active ? 1 : 0
    Behavior on opacity {
        NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
    }

    // BUG-6: the keyboard confirm/cancel handlers below need focus to fire.
    // A spoken confirmation replaces a modal, so it is safe to take focus here
    // and hand it back when the prompt clears.
    onConfirmingChanged: {
        if (confirming)
            forceActiveFocus();
        else
            focus = false;
    }

    // Rises into place, matching the toast's motion.
    transform: Translate {
        y: root.active ? 0 : 12
        Behavior on y {
            NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }
    }

    Surface {
        id: pill
        anchors.centerIn: parent
        elevation: 3
        radius: Theme.radius.pill
        borderColor: Theme.border

        implicitWidth: content.implicitWidth + Theme.space.lg * 2
        implicitHeight: 56

        RowLayout {
            id: content
            anchors.fill: parent
            anchors.leftMargin: Theme.space.lg
            anchors.rightMargin: Theme.space.sm
            spacing: Theme.space.md

            // --- state glyph ----------------------------------------------
            Item {
                Layout.preferredWidth: 32
                Layout.preferredHeight: 32

                // A halo that breathes while listening. One animation, on one
                // small item — the cheapest way to signal "live".
                Rectangle {
                    anchors.centerIn: parent
                    width: 32; height: 32; radius: 16
                    color: root.confirming ? Theme.warningFill : Theme.primarySoft
                    visible: !Theme.reducedMotion

                    SequentialAnimation on scale {
                        running: root.listening && !root.confirming && !Theme.reducedMotion
                        loops: Animation.Infinite
                        NumberAnimation { to: 1.18; duration: 900; easing.type: Easing.InOutQuad }
                        NumberAnimation { to: 1.0;  duration: 900; easing.type: Easing.InOutQuad }
                    }
                }

                Icon {
                    anchors.centerIn: parent
                    name: root.confirming ? "help" : (root.busy ? "more_horiz" : "mic")
                    size: 20
                    color: root.confirming ? Theme.warningText : Theme.primary
                }
            }

            // --- transcript / prompt ---------------------------------------
            ColumnLayout {
                Layout.fillWidth: true
                Layout.maximumWidth: 520
                spacing: 0

                StcText {
                    Layout.fillWidth: true
                    text: root.confirming ? "Confirm"
                        : root.busy ? "Working…"
                        : "Listening…"
                    variant: "label-md"
                    color: root.confirming ? Theme.warningText : Theme.primary
                    font.letterSpacing: 0.6
                }

                // The live partial transcript. Muted while provisional, because
                // the recogniser will revise it — showing it as settled text
                // makes every correction look like a bug.
                StcText {
                    Layout.fillWidth: true
                    text: root.confirming ? root.confirmQuestion
                        : (root.partialText !== "" ? root.partialText : "Say a command")
                    variant: "body-sm"
                    muted: !root.confirming && root.partialText === ""
                    elide: Text.ElideLeft
                }
            }

            // --- actions ----------------------------------------------------
            RowLayout {
                spacing: Theme.space.xs
                visible: root.confirming

                StcButton {
                    text: "Cancel"
                    variant: "secondary"
                    compact: true
                    onClicked: root.cancelRequested()
                }
                StcButton {
                    text: "Confirm"
                    variant: "danger"
                    compact: true
                    onClicked: root.confirmRequested()
                }
            }

            IconButton {
                visible: !root.confirming
                iconName: "close"
                tooltip: "Stop listening"
                onClicked: root.stopRequested()
            }
        }
    }

    // Spoken confirmation is the primary path; these are the keyboard
    // equivalents so the flow is never voice-only.
    Keys.onReturnPressed: if (root.confirming) root.confirmRequested()
    Keys.onEscapePressed: if (root.confirming) root.cancelRequested()

    Accessible.role: Accessible.Dialog
    Accessible.name: root.confirming ? root.confirmQuestion
                   : (root.listening ? "Listening. " + root.partialText : "")
}
