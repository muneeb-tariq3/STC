import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * Research — the deep-research surface.
 *
 * The Search page answers a question; this page builds a case. Web mode reads
 * a handful of pages and ranks them; Deep mode asks five named sources plus
 * the open web, reads the pages worth reading, and groups what they say into
 * findings that carry every source supporting them. The page's job is to make
 * that work legible: a query, a live progress story, the findings up front,
 * the raw results beneath, and the source-transparency table at the bottom —
 * who was asked, and what they said.
 *
 * **This page is disposable and the research it starts is not.** A search runs
 * as an application-level background job on the same channel the Search page
 * uses, so navigating away destroys this item while the work carries on;
 * `restore()` asks `Research.jobState()` what happened while the page was
 * gone. There is no attempt anywhere to keep the page alive.
 *
 * No model is involved. Every result here was found, read and ranked by
 * deterministic local code, and every passage shown is text copied out of the
 * page it names — the same contract the Search page keeps, because it is the
 * same pipeline.
 */
PageScaffold {
    id: root

    title: "Research"
    subtitle: "Read five sources and the open web, and see what they agree on."

    // --- shared state --------------------------------------------------------
    property string query: ""
    property string mode: "deep"          // web | deep
    property int request: 0
    property var outcome: null
    property var progress: ({})
    property bool busy: false
    property string failure: ""

    readonly property bool webMode: mode === "web"
    readonly property bool deepMode: mode === "deep"

    readonly property var results: outcome && outcome.results ? outcome.results : []
    readonly property var findings: outcome && outcome.findings ? outcome.findings : []
    readonly property var sources: outcome && outcome.sources ? outcome.sources : []
    readonly property var stats: outcome && outcome.stats ? outcome.stats : ({})

    readonly property var failedSources: {
        var out = [];
        for (var i = 0; i < sources.length; ++i)
            if (!sources[i].ok)
                out.push(sources[i]);
        return out;
    }

    /* The stages a research run passes through, in order, for the progress
     * strip. A stage that has been reached is lit; the current one pulses. */
    readonly property var stageOrder: [
        { key: "starting",  label: "Plan" },
        { key: "searching", label: "Search" },
        { key: "source:",   label: "Sources" },
        { key: "collecting",label: "Collect" },
        { key: "extracting",label: "Extract" },
        { key: "ranking",   label: "Rank" },
        { key: "grouping",  label: "Group" }
    ]

    readonly property string _stage: progress && progress.stage ? progress.stage : ""

    function _stageIndex(stageKey) {
        if (stageKey === "searching")
            return 1;
        for (var i = 0; i < stageOrder.length; ++i) {
            if (stageKey === stageOrder[i].key
                    || stageKey.indexOf(stageOrder[i].key) === 0)
                return i;
        }
        return -1;
    }

    // ------------------------------------------------------------------------
    // Lifecycle
    // ------------------------------------------------------------------------
    Component.onCompleted: {
        restore();
        field.forceActiveFocus();
    }

    function restore() {
        var state = Research.jobState();
        if (!state || !state.exists)
            return;
        if (state.text)
            query = state.text;
        if (state.mode)
            mode = state.mode;
        field.text = query;
        busy = state.busy === true;
        if (state.progress)
            progress = state.progress;
        if (state.result) {
            outcome = state.result;
            failure = state.result.error || "";
            request = state.result.requestId || 0;
        }
    }

    Connections {
        target: Research

        function onProgressChanged(state) {
            root.progress = state || ({});
        }

        function onResultsReady(payload) {
            // `resultsReady` is a broadcast: a page rebuilt mid-search sees
            // the result of the search it did not start, which is exactly what
            // should happen. The token only ignores a *stale* answer after the
            // box was cleared.
            if (root.request !== 0 && payload.requestId
                    && payload.requestId < root.request)
                return;
            root.busy = false;
            root.outcome = payload;
            root.failure = payload.error || "";
            if (payload.query)
                root.query = payload.query;
        }

        function onBusyChanged(value) {
            root.busy = value;
        }

        function onSearchCleared() {
            root.outcome = null;
            root.failure = "";
        }
    }

    // ------------------------------------------------------------------------
    // Header actions
    // ------------------------------------------------------------------------
    actions: [
        IconButton {
            iconName: "refresh"
            tooltip: "Run again, ignoring anything cached"
            enabled: !root.busy && root.query.trim() !== ""
            onClicked: root.run(true)
        },
        IconButton {
            iconName: "delete_sweep"
            tooltip: "Clear this research"
            enabled: !root.busy
            onClicked: root.clearAll()
        }
    ]

    // ------------------------------------------------------------------------
    // Query composer
    // ------------------------------------------------------------------------
    Card {
        Layout.fillWidth: true
        title: root.deepMode ? "Deep research" : "Web research"
        subtitle: root.deepMode
                  ? "Reddit, Stack Overflow, GitHub, Wikipedia and Super User, plus the web — read, ranked and grouped by finding."
                  : "One provider, a few pages read and ranked on this machine. Fast."
        iconName: "travel_explore"

        RowLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            spacing: Theme.space.sm

            StcTextField {
                id: field
                objectName: "researchField"
                Layout.fillWidth: true
                Layout.minimumWidth: 110
                placeholderText: root.deepMode
                                 ? "What do you need to know thoroughly?"
                                 : "Search the web…"
                iconName: "search"
                text: root.query
                enabled: !root.busy

                onTextChanged: root.query = text
                onAccepted: root.run()
            }

            StcButton {
                objectName: "researchButton"
                text: "Research"
                iconName: "travel_explore"
                compact: root.width < 640
                visible: !root.busy
                enabled: root.query.trim() !== ""
                onClicked: root.run()
            }

            StcButton {
                objectName: "researchCancelButton"
                text: "Stop"
                variant: "secondary"
                iconName: "stop_circle"
                compact: root.width < 640
                visible: root.busy
                onClicked: Research.cancel()
            }
        }

        // The control's 220px floor and the caption together need ~500px;
        // narrower than that they stack instead of overflowing the card.
        GridLayout {
            Layout.fillWidth: true
            columns: root.width < 560 ? 1 : 2
            columnSpacing: Theme.space.md
            rowSpacing: Theme.space.xs

            SegmentedControl {
                Layout.column: 0
                Layout.row: 0
                Layout.fillWidth: root.width < 560
                Layout.preferredWidth: 320
                Layout.maximumWidth: root.width < 560 ? -1 : 360
                Layout.minimumWidth: 220
                options: [
                    { value: "deep", label: "Deep Research" },
                    { value: "web",  label: "Quick Web" }
                ]
                value: root.mode
                onSelected: (value) => root.mode = value
            }

            StcText {
                Layout.column: root.width < 560 ? 0 : 1
                Layout.row: root.width < 560 ? 1 : 0
                Layout.fillWidth: root.width < 560
                Layout.preferredWidth: 0
                Layout.minimumWidth: 0
                text: "The search keeps running if you leave this page."
                variant: "label-md"
                subtle: true
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
                Layout.maximumWidth: root.width < 560 ? -1 : 260
                horizontalAlignment: root.width < 560 ? Text.AlignLeft : Text.AlignRight
            }
        }
    }

    // ------------------------------------------------------------------------
    // Progress
    // ------------------------------------------------------------------------
    Card {
        Layout.fillWidth: true
        visible: root.busy
        title: root.deepMode ? "Deep Research running" : "Searching"
        iconName: "travel_explore"

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.md

            LoadingState {
                Layout.preferredWidth: 60
                message: ""
                running: root.busy
            }

            StcText {
                Layout.fillWidth: true
                objectName: "researchProgressMessage"
                text: root.progress && root.progress.message
                      ? root.progress.message : "Working…"
                variant: "body-sm"
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }
        }

        // --- stage strip ----------------------------------------------------
        // Five short labels with connectors; the whole strip is the progress
        // bar. A stage that has been reached is lit, the current one pulses,
        // and the rest stay dim — so "we are past collecting, in extraction"
        // is visible at a glance instead of being one sentence.
        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: Theme.space.sm
            spacing: 2
            visible: !Theme.reducedMotion

            Repeater {
                model: root.stageOrder

                RowLayout {
                    required property var modelData
                    required property int index

                    readonly property int stageIdx: root._stageIndex(root._stage)
                    readonly property bool done: root.stageIdx > index
                    readonly property bool current: root.stageIdx === index

                    Layout.fillWidth: true
                    spacing: 2

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 4
                        radius: 2
                        color: parent.done ? Theme.primary
                             : parent.current ? Theme.primarySoft
                             : Theme.surfaceHover

                        SequentialAnimation on opacity {
                            running: parent.current
                            loops: Animation.Infinite
                            NumberAnimation { to: 0.45; duration: 700; easing.type: Easing.InOutQuad }
                            NumberAnimation { to: 1.0; duration: 700; easing.type: Easing.InOutQuad }
                        }
                    }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: Theme.space.xs
            spacing: Theme.space.sm
            visible: !Theme.reducedMotion

            Repeater {
                model: root.stageOrder

                StcText {
                    required property var modelData
                    required property int index

                    readonly property int stageIdx: root._stageIndex(root._stage)

                    Layout.fillWidth: true
                    text: modelData.label
                    variant: "label-md"
                    font.pixelSize: 10
                    horizontalAlignment: index === 0 ? Text.AlignLeft
                                     : index === root.stageOrder.length - 1 ? Text.AlignRight
                                     : Text.AlignHCenter
                    color: root.stageIdx >= index ? Theme.textMuted : Theme.textSubtle
                    font.weight: root.stageIdx === index ? Font.DemiBold : Font.Medium
                }
            }
        }
    }

    // ------------------------------------------------------------------------
    // Failure and partial-result banners
    // ------------------------------------------------------------------------
    Card {
        Layout.fillWidth: true
        visible: root.failure !== "" && !root.busy
        title: "The research did not finish"
        iconName: "error"

        StcText {
            Layout.fillWidth: true
            text: root.failure
            variant: "body-sm"
            muted: true
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.sm

            StcButton {
                text: "Try again"
                iconName: "refresh"
                compact: true
                onClicked: root.run(true)
            }
            Item { Layout.fillWidth: true }
        }
    }

    Card {
        Layout.fillWidth: true
        Layout.preferredWidth: 0
        visible: !root.busy && root.outcome && root.outcome.partial
        title: "Partial results"
        iconName: "warning"

        // The sentence is a child rather than the card's `subtitle`: a Card
        // takes its implicit width from that header text unwrapped, and a card
        // whose header is a full sentence sets the width of the whole page.
        StcText {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            text: root.failedSources.length
                  + " of " + root.sources.length
                  + " sources did not answer. Everything below is from the ones that did."
            variant: "body-sm"
            muted: true
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }
    }

    // ------------------------------------------------------------------------
    // Summary line
    // ------------------------------------------------------------------------
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 2
        visible: !root.busy && (root.results.length > 0 || root.findings.length > 0)

        SectionHeader {
            Layout.fillWidth: true
            title: root.deepMode ? "Findings" : "Results"
        }

        StcText {
            Layout.fillWidth: true
            objectName: "researchSummary"
            text: {
                var parts = [];
                if (root.findings.length > 0)
                    parts.push(root.findings.length + " finding"
                               + (root.findings.length === 1 ? "" : "s"));
                parts.push(root.results.length + " page"
                           + (root.results.length === 1 ? "" : "s"));
                parts.push((root.stats.pagesFetched || 0) + " read in full");
                parts.push(((root.stats.durationMs || 0) / 1000).toFixed(1) + "s");
                return parts.join(" · ");
            }
            variant: "label-md"
            subtle: true
        }
    }

    // ------------------------------------------------------------------------
    // Findings (Deep mode)
    // ------------------------------------------------------------------------
    Repeater {
        model: root.deepMode && !root.busy ? root.findings : []

        Card {
            id: findingCard
            required property var modelData
            required property int index

            Layout.fillWidth: true
            // The heading is short on purpose. `Card.title` does not wrap, so
            // a long string in it would set the card's implicit width and push
            // the whole page wider than the window.
            title: "Finding " + (findingCard.index + 1)
            iconName: "lightbulb"
            subtitle: findingCard.modelData.distinctSources
                      + " source" + (findingCard.modelData.distinctSources === 1 ? "" : "s")
                      + " · " + findingCard.modelData.sourceNames.join(", ")

            StcText {
                Layout.fillWidth: true
                text: findingCard.modelData.label
                variant: "headline-md"
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }

            StcText {
                Layout.fillWidth: true
                text: findingCard.modelData.statement
                variant: "body-sm"
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
                visible: text !== ""
            }

            StcText {
                Layout.fillWidth: true
                text: "Quoted from " + (findingCard.modelData.supports.length > 0
                      ? findingCard.modelData.supports[0].domain : "")
                      + ". STC does not summarise — every line here is text from a page."
                variant: "label-md"
                subtle: true
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }

            Flow {
                Layout.fillWidth: true
                Layout.preferredWidth: 0
                spacing: Theme.space.xs

                Repeater {
                    model: findingCard.modelData.keywords

                    Badge {
                        required property var modelData
                        label: modelData
                        tone: "neutral"
                    }
                }
            }

            Divider { Layout.fillWidth: true }

            Repeater {
                model: findingCard.modelData.supports

                SearchResultCard {
                    required property var modelData
                    Layout.fillWidth: true
                    result: modelData
                    compact: true
                    onOpenRequested: (url) => root.openSource(url)
                    onCopyUrlRequested: (url) => root.copyUrl(url)
                    onCopyResultRequested: (item) => root.copyResult(item)
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.space.sm

                StcButton {
                    text: "Copy Finding"
                    variant: "ghost"
                    iconName: "content_copy"
                    compact: true
                    onClicked: root.copyFinding(findingCard.modelData)
                }
                Item { Layout.fillWidth: true }
            }
        }
    }

    // ------------------------------------------------------------------------
    // Results
    // ------------------------------------------------------------------------
    Repeater {
        model: root.busy ? [] : root.results

        SearchResultCard {
            required property var modelData
            Layout.fillWidth: true
            result: modelData
            compact: root.webMode
            onOpenRequested: (url) => root.openSource(url)
            onCopyUrlRequested: (url) => root.copyUrl(url)
            onCopyResultRequested: (item) => root.copyResult(item)
        }
    }

    // ------------------------------------------------------------------------
    // Source transparency
    // ------------------------------------------------------------------------
    Card {
        Layout.fillWidth: true
        visible: !root.busy && root.sources.length > 0
        title: "Sources"
        iconName: "fact_check"
        subtitle: "Every source that was asked, and what it said."

        Repeater {
            model: root.sources

            SourceStatusRow {
                required property var modelData
                Layout.fillWidth: true
                status: modelData
            }
        }

        Divider { Layout.fillWidth: true }

        StcText {
            Layout.fillWidth: true
            text: "Read in a headless guest browser — no profile, no cookies, no logins. "
                  + "Open Source opens the page in your own browser."
            variant: "label-md"
            subtle: true
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }
    }

    // ------------------------------------------------------------------------
    // Empty states
    // ------------------------------------------------------------------------
    EmptyState {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space.xxl
        visible: !root.busy && root.outcome
                 && root.results.length === 0 && root.findings.length === 0
                 && root.failure === ""
        iconName: "search_off"
        title: "Nothing came back"
        description: "Every source that answered had no match for this query. "
                     + "Try fewer words, or switch to Deep Research."
        actionText: "Try again"
        onActionTriggered: root.run(true)
    }

    EmptyState {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space.xxl
        visible: !root.busy && !root.outcome
        iconName: "travel_explore"
        title: root.deepMode ? "Deep Research" : "Web research"
        description: root.deepMode
            ? "Asks Reddit, Stack Overflow, GitHub, Wikipedia and Super User, reads the "
              + "pages worth reading and groups what they say. Nothing leaves this machine "
              + "except the search itself."
            : "One provider, a few pages read in a headless guest browser, ranked here. "
              + "No account, no model, no history kept."
    }

    // ------------------------------------------------------------------------
    // Actions
    // ------------------------------------------------------------------------
    function run(refresh) {
        var text = query.trim();
        if (text === "")
            return;
        if (busy)
            return;
        outcome = null;
        failure = "";
        progress = { stage: "starting", message: "Starting…", mode: mode };
        var token = refresh === true ? Research.refresh(text, mode)
                                     : Research.search(text, mode);
        if (token === 0)
            return;
        request = token;
        busy = true;
    }

    function clearAll() {
        query = "";
        field.text = "";
        outcome = null;
        failure = "";
        progress = ({});
        request = 0;
        Research.clear();
        field.forceActiveFocus();
    }

    function openSource(url) {
        if (!url)
            return;
        // Through the command pipeline, like every other outward action in
        // STC: OPEN_URL is validated (http/https only), recorded in activity
        // and in command history.
        Commands.runAction("OPEN_URL", { target: url });
    }

    function copyUrl(url) {
        if (url)
            Research.copyToClipboard(url);
    }

    function copyResult(result) {
        if (!result)
            return;
        var lines = [result.title || "", result.url || ""];
        if (result.sourceName)
            lines.push("Source: " + result.sourceName
                       + (result.published ? " · " + result.published : ""));
        var passages = result.passages || [];
        for (var i = 0; i < passages.length; ++i)
            lines.push("", passages[i].text);
        if (passages.length === 0 && result.snippet)
            lines.push("", result.snippet);
        Research.copyToClipboard(lines.join("\n"));
    }

    function copyFinding(finding) {
        if (!finding)
            return;
        var lines = [finding.label || "", ""];
        if (finding.statement)
            lines.push(finding.statement, "");
        lines.push("Supported by " + finding.sourceCount + " source(s):");
        var supports = finding.supports || [];
        for (var i = 0; i < supports.length; ++i)
            lines.push("- " + supports[i].title + " — " + supports[i].url);
        Research.copyToClipboard(lines.join("\n"));
    }
}
