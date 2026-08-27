import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * Assistant — ask STC, or search the web.
 *
 * Two inputs that look similar and are deliberately not the same thing:
 *
 *   Ask STC   text -> normalizer -> deterministic resolver -> (only if that
 *             abstains) the local intent model -> structured intent ->
 *             validator -> service. It is not a chatbot: there is no free-form
 *             reply, because there is no path from the model to anything
 *             except an `Intent` dataclass the validator then has to approve.
 *             Conversation lives on its own page, with its own model, and the
 *             two are never both in memory on ordinary hardware.
 *
 *   Web       text -> WEB_SEARCH -> a URL -> the default browser. The model is
 *             never consulted; a search is not an instruction and paying ten
 *             seconds of inference to discover that would be absurd.
 *
 * The route badge on a result is not decoration. "Handled locally" is the
 * claim the deterministic-first design exists to make, and the user should be
 * able to watch it hold.
 *
 * Both panels correlate their answer by request id: `Commands.resultReady` is
 * a broadcast, and without the token this page would happily render a result
 * belonging to a voice command or to the other panel.
 *
 * **This page is disposable and the work it starts is not.** Asking goes
 * through `Commands.submitFor`, which registers the submission as an
 * application-level background job. Navigating away destroys this item — the
 * inference carries on, because it never belonged to the page in the first
 * place — and when the page is rebuilt it asks `Commands.jobState` what
 * happened while it was gone: still running, finished with this result, or
 * nothing to show. That is why there is a `restore()` here and no attempt
 * anywhere to keep the page alive.
 */
