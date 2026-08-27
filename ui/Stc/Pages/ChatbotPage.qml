import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * Titan — the conversational assistant.
 *
 * The file and the route are still called `chatbot`; the product name is
 * Titan. Keeping the id stable is deliberate — it is written into the
 * lifecycle log, the job channel and the saved start-page preference.
 *
 * This page is the Assistant's opposite number and shares no code with it on
 * purpose. The Assistant submits text to the action pipeline and shows what
 * was *done*; this one submits text to a conversational model and shows what
 * was *said*. Everything here goes through the `Chat` bridge, which has no
 * route to the dispatcher — so there is nothing on this page that could run a
 * command even by mistake.
 *
 * Titan carries out actions as well as answering questions. What it
 * does *not* do is guess: a request the local layers resolved confidently runs
 * straight away, and anything short of that becomes a question with a Yes
 * button. Destructive actions always ask, however confident the reading.
 *
 * The badge on each answer says where it came from — a database lookup, the
 * rules, an action, or the model. That is not decoration: "most turns never
 * reach the model" is the claim this page's design rests on, and the badge is
 * how a user can watch it hold.
 *
 * **This page is disposable and the conversation is not.** The transcript
 * lives in the chat service at application level, and an answer still being
 * generated is an application-level background job. Navigating away destroys
 * this item; `restore()` rebuilds the view from both when it comes back.
 *
 * No model is named anywhere here, and none is loaded by arriving. The first
 * message is what loads one.
 */
