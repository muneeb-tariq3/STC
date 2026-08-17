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
 *             abstains) Qwen3-4B -> structured intent -> validator -> service.
 *             It is not a chatbot. There is no free-form reply, because there
 *             is no path from the model to anything except an `Intent`
 *             dataclass the validator then has to approve.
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

    Component.onCompleted: {
        ai = App.aiStatus();
        webEngine = App.setting("system.search_engine") || "duckduckgo";
        askField.forceActiveFocus();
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
                    spacing: Theme.space.sm

                    Icon {
                        name: root._iconFor(root.askResult)
                        size: 20
                        color: root._colourFor(root.askResult)
                    }

                    StcText {
                        Layout.fillWidth: true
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
            visible: root.askResult === null && !root.askBusy
            spacing: Theme.space.sm

            StcText {
                Layout.fillWidth: true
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
                Layout.preferredWidth: 0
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
            spacing: Theme.space.sm

            Icon {
                name: root.modelUsable ? "memory" : "bolt"
                size: 16
                color: Theme.textSubtle
            }

            StcText {
                Layout.fillWidth: true
                text: root.modelUsable
                      ? "Common phrasings are matched by rule in well under a millisecond. "
                        + "Anything else goes to " + (root.ai.displayName || "the local model")
                        + ", which runs entirely on this machine — "
                        + (root.modelLoaded ? "loaded now." : "loaded on first need.")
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

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.md

            StcText {
                text: "Engine"
                variant: "label-md"
                muted: true
            }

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

        Surface {
            Layout.fillWidth: true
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

    function ask() {
        var text = askText.trim();
        if (text === "" || askBusy)
            return;
        askResult = null;
        askBusy = true;
        // The full pipeline: rules first, the model only if they abstain.
        askRequest = Commands.submit(text);
        if (askRequest === 0)
            askBusy = false;
    }

    function clearAsk() {
        askText = "";
        askField.text = "";
        askResult = null;
        askRequest = 0;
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
        webRequest = Commands.runAction("WEB_SEARCH", {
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
        case "model":         return ai.displayName || "Local model";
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
