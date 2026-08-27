import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * Search — one page, one query box, one result area, three modes.
 *
 *   Web      the default. One provider (with fallback), a handful of pages
 *            read, compact cards. Fast.
 *   Deep     the same pipeline with the lid off: five named sources plus the
 *            open web, more pages read, and the results grouped into findings
 *            that carry every source supporting them.
 *   Titan    everything stored in this application — the local search that
 *            the command palette also uses.
 *
 * Deep is an *advanced mode of Web*, not a second product: same input, same
 * result area, same source transparency, same actions. Switching modes keeps
 * the query and changes only the strategy.
 *
 * **This page is disposable and the search it starts is not.** A search runs
 * as an application-level background job on one channel, so navigating away
 * destroys this item while the work carries on; `restore()` asks
 * `Research.jobState()` what happened while the page was gone. There is no
 * attempt anywhere to keep the page alive.
 *
 * No model is involved in Web or Deep search. Every result here was found,
 * read and ranked by deterministic local code, and every passage shown is
 * text copied out of the page it names.
 */
PageScaffold {
    id: root

    title: "Search"
    subtitle: "Search the web, go deep across five sources, or look inside Titan Controls."

    // --- shared state --------------------------------------------------------
    property string query: ""
    property string mode: "web"          // web | deep | local
    property int request: 0
    property var outcome: null
    property var progress: ({})
    property bool busy: false
    property string failure: ""

    // --- local (in-app) search ----------------------------------------------
    property var grouped: ({})
    readonly property var categoryOrder: ["Commands", "Projects", "Tasks", "Notes", "Resources"]

    readonly property bool webMode: mode === "web"
    readonly property bool deepMode: mode === "deep"
    readonly property bool localMode: mode === "local"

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

    readonly property var sections: {
        var out = [];
        for (var i = 0; i < categoryOrder.length; ++i) {
            var name = categoryOrder[i];
            var rows = grouped[name];
            if (rows && rows.length > 0)
                out.push({ category: name, rows: rows });
        }
        return out;
    }

    readonly property int localCount: {
        var n = 0;
        for (var i = 0; i < sections.length; ++i) n += sections[i].rows.length;
        return n;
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

    function applyPayload(payload) {
        if (!payload)
            return;
        if (payload.query) {
            query = payload.query;
            field.text = payload.query;
        }
        if (payload.mode)
            mode = payload.mode;
        if (localMode)
            searchLocal();
        else if (payload.run)
            run();
    }

    Connections {
        target: Research

        function onProgressChanged(state) {
            root.progress = state || ({});
        }

        function onResultsReady(payload) {
            // `resultsReady` is a broadcast: a page rebuilt mid-search sees
            // the result of the search it did not start, which is exactly what
            // should happen. The request token is only used to ignore a
            // *stale* answer after the box was cleared.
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

    // A local result may have been renamed or deleted since the last search.
    Connections {
        target: Data
        enabled: root.localMode
        function onTasksChanged() { root.searchLocal(); }
        function onProjectsChanged() { root.searchLocal(); }
        function onNotesChanged() { root.searchLocal(); }
        function onResourcesChanged() { root.searchLocal(); }
    }

    // ------------------------------------------------------------------------
    // Actions
    // ------------------------------------------------------------------------
    function run(refresh) {
        var text = query.trim();
        if (text === "")
            return;
        if (localMode) {
            searchLocal();
            return;
        }
        if (busy)
            return;
        outcome = null;
        failure = "";
        progress = { stage: "starting", message: "Starting…", mode: mode };
        var token = refresh === true ? Research.refresh(text, mode)
                                     : Research.search(text, mode);
        if (token === 0) {
            // Refused: an empty box, or a search already running. Neither is
            // an error and neither changes what is on screen.
            return;
        }
        request = token;
        busy = true;
    }

    function searchLocal() {
        // Below two characters the service returns nothing by design; asking
        // anyway would be a wasted round trip per keystroke.
        grouped = query.trim().length >= 2 ? Data.searchGrouped(query) : ({});
    }

    function setMode(next) {
        if (mode === next)
            return;
        mode = next;
        // The query is preserved across a mode change, always: switching mode
        // changes the strategy, not the question.
        if (localMode)
            searchLocal();
    }

    function clearAll() {
        query = "";
        field.text = "";
        outcome = null;
        grouped = ({});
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
        // and in command history. The Search page has no private route to the
        // user's browser.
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

    // ------------------------------------------------------------------------
    // Header actions
    // ------------------------------------------------------------------------
    actions: [
        IconButton {
            iconName: "refresh"
            tooltip: "Search again, ignoring anything cached"
            enabled: !root.busy && root.query.trim() !== "" && !root.localMode
            onClicked: root.run(true)
        },
        IconButton {
            iconName: "delete_sweep"
            tooltip: "Clear this search"
            enabled: !root.busy
            onClicked: root.clearAll()
        }
    ]

    // ------------------------------------------------------------------------
    // Query
    // ------------------------------------------------------------------------
    RowLayout {
        Layout.fillWidth: true
        spacing: Theme.space.sm

        StcTextField {
            id: field
            objectName: "queryField"
            Layout.fillWidth: true
            Layout.maximumWidth: 760
            placeholderText: root.localMode ? "Search Titan Controls…"
                                            : "Search the web…"
            iconName: "search"
            text: root.query
            enabled: !root.busy

            onTextChanged: {
                root.query = text;
                if (root.localMode)
                    root.searchLocal();
            }
            onAccepted: root.run()
        }

        StcButton {
            objectName: "searchButton"
            text: root.busy ? "Searching…" : "Search"
            iconName: "search"
            enabled: !root.busy && root.query.trim() !== ""
            onClicked: root.run()
        }

        StcButton {
            text: "Cancel"
            variant: "secondary"
            iconName: "stop_circle"
            visible: root.busy
            onClicked: Research.cancel()
        }

        Item { Layout.fillWidth: true }
    }

    // --- mode ---------------------------------------------------------------
    RowLayout {
        Layout.fillWidth: true
        spacing: Theme.space.md

        SegmentedControl {
            objectName: "modeControl"
            implicitWidth: 420
            options: [
                { value: "web",   label: "Web Search" },
                { value: "deep",  label: "Deep Search" },
                { value: "local", label: "In Titan Controls" }
            ]
            value: root.mode
            onSelected: (value) => root.setMode(value)
        }

        StcText {
            Layout.fillWidth: true
            text: root.webMode
                  ? "Fast. One provider, a few pages read and ranked on this machine."
                  : root.deepMode
                    ? "Reddit, Stack Overflow, GitHub, Wikipedia and Super User, plus the web — grouped by finding."
                    : "Projects, tasks, notes and resources stored in Titan Controls."
            variant: "body-sm"
            muted: true
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }
    }

    // ------------------------------------------------------------------------
    // Progress
    // ------------------------------------------------------------------------
    Card {
        Layout.fillWidth: true
        visible: root.busy
        title: root.deepMode ? "Deep Search running" : "Searching"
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
                objectName: "progressMessage"
                text: root.progress && root.progress.message
                      ? root.progress.message : "Working…"
                variant: "body-sm"
            }

            StcText {
                text: "The search keeps running if you leave this page."
                variant: "label-md"
                subtle: true
            }
        }
    }

    // ------------------------------------------------------------------------
    // Failure and partial-result banners
    // ------------------------------------------------------------------------
    Card {
        Layout.fillWidth: true
        visible: root.failure !== "" && !root.busy
        title: "The search did not finish"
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
    // Deep findings
    // ------------------------------------------------------------------------
    Repeater {
        model: root.deepMode && !root.busy ? root.findings : []

        Card {
            id: findingCard
            required property var modelData
            required property int index

            Layout.fillWidth: true
            // The heading is short on purpose. `Card.title` does not wrap, so
            // a page title in it sets the card's implicit width to the width
            // of that sentence — which pushes the whole page wider than the
            // window at 1024. The finding's own title is the wrapped
            // headline below.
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
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 2
        visible: !root.localMode && root.results.length > 0 && !root.busy

        SectionHeader {
            Layout.fillWidth: true
            title: root.deepMode ? "All results" : "Results"
        }

        StcText {
            Layout.fillWidth: true
            objectName: "resultSummary"
            text: root.results.length + " page"
                  + (root.results.length === 1 ? "" : "s") + " · "
                  + (root.stats.pagesFetched || 0) + " read in full · "
                  + ((root.stats.durationMs || 0) / 1000).toFixed(1) + "s"
            variant: "label-md"
            subtle: true
        }
    }

    Repeater {
        model: root.localMode || root.busy ? [] : root.results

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
        visible: !root.localMode && root.sources.length > 0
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
    // Local results
    // ------------------------------------------------------------------------
    Repeater {
        model: root.localMode ? root.sections : []

        Card {
            id: section
            required property var modelData

            Layout.fillWidth: true
            title: section.modelData.category
            subtitle: section.modelData.rows.length + " match"
                      + (section.modelData.rows.length === 1 ? "" : "es")

            Divider { Layout.fillWidth: true }

            Repeater {
                model: section.modelData.rows

                Rectangle {
                    id: resultRow
                    required property var modelData

                    Layout.fillWidth: true
                    implicitHeight: 52
                    radius: Theme.radius.base
                    antialiasing: true
                    color: resultHover.hovered ? Theme.surfaceHover : "transparent"

                    Behavior on color {
                        ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
                    }

                    HoverHandler { id: resultHover }

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Theme.space.sm
                        anchors.rightMargin: Theme.space.sm
                        spacing: Theme.space.md

                        Icon {
                            name: resultRow.modelData.icon || "search"
                            size: 20
                            color: resultHover.hovered ? Theme.primary : Theme.textMuted
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0

                            StcText {
                                Layout.fillWidth: true
                                text: resultRow.modelData.title || ""
                                variant: "body-sm"
                                font.weight: Font.Medium
                            }
                            StcText {
                                Layout.fillWidth: true
                                text: resultRow.modelData.subtitle || ""
                                variant: "label-md"
                                subtle: true
                                visible: text !== ""
                            }
                        }

                        Icon {
                            name: "arrow_forward"
                            size: 16
                            color: Theme.textSubtle
                            opacity: resultHover.hovered ? 1 : 0

                            Behavior on opacity {
                                NumberAnimation { duration: Theme.durationFast }
                            }
                        }
                    }

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.activateLocal(resultRow.modelData)
                    }

                    Accessible.role: Accessible.Button
                    Accessible.name: resultRow.modelData.title || ""
                }
            }
        }
    }

    // ------------------------------------------------------------------------
    // Empty states
    // ------------------------------------------------------------------------
    EmptyState {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space.xxl
        visible: !root.busy && !root.localMode && root.outcome
                 && root.results.length === 0 && root.failure === ""
        iconName: "search_off"
        title: "Nothing came back"
        description: "Every source that answered had no match for this query. "
                     + "Try fewer words, or switch mode."
        actionText: "Try again"
        onActionTriggered: root.run(true)
    }

    EmptyState {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space.xxl
        visible: !root.busy && !root.localMode && !root.outcome
        iconName: "travel_explore"
        title: root.deepMode ? "Deep Search" : "Search the web"
        description: root.deepMode
            ? "Asks Reddit, Stack Overflow, GitHub, Wikipedia and Super User, reads the "
              + "pages worth reading and groups what they say. Nothing leaves this machine "
              + "except the search itself."
            : "One provider, a few pages read in a headless guest browser, ranked here. "
              + "No account, no model, no history kept."
    }

    EmptyState {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space.xxl
        visible: root.localMode && root.query.trim().length >= 2 && root.localCount === 0
        iconName: "search_off"
        title: "Nothing matched"
        description: "Try fewer words, or a different spelling."
    }

    EmptyState {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space.xxl
        visible: root.localMode && root.query.trim().length < 2
        iconName: "search"
        title: "Search everything"
        description: "Projects, tasks, notes and resources — and the commands "
                     + "that create them. Ctrl+K opens the same search anywhere."
    }

    function activateLocal(result) {
        if (!result.action)
            return;
        // Some rows are pure navigation, others are commands that need their
        // page open first; the pipeline handles both, and the NAVIGATE inside
        // the payload is what moves the user.
        Commands.runAction(result.action, result.payload || ({}));
    }
}