PageScaffold {
    id: root

    title: "Titan"
    subtitle: "Ask Titan anything, talk a plan through, or just say what you want done."

    // --- conversation state --------------------------------------------------
    property string draft: ""
    property int request: 0
    property bool busy: false
    property var pendingHandoff: null
    property var ai: ({})
    property string lastSource: ""
    property var lastPreview: null
    property var personaOptions: []

    readonly property bool usable: ai.installed === true && ai.enabled === true
    readonly property bool loaded: ai.state === "ready"
    readonly property string persona: ai.persona || "fast"

    // Titan Fast is switched to Titan Ultra for a question, not left there --
    // switching back is one click precisely so trying Ultra never feels like
    // a one-way door.
    actions: [
        SegmentedControl {
            id: personaSwitch
            objectName: "personaSwitch"
            Layout.preferredWidth: 240
            Layout.minimumWidth: 200
            enabled: !root.busy
            options: root.personaOptions
            value: root.persona
            onSelected: function (value) { Chat.setPersona(value); }
        }
    ]

    // Chosen to show the spread: the first two are answered from the database
    // with no model at all, the third is an action, the fourth needs thinking.
    readonly property var starters: [
        "What should I work on next?",
        "What tasks are still pending?",
        "Add a task to call the supplier tomorrow at 5",
        "How should I break a big project into tasks?"
    ]

    ListModel { id: transcript; objectName: "transcript" }

    Component.onCompleted: {
        personaOptions = Chat.personas().map(function (p) {
            return { "value": p.id, "label": p.label };
        });
        ai = Chat.status();
        restore();
        messageField.forceActiveFocus();
    }

    /* Rebuild from the application-level state this page does not own. */
    function restore() {
        transcript.clear();
        var past = Chat.history();
        for (var i = 0; i < past.length; ++i) {
            transcript.append({
                "role": "user", "body": past[i].user, "note": "", "badge": ""
            });
            transcript.append({
                "role": "assistant", "body": past[i].assistant, "note": "", "badge": ""
            });
        }

        var job = Chat.jobState();
        if (job.exists && job.busy === true) {
            // An answer is still being generated for a message sent before
            // this item existed. Show the question and the spinner, not an
            // empty page.
            root.request = job.requestId || 0;
            root.busy = true;
            if (job.text && !root._lastUserMessageIs(job.text))
                transcript.append({
                    "role": "user", "body": job.text, "note": "", "badge": ""
                });
        }
    }

    function _lastUserMessageIs(text) {
        for (var i = transcript.count - 1; i >= 0; --i) {
            if (transcript.get(i).role === "user")
                return transcript.get(i).body === text;
        }
        return false;
    }

    /* Split a message on fenced code blocks: [{type, content} | {type, language, content}]. */
    function _messageSegments(text) {
        var segments = [];
        var pattern = /```([a-zA-Z0-9_+#-]*)\n?([\s\S]*?)```/g;
        var lastIndex = 0;
        var match;
        while ((match = pattern.exec(text)) !== null) {
            if (match.index > lastIndex)
                segments.push({ "type": "text", "content": text.slice(lastIndex, match.index) });
            segments.push({
                "type": "code",
                "language": match[1] || "",
                "content": match[2].replace(/\n$/, "")
            });
            lastIndex = pattern.lastIndex;
        }
        if (lastIndex < text.length)
            segments.push({ "type": "text", "content": text.slice(lastIndex) });
        if (segments.length === 0)
            segments.push({ "type": "text", "content": text });
        return segments;
    }

    Connections {
        target: Chat

        function onReplyReady(reply) {
            if (reply.requestId !== root.request || root.request === 0)
                return;
            root.busy = false;
            root.lastSource = reply.source || "";
            transcript.append({
                "role": "assistant",
                "body": reply.text,
                "note": root._noteFor(reply),
                "badge": root._badgeFor(reply)
            });
            // A hand-off is only pending while the answer is a question. An
            // action that already ran leaves nothing to confirm.
            root.pendingHandoff = (reply.handoff && reply.source !== "action")
                                  || (reply.handoff && reply.result === null)
                                  ? reply.handoff : null;
        }

        function onStatusChanged(status) { root.ai = status; }
        function onHistoryCleared() { transcript.clear(); root.pendingHandoff = null; }
    }

    // ======================================================================
    // Transcript
    // ======================================================================
    Card {
        Layout.fillWidth: true
        title: "Conversation"
        // Was "nothing here changes your data", which stopped being true when
        // Titan gained the ability to act. A reassurance that is no longer
        // accurate is worse than none.
        subtitle: "Nothing is sent anywhere. Anything that can't be undone is confirmed first."
        iconName: "forum"

        ColumnLayout {
            Layout.fillWidth: true
            spacing: Theme.space.md
            visible: transcript.count > 0

            Repeater {
                model: transcript

                Surface {
                    id: bubble
                    required property string role
                    required property string body
                    required property string note
                    required property string badge

                    Layout.fillWidth: true
                    Layout.leftMargin: role === "user" ? Theme.space.xxl : 0
                    Layout.rightMargin: role === "user" ? 0 : Theme.space.xxl
                    elevation: 0
                    radius: Theme.radius.base
                    color: role === "user" ? Theme.primarySoft : Theme.surfaceLow
                    borderColor: Theme.borderSubtle
                    implicitHeight: bubbleBody.implicitHeight + Theme.space.md * 2

                    ColumnLayout {
                        id: bubbleBody
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.margins: Theme.space.md
                        spacing: Theme.space.xs

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: Theme.space.sm

                            StcText {
                                Layout.fillWidth: true
                                text: bubble.role === "user" ? "You" : "Titan"
                                variant: "label-md"
                                subtle: true
                            }

                            Badge {
                                label: bubble.badge
                                visible: bubble.badge !== ""
                                tone: bubble.badge === "Thought about it"
                                      ? "info" : "neutral"
                            }
                        }

                        // A reply is prose, or prose with fenced code in it --
                        // never a mix STC would have to guess at, since the
                        // fence syntax is unambiguous. Each segment renders as
                        // plain text or as a `CodeBlock` (header, Copy button,
                        // monospace body, "For reference only." footer) in the
                        // order it appeared.
                        Repeater {
                            model: root._messageSegments(bubble.body)

                            ColumnLayout {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 0
                                Layout.minimumWidth: 0
                                spacing: 0

                                StcText {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 0
                                    Layout.minimumWidth: 0
                                    objectName: bubble.role === "user"
                                                ? "chatUserMessage" : "chatAssistantMessage"
                                    text: modelData.type === "text" ? modelData.content : ""
                                    variant: "body-sm"
                                    wrapMode: Text.WordWrap
                                    elide: Text.ElideNone
                                    visible: modelData.type === "text" && text.trim() !== ""
                                }

                                CodeBlock {
                                    Layout.fillWidth: true
                                    Layout.topMargin: Theme.space.xs
                                    Layout.bottomMargin: Theme.space.xs
                                    visible: modelData.type === "code"
                                    code: modelData.type === "code" ? modelData.content : ""
                                    language: modelData.type === "code" ? modelData.language : ""
                                    instruction: modelData.type === "code"
                                                 ? "For reference only." : ""
                                }
                            }
                        }

                        StcText {
                            Layout.fillWidth: true
                            text: bubble.note
                            variant: "label-md"
                            subtle: true
                            visible: bubble.note !== ""
                            wrapMode: Text.WordWrap
                            elide: Text.ElideNone
                        }
                    }
                }
            }
        }

        // --- thinking --------------------------------------------------------
        RowLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            visible: root.busy
            spacing: Theme.space.md

            LoadingState {
                implicitWidth: 60
                message: "Thinking…"
                running: root.busy
            }

            StcText {
                Layout.fillWidth: true
                Layout.preferredWidth: 0
                Layout.minimumWidth: 0
                // The same honesty the Assistant page shows about its own
                // cost. A first answer on this class of CPU is a minute or
                // more, and an unexplained dot reads as a hang.
                text: root.usable && !root.loaded
                      ? "Getting ready. The first answer after that takes a minute or two "
                        + "on this machine; later ones are much quicker."
                      : "Working…"
                variant: "label-md"
                subtle: true
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }
        }

        // --- hand-off --------------------------------------------------------
        Surface {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            objectName: "handoffPanel"
            visible: root.pendingHandoff !== null && !root.busy
            elevation: 0
            radius: Theme.radius.base
            color: Theme.warningFill
            borderColor: Theme.borderSubtle
            implicitHeight: handoffBody.implicitHeight + Theme.space.md * 2

            // Icon, message and three buttons need ~520px together, more
            // than this fits once the window drops toward 320px, so it
            // wraps instead of overflowing the panel.
            Flow {
                id: handoffBody
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: Theme.space.md
                spacing: Theme.space.sm

                Icon {
                    name: "bolt"
                    size: 20
                    color: Theme.warningText
                }

                StcText {
                    width: Math.min(implicitWidth, handoffBody.width)
                    text: root.pendingHandoff
                          ? "Waiting on you: " + root._readable(root.pendingHandoff.action)
                          : ""
                    variant: "body-sm"
                    wrapMode: Text.WordWrap
                    elide: Text.ElideNone
                }

                StcButton {
                    objectName: "confirmButton"
                    text: "Yes, do it"
                    iconName: "check"
                    variant: "primary"
                    compact: true
                    enabled: !root.busy
                    onClicked: root.confirmPending()
                }

                StcButton {
                    objectName: "handoffButton"
                    text: "Open in Assistant"
                    variant: "secondary"
                    compact: true
                    onClicked: root.handOff()
                }

                StcButton {
                    text: "No"
                    variant: "ghost"
                    compact: true
                    onClicked: root.pendingHandoff = null
                }
            }
        }

        // --- empty ------------------------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            visible: transcript.count === 0 && !root.busy
            spacing: Theme.space.sm

            EmptyState {
                Layout.fillWidth: true
                iconName: "forum"
                title: "Nothing said yet"
                description: "Ask a question, talk a plan through, or just say what you "
                             + "want done. Anything that can't be undone is confirmed first."
            }

            StcText {
                Layout.fillWidth: true
                text: "Try one of these"
                variant: "label-md"
                muted: true
            }

            Flow {
                Layout.fillWidth: true
                // See AssistantPage: a Flow reports its unwrapped width as its
                // implicit width, which pushes the whole page wider than the
                // window unless the preferred width is pinned to zero.
                Layout.preferredWidth: 0
                Layout.preferredHeight: implicitHeight
                spacing: Theme.space.sm

                Repeater {
                    model: root.starters

                    Rectangle {
                        id: chip
                        required property string modelData

                        implicitWidth: chipText.implicitWidth + Theme.space.lg
                        implicitHeight: 30
                        radius: Theme.radius.pill
                        antialiasing: true
                        color: chipHover.hovered ? Theme.surfaceHover : Theme.surfaceLow
                        border.width: 1
                        border.color: Theme.borderSubtle

                        Behavior on color {
                            ColorAnimation {
                                duration: Theme.durationFast; easing.type: Theme.easing
                            }
                        }

                        HoverHandler { id: chipHover }

                        StcText {
                            id: chipText
                            anchors.centerIn: parent
                            text: chip.modelData
                            variant: "label-md"
                            muted: !chipHover.hovered
                        }

                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                root.draft = chip.modelData;
                                messageField.text = chip.modelData;
                                messageField.forceActiveFocus();
                            }
                        }

                        Accessible.role: Accessible.Button
                        Accessible.name: chip.modelData
                    }
                }
            }
        }
    }

    // ======================================================================
    // Composer
    // ======================================================================
    Card {
        Layout.fillWidth: true

        RowLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            spacing: Theme.space.sm

            StcTextField {
                id: messageField
                objectName: "chatField"
                Layout.fillWidth: true
                Layout.minimumWidth: 180
                placeholderText: "Ask anything, or talk through what you're planning…"
                iconName: "chat_bubble"
                text: root.draft
                onTextChanged: root.draft = text
                onAccepted: root.send()
            }

            StcButton {
                objectName: "chatSendButton"
                text: "Send"
                iconName: "send"
                variant: "primary"
                enabled: root.draft.trim() !== "" && !root.busy
                onClicked: root.send()
            }

            StcButton {
                objectName: "chatClearButton"
                text: "Clear"
                variant: "ghost"
                enabled: transcript.count > 0 && !root.busy
                onClicked: root.clearConversation()
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            spacing: Theme.space.sm

            Icon {
                name: root.usable ? "memory" : "bolt"
                size: 16
                color: Theme.textSubtle
            }

            StcText {
                Layout.fillWidth: true
                Layout.preferredWidth: 0
                Layout.minimumWidth: 0
                // Generic by design. Which model answers, and what it is
                // called, is not something a user should have to know or care
                // about — and naming it here is how a product acquires a
                // support queue about a filename.
                text: root.usable
                      ? "Commands and lookups are answered instantly on this machine. "
                        + "Only open-ended questions need thinking time"
                        + (root.loaded ? " — ready now." : ", and nothing loads until then.")
                      : root.ai.installed === true
                        ? "Open-ended questions are switched off, but commands and "
                          + "lookups still work. Turn conversation on under Settings."
                        : "Open-ended questions need a language file that isn't "
                          + "installed. Commands and lookups still work normally."
                variant: "label-md"
                subtle: true
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }

            StcButton {
                text: "Settings"
                variant: "ghost"
                compact: true
                visible: !root.usable
                onClicked: Nav.navigate("settings")
            }
        }
    }

    // ======================================================================
    // Actions
    // ======================================================================

    function send() {
        var text = draft.trim();
        if (text === "" || busy)
            return;
        transcript.append({ "role": "user", "body": text, "note": "", "badge": "" });
        pendingHandoff = null;
        busy = true;
        request = Chat.send(text);
        if (request === 0) {
            // Refused — an answer is already in flight. Take the message back
            // off the transcript rather than leaving one that was never sent.
            transcript.remove(transcript.count - 1);
            busy = false;
            return;
        }
        draft = "";
        messageField.text = "";
    }

    /* Say yes to the action Titan asked about.
     *
     * The action itself is held in the service, not here: a page that carried
     * a pending execution in a property would lose it on navigation, and a
     * rebuilt page would have a button that did nothing. */
    function confirmPending() {
        if (busy)
            return;
        busy = true;
        pendingHandoff = null;
        request = Chat.confirm();
        if (request === 0)
            busy = false;
    }

    function _readable(action) {
        return String(action || "").toLowerCase().replace(/_/g, " ");
    }

    /* Where the answer came from. Generic wording throughout — the badge says
     * how much work an answer cost, never which model produced it. */
    function _badgeFor(reply) {
        switch (reply.source) {
        case "retrieval": return "From your data";
        case "action":    return "Done";
        case "nlp":       return "Needs a yes";
        case "model":     return "Thought about it";
        default:          return "";
        }
    }

    function _noteFor(reply) {
        if (reply.truncated)
            return "Cut short — ask something narrower.";
        if (reply.corrections && reply.corrections.length > 0) {
            var change = reply.corrections[0];
            return "Read “" + change.from + "” as “" + change.to + "”.";
        }
        return "";
    }

    function clearConversation() {
        Chat.clear();
        pendingHandoff = null;
        draft = "";
        messageField.text = "";
        request = 0;
        messageField.forceActiveFocus();
    }

    /* Hand the request over. This navigates; it does not run anything.
     *
     * The Assistant receives the text through the navigation payload and puts
     * it in its own box, still unsent. The user presses Ask there — which is
     * the whole point of the separation. */
    function handOff() {
        if (!pendingHandoff)
            return;
        var text = pendingHandoff.text;
        pendingHandoff = null;
        Nav.navigate("assistant", { "text": text });
    }
}