PageScaffold {
    id: root

    title: "Assistant"
    subtitle: "Ask in plain words, or send a search to your browser. Both run on this machine."

    // --- ask state -----------------------------------------------------------
    property string askText: ""
    property int askRequest: 0
    property var askResult: null
    property bool askBusy: false

    // --- web state -----------------------------------------------------------
    property string webText: ""
    property string webEngine: ""
    property int webRequest: 0
    property var webResult: null
    property bool webBusy: false

    property var ai: ({})

    readonly property bool modelUsable: ai.installed === true && ai.enabled === true
    readonly property bool modelLoaded: ai.state === "ready"

    // Examples chosen to show the split: the first three are matched by rule
    // and never reach the model; the last two need it.
    readonly property var examples: [
        "add task review the budget tomorrow",
        "create project Website Refresh",
        "show my tasks",
        "I need to remember to renew the office insurance next week",
        "put a client call in the calendar for Friday afternoon"
    ]

    // The channels this page owns. A channel holds at most one running job,
    // which is also what stops a second Ask being started while the first is
    // still running in the background.
    readonly property string askChannel: "assistant.ask"
    readonly property string webChannel: "assistant.web"

    Component.onCompleted: {
        ai = App.aiStatus();
        webEngine = App.setting("system.search_engine") || "duckduckgo";
        restore();
        askField.forceActiveFocus();
    }

    /* Rebuild the view from whatever the background jobs did while this page
     * did not exist. Called once, on creation: from here on the live
     * `resultReady` signal keeps it current. */
    function restore() {
        var ask = Commands.jobState(root.askChannel);
        if (ask.exists) {
            root.askRequest = ask.requestId || 0;
            root.askText = ask.text || "";
            askField.text = root.askText;
            root.askBusy = ask.busy === true;
            root.askResult = ask.busy ? null : (ask.result || null);
        }

        var web = Commands.jobState(root.webChannel);
        if (web.exists) {
            root.webRequest = web.requestId || 0;
            root.webBusy = web.busy === true;
            root.webResult = web.busy ? null : (web.result || null);
        }
    }

    Connections {
        target: App
        function onAiStatusChanged(status) { root.ai = status; }
        // The search engine is a setting; changing it in Settings must be
        // reflected here rather than at the next page load.
        function onSettingsChanged() {
            root.webEngine = App.setting("system.search_engine") || "duckduckgo";
        }
    }

    Connections {
        target: Commands

        function onResultReady(result) {
            if (result.requestId === root.askRequest && root.askRequest !== 0) {
                root.askResult = result;
                root.askBusy = false;
            } else if (result.requestId === root.webRequest && root.webRequest !== 0) {
                root.webResult = result;
                root.webBusy = false;
            }
        }
    }

    // ======================================================================
    // Ask STC
    // ======================================================================
    Card {
        Layout.fillWidth: true
        title: "Ask STC"
        subtitle: "Tasks, projects, notes, calendar entries and app control — in plain words."
        iconName: "auto_awesome"

        RowLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            spacing: Theme.space.sm

            StcTextField {
                id: askField
                objectName: "askField"
                Layout.fillWidth: true
                Layout.minimumWidth: 180
                placeholderText: "Add a task to call the supplier on Thursday…"
                iconName: "chat_bubble"
                text: root.askText
                onTextChanged: root.askText = text
                onAccepted: root.ask()
            }

            StcButton {
                objectName: "askButton"
                text: "Ask"
                iconName: "send"
                variant: "primary"
                enabled: root.askText.trim() !== "" && !root.askBusy
                onClicked: root.ask()
            }

            StcButton {
                objectName: "askClearButton"
                text: "Clear"
                variant: "ghost"
                enabled: root.askText !== "" || root.askResult !== null
                onClicked: root.clearAsk()
            }
        }

        // --- loading ---------------------------------------------------------
        RowLayout {
            Layout.fillWidth: true
            visible: root.askBusy
            spacing: Theme.space.md

            LoadingState {
                implicitWidth: 60
                message: "Thinking…"
                running: root.askBusy
            }

            StcText {
                Layout.fillWidth: true
                // Honest about the cost. The first answer after a load spends
                // most of two minutes evaluating the prompt on this class of
                // CPU, and a progress dot with no explanation reads as a hang.
                text: root.modelUsable && !root.modelLoaded
                      ? "No rule matched, so the local model is being loaded. "
                        + "The first answer after a load takes a minute or two; "
                        + "after that it's ten to fifteen seconds."
                      : "Working…"
                variant: "label-md"
                subtle: true
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }
        }

        // --- result ----------------------------------------------------------
        Surface {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            visible: root.askResult !== null && !root.askBusy
            elevation: 0
            radius: Theme.radius.base
            color: root._tintFor(root.askResult)
            borderColor: Theme.borderSubtle
            implicitHeight: askResultBody.implicitHeight + Theme.space.lg * 2

            ColumnLayout {
                id: askResultBody
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                anchors.margins: Theme.space.lg
                spacing: Theme.space.sm

                RowLayout {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 0
                    Layout.minimumWidth: 0
                    Layout.maximumWidth: parent.width
                    spacing: Theme.space.sm

                    Icon {
                        name: root._iconFor(root.askResult)
                        size: 20
                        color: root._colourFor(root.askResult)
                    }

                    StcText {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 0
                        Layout.minimumWidth: 0
                        objectName: "askResultMessage"
                        text: root.askResult ? (root.askResult.message || "Done.") : ""
                        variant: "body-sm"
                        font.weight: Font.Medium
                        wrapMode: Text.WordWrap
                        elide: Text.ElideNone
                    }

                    Badge {
                        label: root._routeLabel(root.askResult)
                        tone: root._routeTone(root.askResult)
                        visible: label !== ""
                    }
                }

                StcText {
                    Layout.fillWidth: true
                    text: root.askResult && root.askResult.intent
                          ? "Action: " + root.askResult.intent.toLowerCase().replace(/_/g, " ")
                          : ""
                    variant: "label-md"
                    subtle: true
                    visible: text !== ""
                }

                // NEEDS_INPUT is not an error: the command was understood and
                // is one answer short. Say which, and keep the text in the box
                // so the user completes it rather than retyping it.
                StcText {
                    Layout.fillWidth: true
                    text: root.askResult && root.askResult.missing
                          && root.askResult.missing.length > 0
                          ? "Add the " + root.askResult.missing.join(" and the ")
                            + ", then press Enter again."
                          : ""
                    variant: "label-md"
                    subtle: true
                    visible: text !== ""
                    wrapMode: Text.WordWrap
                    elide: Text.ElideNone
                }
            }
        }

        // --- empty ------------------------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            visible: root.askResult === null && !root.askBusy
            spacing: Theme.space.sm

            StcText {
                Layout.fillWidth: true
                Layout.preferredWidth: 0
                Layout.minimumWidth: 0
                text: "Try one of these"
                variant: "label-md"
                muted: true
            }

            Flow {
                Layout.fillWidth: true
                // A Flow reports the *unwrapped* total as its implicit width,
                // so a ColumnLayout adopts that as the width it wants and the
                // whole page grows to fit the chips on one line. Stating a
                // preferred width of zero makes `fillWidth` the only thing
                // deciding the width, which is what wrapping needs.
                // `maximumWidth` re-clamps this on a *later* resize too -- see
                // the comment on Card's header in Stc/Components/Card.qml.
                Layout.preferredWidth: 0
                Layout.minimumWidth: 0
                Layout.maximumWidth: parent.width
                Layout.preferredHeight: implicitHeight
                spacing: Theme.space.sm

                Repeater {
                    model: root.examples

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
                                root.askText = chip.modelData;
                                askField.text = chip.modelData;
                                askField.forceActiveFocus();
                            }
                        }

                        Accessible.role: Accessible.Button
                        Accessible.name: chip.modelData
                    }
                }
            }
        }

        // --- capability note ---------------------------------------------------
        RowLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            spacing: Theme.space.sm

            Icon {
                name: root.modelUsable ? "memory" : "bolt"
                size: 16
                color: Theme.textSubtle
            }

            StcText {
                Layout.fillWidth: true
                Layout.preferredWidth: 0
                Layout.minimumWidth: 0
                text: root.modelUsable
                      ? "Common phrasings are matched by rule in well under a millisecond. "
                        + "Anything else is worked out on this machine — "
                        + (root.modelLoaded ? "ready now." : "nothing is loaded until it's needed.")
                      : root.ai.installed === true
                        ? "The local model is installed but switched off, so only the built-in "
                          + "phrasings are understood. Turn it on under Settings."
                        : "No local model is installed, so only the built-in phrasings are "
                          + "understood. Everything below still works."
                variant: "label-md"
                subtle: true
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }

            StcButton {
                text: "Settings"
                variant: "ghost"
                compact: true
                visible: !root.modelUsable
                onClicked: Nav.navigate("settings")
            }
        }
    }

    // ======================================================================
    // Web search
    // ======================================================================
    Card {
        Layout.fillWidth: true
        title: "Search the web"
        subtitle: "Opens your default browser. The local model is not involved."
        iconName: "travel_explore"

        RowLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            spacing: Theme.space.sm

            StcTextField {
                id: webField
                objectName: "webField"
                Layout.fillWidth: true
                Layout.minimumWidth: 180
                placeholderText: "What do you want to look up?"
                iconName: "search"
                text: root.webText
                onTextChanged: root.webText = text
                onAccepted: root.searchWeb()
            }

            StcButton {
                objectName: "webButton"
                text: "Search"
                iconName: "open_in_new"
                variant: "primary"
                enabled: root.webText.trim() !== "" && !root.webBusy
                onClicked: root.searchWeb()
            }

            StcButton {
                objectName: "webClearButton"
                text: "Clear"
                variant: "ghost"
                enabled: root.webText !== "" || root.webResult !== null
                onClicked: root.clearWeb()
            }
        }

        // The label plus the control's 210px floor need ~280px, more than
        // this card has once the window drops toward 320px, so the label
        // moves above the control instead of the row overflowing the card.
        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            spacing: Theme.space.xs

            StcText {
                text: "Engine"
                variant: "label-md"
                muted: true
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.preferredWidth: 0
                Layout.minimumWidth: 0
                Layout.maximumWidth: parent.width
                spacing: Theme.space.md

                SegmentedControl {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 320
                    Layout.maximumWidth: 320
                    Layout.minimumWidth: 210
                    options: [
                        { value: "duckduckgo", label: "DuckDuckGo" },
                        { value: "google",     label: "Google" },
                        { value: "bing",       label: "Bing" }
                    ]
                    value: root.webEngine
                    onSelected: function (v) { root.webEngine = v; }
                }

                Item { Layout.fillWidth: true }

                LoadingState {
                    implicitWidth: 60
                    visible: root.webBusy
                    message: "Opening…"
                    running: root.webBusy
                }
            }
        }

        Surface {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            visible: root.webResult !== null && !root.webBusy
            elevation: 0
            radius: Theme.radius.base
            color: root._tintFor(root.webResult)
            borderColor: Theme.borderSubtle
            implicitHeight: webResultBody.implicitHeight + Theme.space.md * 2

            RowLayout {
                id: webResultBody
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                anchors.margins: Theme.space.md
                spacing: Theme.space.sm

                Icon {
                    name: root._iconFor(root.webResult)
                    size: 20
                    color: root._colourFor(root.webResult)
                }

                StcText {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 0
                    Layout.minimumWidth: 0
                    objectName: "webResultMessage"
                    text: root.webResult ? (root.webResult.message || "Opened.") : ""
                    variant: "body-sm"
                    wrapMode: Text.WordWrap
                    elide: Text.ElideNone
                }
            }
        }

        EmptyState {
            Layout.fillWidth: true
            visible: root.webResult === null && !root.webBusy && root.webText === ""
            iconName: "travel_explore"
            title: "Nothing searched yet"
            description: "Type a query and press Enter. STC builds the URL, encodes it, "
                         + "and hands it to your browser — nothing is sent anywhere else."
        }
    }

    // ======================================================================
    // Actions
    // ======================================================================

    /* Receive a sentence handed over from the Chatbot.
     *
     * It goes into the box and stops there, unsent. That is the entire point
     * of the hand-off: the Chatbot recognised an instruction and offered to
     * move it here, and the person still presses Ask. Nothing about arriving
     * on this page runs anything.
     */
    function applyPayload(payload) {
        if (!payload || !payload.text)
            return;
        askText = payload.text;
        askField.text = payload.text;
        askResult = null;
        askField.forceActiveFocus();
    }

    function ask() {
        var text = askText.trim();
        if (text === "" || askBusy)
            return;
        askResult = null;
        askBusy = true;
        // The full pipeline: rules first, the model only if they abstain.
        // `submitFor` rather than `submit` so the answer outlives this page.
        askRequest = Commands.submitFor(askChannel, text);
        if (askRequest === 0)
            askBusy = false;
    }

    function clearAsk() {
        askText = "";
        askField.text = "";
        askResult = null;
        askRequest = 0;
        // Forgets a *finished* job only; one still running is left alone, so
        // clearing the box can never lose track of work in flight.
        Commands.clearJob(askChannel);
        askField.forceActiveFocus();
    }

    function searchWeb() {
        var query = webText.trim();
        if (query === "" || webBusy)
            return;
        webResult = null;
        webBusy = true;
        // WEB_SEARCH directly, never `Commands.submit`: sending the raw text
        // through the interpreter would let a query that happens to read like
        // an instruction ("delete the budget task") become one.
        webRequest = Commands.runActionFor(webChannel, "WEB_SEARCH", {
            query: query,
            engine: webEngine
        });
        if (webRequest === 0)
            webBusy = false;
    }

    function clearWeb() {
        webText = "";
        webField.text = "";
        webResult = null;
        webRequest = 0;
        Commands.clearJob(webChannel);
        webField.forceActiveFocus();
    }

    // --- result presentation --------------------------------------------------

    function _iconFor(result) {
        if (!result)
            return "info";
        switch (result.status) {
        case "ok":          return "check_circle";
        case "needs_input": return "help";
        case "rejected":    return "block";
        default:            return "error";
        }
    }

    function _colourFor(result) {
        if (!result)
            return Theme.textMuted;
        switch (result.status) {
        case "ok":          return Theme.successText;
        case "needs_input": return Theme.textOnPrimarySoft;
        case "rejected":    return Theme.warningText;
        default:            return Theme.dangerText;
        }
    }

    function _tintFor(result) {
        if (!result)
            return Theme.surfaceLow;
        switch (result.status) {
        case "ok":          return Theme.successFill;
        case "needs_input": return Theme.primarySoft;
        case "rejected":    return Theme.warningFill;
        default:            return Theme.dangerFill;
        }
    }

    function _routeLabel(result) {
        if (!result || !result.data)
            return "";
        switch (result.data.source) {
        case "deterministic": return "Matched by rule";
        // Deliberately generic. What the user needs to know is whether a
        // rule answered or the machine had to think about it; which model did
        // the thinking is not a fact they can act on.
        case "model":         return "Worked out on this PC";
        case "ui":            return "Direct";
        default:              return "";
        }
    }

    function _routeTone(result) {
        if (!result || !result.data)
            return "neutral";
        return result.data.source === "model" ? "info" : "neutral";
    }
}
