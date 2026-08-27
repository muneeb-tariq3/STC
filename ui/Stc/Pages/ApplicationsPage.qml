import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * Applications — open and close Windows programs.
 *
 * Two lists, because they answer two different questions:
 *
 *   Installed  what the Start Menu says is on this machine, from the cached
 *              application index. Opening launches the *shortcut*, which
 *              carries the working directory and arguments the installer
 *              intended. No command line is ever built here.
 *
 *   Running    processes owning a visible window. Closing one sends WM_CLOSE
 *              to that window — the same thing clicking × does — addressed by
 *              the process id this page listed, so three open Chrome windows
 *              are three distinct rows rather than one ambiguous name.
 *
 * The id is why a row can be closed at all: `CLOSE_APPLICATION` by name
 * refuses when several windows match, which is correct for a spoken command
 * and useless for a list the user is pointing at. `pid` is in the validator's
 * `UI_ONLY_ENTITIES`, so it reaches the handler from here and from nowhere
 * else — an interpreted command cannot invent one.
 *
 * Neither list consults the local model. Looking up a program name is a
 * dictionary lookup; spending ten seconds of inference on it would be absurd.
 */
PageScaffold {
    id: root

    title: "Applications"
    subtitle: "Open a program, or ask a running one to close."

    property var installed: []
    property var running: []
    property string query: ""

    property bool loadingInstalled: false
    property bool loadingRunning: false
    property string errorText: ""

    property string view: "installed"

    property int pendingRequest: 0
    property string statusText: ""
    property string statusTone: "neutral"

    property var caps: ({})

    readonly property bool canLaunch: caps.appLaunch === true
    readonly property bool canClose: caps.appClose === true
    readonly property bool canSeeWindows: caps.windows === true && caps.pywin32 === true

    readonly property bool busy: loadingInstalled || loadingRunning

    // --- filtering ------------------------------------------------------------

    readonly property var visibleInstalled: {
        var needle = query.trim().toLowerCase();
        if (needle === "")
            return installed;
        var out = [];
        for (var i = 0; i < installed.length; ++i)
            if ((installed[i].name || "").toLowerCase().indexOf(needle) >= 0)
                out.push(installed[i]);
        return out;
    }

    readonly property var visibleRunning: {
        var needle = query.trim().toLowerCase();
        if (needle === "")
            return running;
        var out = [];
        for (var i = 0; i < running.length; ++i) {
            var haystack = ((running[i].name || "") + " "
                            + (running[i].title || "")).toLowerCase();
            if (haystack.indexOf(needle) >= 0)
                out.push(running[i]);
        }
        return out;
    }

    readonly property int runningCount: running.length

    // --- lifecycle ------------------------------------------------------------

    Component.onCompleted: {
        caps = App.systemCapabilities();
        reload();
        filterField.forceActiveFocus();
    }

    Connections {
        target: App

        function onApplicationsChanged(list) {
            root.installed = list;
            root.loadingInstalled = false;
            root.errorText = "";
        }

        function onRunningApplicationsChanged(list) {
            root.running = list;
            root.loadingRunning = false;
        }

        function onApplicationsFailed(reason) {
            root.errorText = reason;
            root.loadingInstalled = false;
            root.loadingRunning = false;
        }

        // Turning launching or closing on or off in Settings must reach the
        // buttons immediately, not at the next visit to this page.
        function onSettingsChanged() { root.caps = App.systemCapabilities(); }
    }

    Connections {
        target: Commands

        function onResultReady(result) {
            if (result.requestId !== root.pendingRequest || root.pendingRequest === 0)
                return;
            root.pendingRequest = 0;
            root.statusText = result.message || (result.ok ? "Done." : "That didn't work.");
            root.statusTone = result.status === "ok" ? "success"
                            : result.status === "rejected" ? "warning" : "danger";
            // A close is a request, not an instant fact: the window may prompt
            // to save. Re-read the running list shortly after rather than
            // asserting an outcome the OS has not delivered yet.
            settleTimer.restart();
        }
    }

    Timer {
        id: settleTimer
        interval: 900
        repeat: false
        onTriggered: root.reloadRunning()
    }

    actions: [
        StcButton {
            objectName: "refreshButton"
            text: "Refresh"
            iconName: "refresh"
            variant: "secondary"
            enabled: !root.busy
            onClicked: root.rescan()
        }
    ]

    // --- permission banner ----------------------------------------------------
    Surface {
        Layout.fillWidth: true
        visible: !root.canLaunch || !root.canClose
        elevation: 0
        color: Theme.warningFill
        borderColor: Theme.borderSubtle
        implicitHeight: permissionRow.implicitHeight + Theme.space.md * 2

        RowLayout {
            id: permissionRow
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            anchors.margins: Theme.space.md
            spacing: Theme.space.sm

            Icon { name: "lock"; size: 18; color: Theme.warningText }

            StcText {
                Layout.fillWidth: true
                text: !root.canLaunch && !root.canClose
                      ? "Opening and closing applications are both switched off."
                      : !root.canLaunch
                        ? "Opening applications is switched off, so Open will be refused."
                        : "Closing applications is switched off, so Close will be refused."
                variant: "body-sm"
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }

            StcButton {
                text: "Settings"
                variant: "ghost"
                compact: true
                onClicked: Nav.navigate("settings")
            }
        }
    }

    // --- error banner ---------------------------------------------------------
    Surface {
        Layout.fillWidth: true
        visible: root.errorText !== ""
        elevation: 0
        color: Theme.dangerFill
        borderColor: Theme.borderSubtle
        implicitHeight: errorRow.implicitHeight + Theme.space.md * 2

        RowLayout {
            id: errorRow
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            anchors.margins: Theme.space.md
            spacing: Theme.space.sm

            Icon { name: "error"; size: 18; color: Theme.dangerText }

            StcText {
                Layout.fillWidth: true
                objectName: "applicationsError"
                text: root.errorText
                variant: "body-sm"
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }

            StcButton {
                text: "Try again"
                variant: "ghost"
                compact: true
                onClicked: root.reload()
            }
        }
    }

    // --- controls -------------------------------------------------------------
    // The segmented control and the search field together need ~530px at
    // their stated minimums, more than the 320px floor this page has to
    // support, so below the sm breakpoint they stack onto their own rows
    // instead of the RowLayout that used to just push both past the window
    // edge. See tests/pages/test_every_page_layout.py.
    GridLayout {
        Layout.fillWidth: true
        Layout.preferredWidth: 0
        Layout.minimumWidth: 0
        Layout.maximumWidth: parent.width
        columns: root.width < Theme.layout.breakpointSm ? 1 : 2
        columnSpacing: Theme.space.md
        rowSpacing: Theme.space.sm

        SegmentedControl {
            Layout.column: 0
            Layout.row: 0
            Layout.fillWidth: root.width < Theme.layout.breakpointSm
            Layout.preferredWidth: 380
            Layout.maximumWidth: root.width < Theme.layout.breakpointSm ? -1 : 380
            Layout.minimumWidth: 220
            options: [
                { value: "installed", label: "Installed", count: root.installed.length },
                { value: "running",   label: "Running",   count: root.runningCount }
            ]
            value: root.view
            onSelected: function (v) { root.view = v; }
        }

        RowLayout {
            Layout.column: root.width < Theme.layout.breakpointSm ? 0 : 1
            Layout.row: root.width < Theme.layout.breakpointSm ? 1 : 0
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.alignment: root.width < Theme.layout.breakpointSm
                              ? Qt.AlignLeft : Qt.AlignRight
            spacing: Theme.space.md

            StcTextField {
                id: filterField
                objectName: "applicationFilter"
                Layout.fillWidth: true
                Layout.preferredWidth: 300
                Layout.maximumWidth: 300
                Layout.minimumWidth: 150
                placeholderText: root.view === "running"
                                 ? "Filter running windows…"
                                 : "Search applications…"
                iconName: "search"
                text: root.query
                onTextChanged: root.query = text
                // Enter opens the single remaining match — the keyboard route
                // through this page, and the reason the field is focused on load.
                onAccepted: root.openBestMatch()
            }

            StcButton {
                objectName: "filterClearButton"
                text: "Clear"
                variant: "ghost"
                enabled: root.query !== ""
                onClicked: { root.query = ""; filterField.text = ""; filterField.forceActiveFocus(); }
            }
        }
    }

    // --- result ---------------------------------------------------------------
    Surface {
        Layout.fillWidth: true
        visible: root.statusText !== ""
        elevation: 0
        color: root.statusTone === "success" ? Theme.successFill
             : root.statusTone === "warning" ? Theme.warningFill
             : Theme.dangerFill
        borderColor: Theme.borderSubtle
        implicitHeight: statusRow.implicitHeight + Theme.space.md * 2

        RowLayout {
            id: statusRow
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            anchors.margins: Theme.space.md
            spacing: Theme.space.sm

            Icon {
                name: root.statusTone === "success" ? "check_circle"
                    : root.statusTone === "warning" ? "block" : "error"
                size: 18
                color: root.statusTone === "success" ? Theme.successText
                     : root.statusTone === "warning" ? Theme.warningText
                     : Theme.dangerText
            }

            StcText {
                Layout.fillWidth: true
                objectName: "applicationStatus"
                text: root.statusText
                variant: "body-sm"
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }

            IconButton {
                iconName: "close"
                iconSize: 16
                tooltip: "Dismiss"
                onClicked: root.statusText = ""
            }
        }
    }

    // --- the list -------------------------------------------------------------
    Surface {
        Layout.fillWidth: true
        elevation: 1
        implicitHeight: Math.max(260, list.contentHeight + Theme.space.sm * 2)

        ListView {
            id: list
            objectName: "applicationList"
            anchors.fill: parent
            anchors.margins: Theme.space.sm
            model: root.view === "running" ? root.visibleRunning : root.visibleInstalled
            interactive: false
            spacing: 2
            visible: !root.busy

            delegate: ApplicationRow {
                width: list.width
                application: modelData
                running: root.view === "running" || modelData.running === true
                blocked: modelData.systemOwned === true
                canOpen: root.view === "installed"
                canClose: root.canCloseRow(modelData)

                onOpenRequested: root.openApplication(modelData)
                onCloseRequested: root.closeApplication(modelData)
            }
        }

        LoadingState {
            anchors.centerIn: parent
            visible: root.busy
            message: "Scanning…"
            running: root.busy
        }

        // Running list unavailable: pywin32 absent, or not Windows at all.
        // Distinguished from "nothing is running", which would be a lie.
        EmptyState {
            anchors.centerIn: parent
            width: parent.width
            visible: !root.busy && root.view === "running" && !root.canSeeWindows
            iconName: "visibility_off"
            title: "Windows can't be listed on this machine"
            description: "Reading the window list needs pywin32, which isn't available here. "
                         + "Installed applications below can still be opened."
        }

        EmptyState {
            anchors.centerIn: parent
            width: parent.width
            visible: !root.busy && root.view === "running" && root.canSeeWindows
                     && root.visibleRunning.length === 0
            iconName: "desktop_windows"
            title: root.runningCount === 0 ? "Nothing with a window is running"
                                           : "No running window matches"
            description: root.runningCount === 0
                         ? "Only programs showing a window can be closed — a background "
                           + "service has nothing to ask."
                         : ""
            actionText: root.runningCount === 0 ? "" : "Clear filter"
            onActionTriggered: { root.query = ""; filterField.text = ""; }
        }

        EmptyState {
            anchors.centerIn: parent
            width: parent.width
            visible: !root.busy && root.view === "installed"
                     && root.visibleInstalled.length === 0
            iconName: root.installed.length === 0 ? "apps" : "search_off"
            title: root.installed.length === 0 ? "No applications indexed"
                                               : "Nothing matches “" + root.query.trim() + "”"
            description: root.installed.length === 0
                         ? "The index is built from your Start Menu. Refresh to scan it now."
                         : "The index only knows what has a Start Menu shortcut. "
                           + "You can still try opening it by the name you typed."
            actionText: root.installed.length === 0
                        ? "Refresh"
                        : (root.query.trim() !== "" ? "Open “" + root.query.trim() + "”" : "")
            onActionTriggered: {
                if (root.installed.length === 0)
                    root.rescan();
                else
                    root.openByName(root.query.trim());
            }
        }
    }

    StcText {
        Layout.fillWidth: true
        text: "Opening runs the Start Menu shortcut; closing asks the window to close, "
              + "exactly as its × does — an application may still prompt you to save. "
              + "STC never builds a command line and never terminates a process."
        variant: "label-md"
        subtle: true
        wrapMode: Text.WordWrap
        elide: Text.ElideNone
    }

    // ======================================================================
    // Actions
    // ======================================================================

    function reload() {
        errorText = "";
        loadingInstalled = true;
        App.loadApplications();
        reloadRunning();
    }

    function reloadRunning() {
        loadingRunning = true;
        App.loadRunningApplications();
    }

    function rescan() {
        errorText = "";
        statusText = "";
        loadingInstalled = true;
        // Rebuilds the index from the Start Menu, then republishes. Slow, so
        // it is a button rather than something that happens on every visit.
        App.refreshApplicationIndex();
        reloadRunning();
    }

    /* Only rows the page can address unambiguously offer Close.
     *
     * In the running list that is every row, because each carries its own pid.
     * In the installed list it is a row whose name matches exactly one window;
     * offering it on a name that matches three would be a button that always
     * answers "which one?". */
    function canCloseRow(entry) {
        if (!canClose)
            return false;
        if (view === "running")
            return true;
        if (entry.running !== true)
            return false;
        return countWindowsFor(entry.name || "") === 1;
    }

    function countWindowsFor(name) {
        var needle = (name || "").trim().toLowerCase();
        if (needle === "")
            return 0;
        var n = 0;
        for (var i = 0; i < running.length; ++i) {
            var process = (running[i].name || "").toLowerCase();
            var title = (running[i].title || "").toLowerCase();
            if (needle === process || title.indexOf(needle) >= 0
                    || process.indexOf(needle) === 0)
                n++;
        }
        return n;
    }

    function openApplication(entry) {
        openByName(entry.name || "");
    }

    function openByName(name) {
        if (!name || name.trim() === "") {
            statusText = "Type the name of an application first.";
            statusTone = "warning";
            return;
        }
        statusText = "";
        pendingRequest = Commands.runAction("OPEN_APPLICATION", { target: name.trim() });
    }

    function closeApplication(entry) {
        statusText = "";
        var payload = { target: entry.name || entry.title || "" };
        // The running list knows exactly which window was clicked. The
        // installed list does not, so it closes by name and accepts the
        // resolver's answer — including "several windows match".
        if (entry.pid)
            payload.pid = entry.pid;
        pendingRequest = Commands.runAction("CLOSE_APPLICATION", payload);
    }

    /* Enter in the filter field. Opens only when the filter has narrowed to a
     * single application: pressing Enter over a list of forty and having one
     * of them launch is not a keyboard shortcut, it is a surprise. */
    function openBestMatch() {
        if (view === "running")
            return;
        if (visibleInstalled.length === 1) {
            openApplication(visibleInstalled[0]);
        } else if (visibleInstalled.length === 0 && query.trim() !== "") {
            openByName(query.trim());
        } else {
            statusText = visibleInstalled.length + " applications match — "
                       + "keep typing, or press Open on the one you want.";
            statusTone = "warning";
        }
    }
}
