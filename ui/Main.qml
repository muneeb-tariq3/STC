import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Stc.Components
import Stc.Pages
import Stc.Theme

/*
 * The application shell.
 *
 * Layout matches the supplied design: a fixed sidebar on the left, a 56px
 * header across the remaining width, and the active page below it. Over the
 * top sit the command palette and the toast layer.
 *
 * This file owns exactly three things — the window, the routing table, and the
 * wiring between bridge signals and UI surfaces. It contains no business logic
 * and reads no data directly; everything comes from the bridges exposed by
 * Python (App, Nav, ThemeCtl, Commands, Data, Notifications).
 */
ApplicationWindow {
    id: window

    width: 1440
    height: 900
    minimumWidth: 320
    minimumHeight: 480
    visible: true
    title: App.appName
    color: Theme.background

    // Fonts are registered in Python before the QML engine starts
    // (Application._register_fonts), so no FontLoader is needed here — and the
    // Theme singleton cannot resolve a family before it exists.

    // The Theme singleton cannot reach a context property, so the persisted
    // preferences are pushed into it here and kept in sync.
    Binding {
        target: Theme
        property: "isDark"
        value: ThemeCtl.isDark
    }
    Binding {
        target: Theme
        property: "reducedMotion"
        value: ThemeCtl.reducedMotion
    }

    // ---------------------------------------------------------------------
    // Routing
    // ---------------------------------------------------------------------
    readonly property var pageSources: ({
        "dashboard":     "Stc/Pages/DashboardPage.qml",
        "assistant":     "Stc/Pages/AssistantPage.qml",
        "chatbot":       "Stc/Pages/ChatbotPage.qml",
        "commands":      "Stc/Pages/CommandsPage.qml",
        "projects":      "Stc/Pages/ProjectsPage.qml",
        "tasks":         "Stc/Pages/TasksPage.qml",
        "calendar":      "Stc/Pages/CalendarPage.qml",
        "operations":    "Stc/Pages/OperationsPage.qml",
        "applications":  "Stc/Pages/ApplicationsPage.qml",
        "resources":     "Stc/Pages/ResourcesPage.qml",
        "notes":         "Stc/Pages/NotesPage.qml",
        "activity":      "Stc/Pages/ActivityPage.qml",
        "notifications": "Stc/Pages/NotificationsPage.qml",
        "search":        "Stc/Pages/SearchPage.qml",
        "research":      "Stc/Pages/ResearchPage.qml",
        "settings":      "Stc/Pages/SettingsPage.qml"
    })

    // ---------------------------------------------------------------------
    // Sidebar state — one place owns it, so every page shares the same rail.
    // ---------------------------------------------------------------------
    // Auto mode comes from the window width; `sidebarExpanded` lets the user
    // force the full rail on a medium window (and collapse it again).
    property bool sidebarExpanded: false
    property bool drawerOpen: false

    readonly property string _sidebarMode: window.width < Theme.layout.breakpointNarrow
        ? Theme.layout.sidebarModeNarrow
        : (window.width < Theme.layout.breakpointLg && !sidebarExpanded)
            ? Theme.layout.sidebarModeCompact
            : Theme.layout.sidebarModeWide

    function toggleSidebar() {
        if (_sidebarMode === "narrow") {
            drawerOpen = !drawerOpen;
        } else if (_sidebarMode === "compact") {
            sidebarExpanded = !sidebarExpanded;
        } else {
            sidebarExpanded = false;
        }
    }

    // A faint vertical wash over the canvas — imperceptible in Normal Mode,
    // a subtle depth cue in Advanced Mode. One static rectangle, no animation.
    Rectangle {
        anchors.fill: parent
        z: 0
        visible: Theme.advanced
        gradient: Gradient {
            GradientStop { position: 0.0; color: Qt.lighter(Theme.background, 1.35) }
            GradientStop { position: 0.55; color: Theme.background }
            GradientStop { position: 1.0; color: Qt.darker(Theme.background, 1.15) }
        }
    }

    // ---------------------------------------------------------------------
    // Shell
    // ---------------------------------------------------------------------
    // Manual layout rather than a RowLayout: the sidebar has to slide *over*
    // the content as a drawer on narrow windows, which a layout cannot do.
    Sidebar {
        id: sidebar
        width: _sidebarMode === "narrow"
               ? (drawerOpen ? Theme.layout.sidebarWidth : 0)
               : (_sidebarMode === "compact" ? Theme.layout.sidebarCollapsedWidth
                                             : Theme.layout.sidebarWidth)
        height: parent.height
        z: 40
        clip: true

        pages: Nav.sidebarPages
        currentPage: Nav.currentPage
        userName: App.userName
        userInitials: App.userName.length > 0
                      ? App.userName.substring(0, 2).toUpperCase()
                      : "TS"
        mode: _sidebarMode
        drawerOpen: window.drawerOpen

        Behavior on width {
            NumberAnimation { duration: Theme.durationSlow; easing.type: Theme.easing }
        }

        onPageSelected: (pageId) => {
            Nav.navigate(pageId);
            if (drawerOpen)
                window.drawerOpen = false;
        }
        onPrimaryActionTriggered: palette.show()
        onProfileTriggered: Nav.navigate("settings")
        onCloseRequested: window.drawerOpen = false
    }

    // Scrim behind the drawer: tapping it dismisses, like any other overlay.
    // opacity drives visible so the fade-out is actually seen (it flips before
    // the animation otherwise — the bug the toast/palette avoid this same way).
    Rectangle {
        id: drawerScrim
        readonly property bool shown: _sidebarMode === "narrow" && drawerOpen
        anchors.fill: parent
        z: 35
        color: Theme.overlayScrim
        visible: opacity > 0
        opacity: shown ? 1 : 0

        Behavior on opacity {
            NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }

        MouseArea {
            anchors.fill: parent
            enabled: drawerScrim.shown
            onClicked: window.drawerOpen = false
        }
    }

    ColumnLayout {
        id: contentColumn
        // Tracks the sidebar width directly — the sidebar already animates its
        // own width, so a second Behavior here would chase a moving target and
        // rubber-band. One timeline, two edges that stay together.
        x: sidebar.width
        width: parent.width - sidebar.width
        height: parent.height
        z: 10
        spacing: 0

        Header {
            id: header
            Layout.fillWidth: true
            title: Nav.labelFor(Nav.currentPage)
            notificationCount: Notifications.unreadCount
            // Installed *and* switched on: offering a microphone that
            // refuses on click is worse than not offering one.
            voiceAvailable: voiceStatus.installed === true
                            && voiceStatus.enabled === true
            voiceActive: voiceStatus.state === "listening"
            // The menu opens the drawer on narrow windows and toggles the
            // rail's width on medium ones. Hidden only on the full rail.
            menuVisible: window._sidebarMode !== "wide" || window.sidebarExpanded

            onMenuTriggered: window.toggleSidebar()
            onSearchActivated: palette.show()
            onNotificationsTriggered: Nav.navigate("notifications")
            onSettingsTriggered: Nav.navigate("settings")
            onVoiceTriggered: App.toggleVoice()
            onModeToggleTriggered: ThemeCtl.toggleTheme()
        }

            // Pages are loaded on demand and released when left, so a session
            // that never opens the calendar never pays for it.
            //
            // One Loader, one resident page — that is the whole page-lifecycle
            // policy. Assigning `source` destroys the previous item, so at no
            // point are two pages in memory, and a page that is never visited
            // is never compiled. What this Loader adds beyond that is
            // *accounting*: it tells Python when an item actually appeared and
            // when the previous one went, and Python does the measuring. The
            // shell deliberately makes no memory decisions of its own.
            Loader {
                id: pageLoader
                objectName: "pageLoader"
                Layout.fillWidth: true
                Layout.fillHeight: true
                asynchronous: true

                // The page whose item is currently alive. Not the same as
                // Nav.currentPage: between the source changing and the new
                // item reaching Ready, nothing is resident at all.
                property string residentPage: ""
                property double loadStartedAt: 0

                onSourceChanged: {
                    if (residentPage !== "") {
                        Nav.pageUnloaded(residentPage, "navigation");
                        residentPage = "";
                    }
                    loadStartedAt = Date.now();
                }

                // A payload carried by the navigation that produced this
                // load — the Chatbot handing a sentence to the Assistant is
                // the only user of it so far. Held here rather than pushed
                // into the page, because the page does not exist yet when the
                // navigation happens.
                property var pendingPayload: null

                onStatusChanged: {
                    if (status === Loader.Ready) {
                        residentPage = Nav.currentPage;
                        Nav.pageLoaded(residentPage, Date.now() - loadStartedAt);
                        window.deliverPayload();
                    }
                }

                // Python's page catalogue and this routing table are two lists
                // that have to agree. When they don't, the Loader is handed an
                // empty source and renders *nothing* — no error, no log line,
                // just an empty page, which is indistinguishable from a broken
                // one. The commonest way to see it is a stale process: the
                // sidebar comes from Python and updates on restart, while this
                // file was read into the engine when the window opened.
                readonly property bool routed:
                    window.pageSources[Nav.currentPage] !== undefined

                source: routed ? window.pageSources[Nav.currentPage]
                               : "Stc/Pages/PlaceholderPage.qml"

                onLoaded: {
                    if (routed || !item)
                        return;
                    item.title = Nav.labelFor(Nav.currentPage) || "Unknown page";
                    item.iconName = "sync_problem";
                    item.message = "This page isn't wired into the running build. "
                                 + "If Titan Controls was updated while it was open, "
                                 + "restart it.";
                }

                // A brief fade + 6px rise on page change — enough to register
                // the switch without a slide that would fight the content.
                opacity: status === Loader.Ready ? 1 : 0
                Behavior on opacity {
                    NumberAnimation {
                        duration: Theme.durationNormal
                        easing.type: Theme.easing
                    }
                }
                transform: Translate {
                    y: pageLoader.status === Loader.Ready ? 0 : 6
                    Behavior on y {
                        NumberAnimation {
                            duration: Theme.durationNormal
                            easing.type: Theme.easing
                        }
                    }
                }

                LoadingState {
                    anchors.centerIn: parent
                    visible: pageLoader.status === Loader.Loading
                }
            }
        }

    // ---------------------------------------------------------------------
    // Command palette
    // ---------------------------------------------------------------------
    CommandPalette {
        id: palette
        z: 100
        busyText: Commands.busy ? "Working…" : ""

        onQueryChanged: (text) => {
            results = text.length >= 2 ? Data.search(text) : [];
        }
        onAccepted: (text) => {
            hide();
            Commands.submit(text);
        }
        onResultActivated: (result) => {
            hide();
            if (result.action)
                Commands.runAction(result.action, result.payload || ({}));
        }
    }

    // ---------------------------------------------------------------------
    // Voice overlay — docked bottom-centre, per the design's docked-pill
    // pattern. Sits above the toast so a confirmation is never obscured.
    // ---------------------------------------------------------------------
    VoiceOverlay {
        id: voiceOverlay
        z: 210
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: Theme.space.lg

        listening: window.voiceStatus.state === "listening"
        busy: Commands.busy && listening
        partialText: window.voicePartial

        onStopRequested: App.stopVoice()
        onConfirmRequested: Commands.confirmPending()
        onCancelRequested: Commands.cancelPending()
    }

    // ---------------------------------------------------------------------
    // Toast layer
    // ---------------------------------------------------------------------
    Toast {
        id: toast
        z: 200
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        // Sits above the voice overlay when both are visible.
        anchors.bottomMargin: voiceOverlay.active
                              ? Theme.space.lg + voiceOverlay.height + Theme.space.sm
                              : Theme.space.xl
        Behavior on anchors.bottomMargin {
            NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }
    }

    // ---------------------------------------------------------------------
    // Confirmation for destructive commands
    // ---------------------------------------------------------------------
    Dialog {
        id: confirmDialog
        anchors.centerIn: parent
        modal: true
        width: Math.min(440, window.width - Theme.space.xxl)
        padding: Theme.space.lg

        property string question: ""

        background: Surface {
            elevation: 3
            radius: Theme.radius.md
            borderColor: Theme.border
        }

        contentItem: ColumnLayout {
            spacing: Theme.space.lg

            StcText {
                Layout.fillWidth: true
                text: "Are you sure?"
                variant: "headline-md"
            }
            StcText {
                Layout.fillWidth: true
                text: confirmDialog.question
                variant: "body-sm"
                muted: true
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.space.sm

                Item { Layout.fillWidth: true }

                StcButton {
                    text: "Cancel"
                    variant: "secondary"
                    onClicked: { Commands.cancelPending(); confirmDialog.close(); }
                }
                StcButton {
                    text: "Delete"
                    variant: "danger"
                    onClicked: { Commands.confirmPending(); confirmDialog.close(); }
                }
            }
        }
    }

    // ---------------------------------------------------------------------
    // Bridge wiring
    // ---------------------------------------------------------------------
    property var voiceStatus: ({})
    property string voicePartial: ""

    Connections {
        target: Commands

        function onMessageReady(message) {
            if (message.length > 0)
                toast.show(message, "info");
        }

        function onResultReady(result) {
            if (result.status === "failed")
                toast.show(result.message, "error");
            else if (result.status === "rejected"
                     && result.errorCode !== "CONFIRMATION_REQUIRED")
                toast.show(result.message, "warning");
        }

        function onConfirmationNeeded(question, originalText) {
            // While listening, confirm in the voice overlay — a modal would
            // hide the very content the command refers to, and the user is
            // expected to answer by speaking. Otherwise use the dialog.
            if (voiceOverlay.listening) {
                voiceOverlay.confirmQuestion = question;
            } else {
                confirmDialog.question = question;
                confirmDialog.open();
            }
        }

        function onConfirmationResolved() {
            voiceOverlay.confirmQuestion = "";
            confirmDialog.close();
        }
    }

    Connections {
        target: App
        function onVoiceStatusChanged(status) {
            window.voiceStatus = status;
            if (status.state !== "listening")
                window.voicePartial = "";
        }
        function onVoicePartial(text) { window.voicePartial = text; }
        // Turning voice on in Settings must show the microphone immediately,
        // not at the next voice event — of which there would be none.
        function onSettingsChanged() { window.voiceStatus = App.voiceStatus(); }
        // A microphone that silently does nothing is worse than one that says
        // why it can't. The same goes for "Load now".
        function onVoiceUnavailable(reason) { toast.show(reason, "warning"); }
        function onModelUnavailable(reason) { toast.show(reason, "warning"); }
    }

    // ---------------------------------------------------------------------
    // Notifications raised while STC is running
    // ---------------------------------------------------------------------
    Connections {
        target: Notifications

        // A reminder coming due is the one thing STC says unprompted, so it
        // gets the toast as well as the notifications page. Non-transient
        // notifications stay on the page only.
        function onToastRaised(notification) {
            toast.show(
                notification.body
                    ? notification.title + " — " + notification.body
                    : notification.title,
                notification.severity === "warning" ? "warning"
                : notification.severity === "error" ? "error"
                : "info"
            );
        }
    }

    /* Hand a navigation payload to the page that asked for it.
     *
     * A page opts in by declaring `applyPayload(payload)`; every other page
     * ignores payloads entirely, which is why this is a duck-typed call and
     * not a property on PageScaffold. Delivered once and then dropped, so
     * returning to a page later does not re-apply an old hand-off.
     */
    function deliverPayload() {
        var payload = pageLoader.pendingPayload;
        pageLoader.pendingPayload = null;
        if (!payload || !pageLoader.item)
            return;
        if (typeof pageLoader.item.applyPayload === "function")
            pageLoader.item.applyPayload(payload);
    }

    Connections {
        target: Nav

        // Emitted for every navigation, including one to the page already
        // shown — in which case the Loader will not reload and the payload is
        // delivered to the live item instead.
        function onNavigationRequested(pageId, payload) {
            if (!payload)
                return;
            pageLoader.pendingPayload = payload;
            if (pageLoader.status === Loader.Ready
                    && pageLoader.residentPage === pageId)
                window.deliverPayload();
        }
    }

    Component.onCompleted: voiceStatus = App.voiceStatus()

    // ---------------------------------------------------------------------
    // Global shortcuts
    // ---------------------------------------------------------------------
    Shortcut {
        sequences: [StandardKey.Find, "Ctrl+K"]
        onActivated: palette.show()
    }
    Shortcut {
        sequence: "Escape"
        enabled: palette.open
        onActivated: palette.hide()
    }
    Shortcut {
        sequence: "Ctrl+,"
        onActivated: Nav.navigate("settings")
    }
    Shortcut {
        sequence: "Alt+Left"
        onActivated: Nav.back()
    }
    Shortcut {
        sequence: "Ctrl+B"
        onActivated: window.toggleSidebar()
    }
}
