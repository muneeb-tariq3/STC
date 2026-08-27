import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * Assistant Usage & Commands.
 *
 * What the assistant can be asked to do, what it costs, and where it is in
 * the pipeline right now. Three sections, in the order someone actually needs
 * them: is it working, what can I say, how do I say it well.
 *
 * Two things about this page are load-bearing rather than cosmetic.
 *
 *   The list is not written here. It comes from `Commands.catalogue()`, which
 *   is derived from the same vocabulary the validator enforces and is checked
 *   against the real resolver by the test suite. A page that advertises
 *   commands the application does not have is worse than no page at all, and
 *   the only way to keep that honest is to stop QML from being the place the
 *   list lives.
 *
 *   "Test" calls `Commands.submit` — the same entry point as the command bar,
 *   the palette and the microphone. There is no second execution path, so a
 *   destructive example still raises the ordinary confirmation dialog and a
 *   model-routed one still waits for the model. Anything else would be a
 *   privileged path, and the whole command architecture exists to not have
 *   one.
 *
 * Every colour, radius, space and type size below is a `Theme.*` token, and
 * every control is an existing component. Nothing here introduces a style.
 */
PageScaffold {
    id: root

    title: "Support & Commands"
    subtitle: "What the assistant understands, and what it costs to run. Everything on this page happens on this machine."

    // --- catalogue -----------------------------------------------------------
    property var commands: []
    property var categories: []
    property string filter: "all"
    property string query: ""

    // --- status --------------------------------------------------------------
    property var ai: ({})
    property var voice: ({})
    property var resources: ({})

    // --- test state ----------------------------------------------------------
    property int testRequest: 0
    property string testText: ""
    property var testResult: null
    property bool testBusy: false

    readonly property bool modelInstalled: ai.installed === true
    readonly property bool modelEnabled: ai.enabled === true
    readonly property bool modelLoaded: ai.state === "ready"

    property var capabilities: []
    property var surfaces: []
    property bool showAllCapabilities: false

    Component.onCompleted: {
        commands = Commands.catalogue();
        categories = Commands.commandCategories();
        refreshStatus();
    }

    function refreshStatus() {
        ai = App.aiStatus();
        // Both come from `vocabulary.SPECS`, the same table the dispatcher
        // verifies its coverage against. Nothing on this page is a second
        // hand-maintained list of what STC can do.
        capabilities = Commands.capabilities();
        surfaces = Commands.surfaces();
        voice = App.voiceStatus();
        resources = App.resourceStatus();
    }

    Connections {
        target: App
        function onAiStatusChanged(status) { root.ai = status; }
        function onVoiceStatusChanged(status) { root.voice = status; }
        // The mode changing is the moment the memory picture is worth
        // re-reading; polling on a timer would be the wrong trade on a machine
        // this page exists to be careful with.
        function onResourceModeChanged() { root.resources = App.resourceStatus(); }
        function onSettingsChanged() { root.refreshStatus(); }
    }

    Connections {
        target: Commands

        // `resultReady` is a broadcast, so the request token is what stops
        // this page rendering a result belonging to a voice command.
        function onResultReady(result) {
            if (result.requestId === root.testRequest && root.testRequest !== 0) {
                root.testResult = result;
                root.testBusy = false;
            }
        }
    }

    // Filtering is a plain pass over 25 rows on every keystroke. A model with
    // a proxy filter would be the right answer at a thousand; at this size it
    // would be more machinery than work.
    readonly property var visibleCommands: {
        var needle = query.trim().toLowerCase();
        var out = [];
        for (var i = 0; i < commands.length; ++i) {
            var c = commands[i];
            if (filter !== "all" && c.category !== filter)
                continue;
            if (needle !== "") {
                var haystack = (c.text + " " + c.hint + " " + c.action).toLowerCase();
                if (haystack.indexOf(needle) < 0)
                    continue;
            }
            out.push(c);
        }
        return out;
    }

    // ======================================================================
    // Assistant status
    // ======================================================================
    Card {
        Layout.fillWidth: true
        title: "Assistant status"
        subtitle: "The local model and the speech pipeline, as they are right now."
        iconName: "memory"

        // A Flow, so the tiles wrap at the 1024px minimum width instead of
        // pushing the page sideways. `Layout.preferredWidth: 0` is what makes
        // the wrap happen: a Flow reports its *unwrapped* total as its
        // implicit width, and a layout that believed it would grow the whole
        // page past the window. `Layout.maximumWidth` is the part that keeps
        // that true after a *later* resize too -- see the comment on Card's
        // own header in Stc/Components/Card.qml for why preferredWidth/
        // minimumWidth alone are not enough here.
        Flow {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            Layout.preferredHeight: implicitHeight
            spacing: Theme.space.md

            // 200 is StatCard's own implicit width, and it is the widest that
            // still fits three tiles across the card at the 1024px minimum
            // window. At the default width they sit four across.
            StatCard {
                width: 200
                label: "Understanding"
                // What the user can act on is whether the machine can think
                // about a sentence at all -- not which model does it, how
                // many parameters it has, or how it was quantised. Those are
                // in the log for whoever needs them.
                value: root.modelInstalled ? "On device" : "Rules only"
                caption: root.modelInstalled
                         ? (root.modelLoaded ? "ready" : "loaded when needed")
                         : "built-in phrasings"
                iconName: "neurology"
                iconColor: root.modelInstalled ? Theme.successText : Theme.textSubtle
            }

            StatCard {
                width: 200
                label: "Context"
                value: "" + (root.ai.maxContextTokens || 1024)
                caption: root.modelLoaded
                         ? "tokens · loaded at " + root.ai.contextTokens
                         : "tokens · hard limit, never exceeded"
                iconName: "straighten"
                iconColor: Theme.textMuted
            }

            StatCard {
                width: 200
                label: "Memory"
                value: root.resources.processRamMb !== undefined
                       ? Math.round(root.resources.processRamMb) + " MB"
                       : "—"
                caption: root.modelLoaded
                         ? "Model resident. ~" + root.ai.estimatedRamMb + " MB when loaded."
                         : "Model released. ~" + (root.ai.estimatedRamMb || 0)
                           + " MB when it loads."
                iconName: "database"
                iconColor: Theme.textMuted
            }

            StatCard {
                width: 200
                label: "Pipeline"
                value: root._stageLabel(root.voice.pipeline)
                caption: root._stageCaption(root.voice.pipeline)
                iconName: "graphic_eq"
                iconColor: root.voice.pipeline && root.voice.pipeline !== "idle"
                           ? Theme.successText : Theme.textSubtle
            }
        }

        // The three workloads, and whether each is holding memory. The whole
        // point of the sequence is that these are rarely on together, so
        // showing them side by side is showing the design working.
        //
        // A Flow, not a RowLayout: three badges plus a button do not fit one
        // row under ~620px, and a RowLayout can only clip or overflow, never
        // wrap. `Layout.maximumWidth` re-clamps this on every later resize --
        // see the comment on Card's header in Stc/Components/Card.qml.
        Flow {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            Layout.preferredHeight: implicitHeight
            spacing: Theme.space.sm

            StcText {
                text: "Stages"
                variant: "label-md"
                muted: true
            }

            Badge {
                label: "VAD · " + (root.voice.state === "listening" ? "running" : "idle")
                tone: root.voice.state === "listening" ? "success" : "neutral"
            }
            Badge {
                label: "STT · " + (root.voice.sttLoaded === true ? "loaded" : "released")
                tone: root.voice.sttLoaded === true ? "info" : "neutral"
            }
            Badge {
                label: "LLM · " + root._modelStateLabel()
                tone: root.modelLoaded ? "info"
                    : root.ai.state === "failed" ? "danger"
                    : "neutral"
            }

            StcButton {
                text: "Settings"
                variant: "ghost"
                compact: true
                onClicked: Nav.navigate("settings")
            }
        }

        StcText {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            text: root.modelInstalled && root.modelEnabled
                  ? "Speech detection releases the microphone and the speech model before the "
                    + "language model loads, so the two never hold memory at the same time. "
                    + "Most commands are matched by rule and never load anything."
                  : root.modelInstalled
                    ? "The local model is installed but switched off, so only the rule-matched "
                      + "commands below are understood."
                    : "No local model is installed. Every command marked “By rule” below still "
                      + "works — those never needed one."
            variant: "label-md"
            subtle: true
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }
    }

    // ======================================================================
    // Commands
    // ======================================================================
    RowLayout {
        Layout.fillWidth: true
        spacing: Theme.space.md

        SegmentedControl {
            Layout.fillWidth: true
            Layout.maximumWidth: 560
            options: root.categories
            value: root.filter
            onSelected: function (v) { root.filter = v; }
        }

        Item { Layout.fillWidth: true }

        StcTextField {
            objectName: "commandSearch"
            Layout.preferredWidth: 240
            Layout.minimumWidth: 160
            placeholderText: "Search commands…"
            iconName: "search"
            text: root.query
            onTextChanged: root.query = text
        }
    }

    // --- the result of a tap-to-test ----------------------------------------
    Surface {
        Layout.fillWidth: true
        visible: root.testBusy || root.testResult !== null
        elevation: 0
        radius: Theme.radius.base
        color: root._tintFor(root.testResult)
        borderColor: Theme.borderSubtle
        implicitHeight: testBody.implicitHeight + Theme.space.md * 2

        RowLayout {
            id: testBody
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            anchors.margins: Theme.space.md
            spacing: Theme.space.sm

            LoadingState {
                implicitWidth: 40
                visible: root.testBusy
                running: root.testBusy
            }

            Icon {
                name: root._iconFor(root.testResult)
                visible: !root.testBusy
                size: 20
                color: root._colourFor(root.testResult)
            }

            StcText {
                Layout.fillWidth: true
                objectName: "testResultMessage"
                text: root.testBusy
                      ? "Running “" + root.testText + "”…"
                      : (root.testResult ? (root.testResult.message || "Done.") : "")
                variant: "body-sm"
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }

            Badge {
                label: root._routeLabel(root.testResult)
                tone: root._routeTone(root.testResult)
                visible: label !== "" && !root.testBusy
            }

            StcButton {
                text: "Clear"
                variant: "ghost"
                compact: true
                visible: !root.testBusy
                onClicked: { root.testResult = null; root.testRequest = 0; }
            }
        }
    }

    // --- the list ------------------------------------------------------------
    Surface {
        Layout.fillWidth: true
        elevation: 1
        implicitHeight: Math.max(240, list.contentHeight + Theme.space.sm * 2)

        ListView {
            id: list
            objectName: "commandList"
            anchors.fill: parent
            anchors.margins: Theme.space.sm
            model: root.visibleCommands
            interactive: false
            spacing: 2

            delegate: Rectangle {
                id: row
                required property var modelData

                width: ListView.view.width
                height: rowBody.implicitHeight + Theme.space.md * 2
                radius: Theme.radius.sm
                color: rowHover.hovered ? Theme.surfaceHover : "transparent"
                antialiasing: true

                Behavior on color {
                    ColorAnimation { duration: Theme.durationFast; easing.type: Theme.easing }
                }

                HoverHandler { id: rowHover }

                RowLayout {
                    id: rowBody
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.leftMargin: Theme.space.md
                    anchors.rightMargin: Theme.space.md
                    spacing: Theme.space.md

                    ColumnLayout {
                        Layout.fillWidth: true
                        // Without this the column asks for the width its
                        // longest line wants, and the buttons on the right are
                        // pushed off the page — the same failure mode as a
                        // Flow in a layout, and just as invisible until you
                        // render at the minimum window size.
                        Layout.preferredWidth: 0
                        spacing: 2

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: Theme.space.sm

                            StcText {
                                // Fills, so the badges sit in an aligned
                                // column down the list and a long example
                                // elides instead of pushing the buttons off
                                // the page.
                                //
                                // The tempting alternative — capping this at
                                // `implicitWidth` so the badge hugs the phrase
                                // the way ResourceRow does — does not work
                                // here and is worth recording. An elided Text
                                // reports the width of the *elided* string as
                                // its implicit width, so the cap feeds back
                                // into itself: narrower width, smaller
                                // implicit width, narrower cap. It settles
                                // around 185px and truncates every example on
                                // the page. ResourceRow gets away with the
                                // pattern because a resource name is short.
                                Layout.fillWidth: true
                                Layout.preferredWidth: 0
                                text: "“" + row.modelData.text + "”"
                                variant: "body-sm"
                                font.weight: Font.Medium
                                elide: Text.ElideRight
                            }

                            Badge {
                                label: row.modelData.byRule ? "By rule" : "Local model"
                                tone: row.modelData.byRule ? "success" : "info"
                            }

                            Badge {
                                label: "Confirms"
                                tone: "warning"
                                visible: row.modelData.confirms === true
                            }
                        }

                        StcText {
                            Layout.fillWidth: true
                            text: row.modelData.hint
                            variant: "label-md"
                            subtle: true
                            wrapMode: Text.WordWrap
                            elide: Text.ElideNone
                        }
                    }

                    StcText {
                        text: row.modelData.action.toLowerCase().replace(/_/g, " ")
                        variant: "label-md"
                        muted: true
                        Layout.preferredWidth: 130
                        elide: Text.ElideRight
                        visible: row.width > 720
                    }

                    StcButton {
                        text: "Test"
                        iconName: "play_arrow"
                        variant: "secondary"
                        compact: true
                        enabled: !root.testBusy
                        onClicked: root.test(row.modelData.text)
                    }

                    StcButton {
                        text: root.copiedText === row.modelData.text ? "Copied" : "Copy"
                        iconName: root.copiedText === row.modelData.text ? "check" : "content_copy"
                        variant: "ghost"
                        compact: true
                        onClicked: root.copy(row.modelData.text)
                    }
                }
            }
        }

        EmptyState {
            anchors.centerIn: parent
            visible: root.visibleCommands.length === 0
            iconName: "search_off"
            title: "No commands match"
            description: "Try a different word, or clear the category filter."
        }
    }

    // ======================================================================
    // What each surface can do
    // ======================================================================
    Card {
        Layout.fillWidth: true
        title: "Assistant and Titan"
        subtitle: "Two ways in. The same actions, the same checks."
        iconName: "compare_arrows"

        Repeater {
            model: root.surfaces

            Surface {
                id: surfaceRow
                required property var modelData

                Layout.fillWidth: true
                elevation: 0
                radius: Theme.radius.base
                color: Theme.surfaceLow
                borderColor: Theme.borderSubtle
                implicitHeight: surfaceBody.implicitHeight + Theme.space.md * 2

                ColumnLayout {
                    id: surfaceBody
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.margins: Theme.space.md
                    spacing: Theme.space.xs

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: Theme.space.sm

                        Icon {
                            name: surfaceRow.modelData.icon
                            size: 18
                            color: Theme.primary
                        }

                        StcText {
                            text: surfaceRow.modelData.name
                            variant: "body-sm"
                            font.weight: Font.Medium
                        }
                    }

                    StcText {
                        Layout.fillWidth: true
                        text: surfaceRow.modelData.summary
                        variant: "label-md"
                        muted: true
                        wrapMode: Text.WordWrap
                        elide: Text.ElideNone
                    }

                    Repeater {
                        model: surfaceRow.modelData.points

                        StcText {
                            required property string modelData
                            Layout.fillWidth: true
                            text: "· " + modelData
                            variant: "label-md"
                            subtle: true
                            wrapMode: Text.WordWrap
                            elide: Text.ElideNone
                        }
                    }
                }
            }
        }
    }

    // ======================================================================
    // Every action, with its real arguments
    // ======================================================================
    Card {
        Layout.fillWidth: true
        title: "Every supported action"
        subtitle: root.capabilities.length + " actions, generated from the command "
                  + "registry — not a list maintained by hand."
        iconName: "checklist"

        Repeater {
            // Ten is enough to show the shape without turning the page into a
            // reference manual; the rest are one click away.
            model: root.showAllCapabilities
                   ? root.capabilities
                   : root.capabilities.slice(0, 10)

            RowLayout {
                id: capRow
                required property var modelData

                Layout.fillWidth: true
                spacing: Theme.space.sm

                StcText {
                    Layout.preferredWidth: 190
                    Layout.minimumWidth: 120
                    text: capRow.modelData.label
                    variant: "label-md"
                    font.weight: Font.Medium
                    elide: Text.ElideRight
                }

                StcText {
                    Layout.fillWidth: true
                    // "!" marks required and "?" optional, the same notation
                    // the interpreter's own catalogue uses.
                    text: {
                        var parts = [];
                        if (capRow.modelData.required.length > 0)
                            parts.push("needs " + capRow.modelData.required.join(", "));
                        if (capRow.modelData.optional.length > 0)
                            parts.push("optional " + capRow.modelData.optional.join(", "));
                        return parts.length > 0 ? parts.join(" · ") : "no arguments";
                    }
                    variant: "label-md"
                    subtle: true
                    wrapMode: Text.WordWrap
                    elide: Text.ElideNone
                }

                Badge {
                    label: "asks first"
                    tone: "warning"
                    visible: capRow.modelData.confirms === true
                }

                Badge {
                    label: "button only"
                    tone: "neutral"
                    visible: capRow.modelData.byRequest === false
                }
            }
        }

        StcButton {
            text: root.showAllCapabilities
                  ? "Show fewer"
                  : "Show all " + root.capabilities.length
            variant: "ghost"
            compact: true
            visible: root.capabilities.length > 10
            onClicked: root.showAllCapabilities = !root.showAllCapabilities
        }
    }

    // ======================================================================
    // Pro tips
    // ======================================================================
    Card {
        Layout.fillWidth: true
        title: "Pro tips"
        subtitle: "How to get a fast, correct answer."
        iconName: "bolt"

        Repeater {
            model: [
                "Short and direct beats conversational. “add task call the supplier tomorrow” "
                + "is matched by rule in under a millisecond; a sentence describing the same "
                + "thing has to wake the model.",
                "Name the record you mean. “finish task send the invoice” finds one task; "
                + "“finish that thing” finds nothing and says so.",
                "Missing information is asked for, never invented. If a command comes back "
                + "with a question, add the missing part and press Enter again.",
                "The Assistant remembers nothing between commands, so there is no "
                + "benefit to setting the scene first. Titan does keep the last "
                + "few turns, which is why follow-ups work there and not here.",
                "Prefer a supported command to a description of one. The list above is the "
                + "whole vocabulary — anything outside it is answered honestly rather than "
                + "guessed at.",
                "Deleting always asks first, and a spoken “yes” only ever answers a question "
                + "STC actually asked."
            ]

            RowLayout {
                id: tipRow
                required property string modelData

                Layout.fillWidth: true
                spacing: Theme.space.sm

                Icon {
                    name: "check_circle"
                    size: 16
                    color: Theme.successText
                    Layout.alignment: Qt.AlignTop
                    Layout.topMargin: 2
                }

                StcText {
                    Layout.fillWidth: true
                    text: tipRow.modelData
                    variant: "label-md"
                    subtle: true
                    wrapMode: Text.WordWrap
                    elide: Text.ElideNone
                }
            }
        }
    }

    // ======================================================================
    // Actions
    // ======================================================================

    property string copiedText: ""

    Timer {
        id: copyReset
        interval: 1600
        onTriggered: root.copiedText = ""
    }

    function test(text) {
        if (testBusy)
            return;
        testText = text;
        testResult = null;
        testBusy = true;
        // The ordinary pipeline. Not a rehearsal of it, and not a second one.
        testRequest = Commands.submit(text);
        if (testRequest === 0)
            testBusy = false;
    }

    function copy(text) {
        // Qt owns the clipboard buffer; nothing is retained on this side, and
        // the confirmation is a property change rather than a new object.
        if (App.copyToClipboard(text)) {
            copiedText = text;
            copyReset.restart();
        }
    }

    // --- presentation ---------------------------------------------------------

    function _stageLabel(stage) {
        switch (stage) {
        case "listening":    return "Listening";
        case "transcribing": return "Transcribing";
        case "processing":   return "Processing";
        case "responding":   return "Responding";
        default:             return "Idle";
        }
    }

    function _stageCaption(stage) {
        switch (stage) {
        case "listening":    return "Detecting speech. Nothing else is loaded.";
        case "transcribing": return "Speech engine is running.";
        case "processing":   return "Audio released; the command is running.";
        case "responding":   return "Speaking the reply.";
        default:             return "Nothing running.";
        }
    }

    function _modelStateLabel() {
        switch (ai.state) {
        case "ready":       return "loaded";
        case "loading":     return "loading";
        case "failed":      return "failed";
        case "unavailable": return "not installed";
        default:            return "released";
        }
    }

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
