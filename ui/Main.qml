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
    minimumWidth: 1024
    minimumHeight: 640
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
        "settings":      "Stc/Pages/SettingsPage.qml"
    })

    // ---------------------------------------------------------------------
    // Shell
    // ---------------------------------------------------------------------
    RowLayout {
        anchors.fill: parent
        spacing: 0

        Sidebar {
            id: sidebar
            Layout.fillHeight: true
            pages: Nav.sidebarPages
            currentPage: Nav.currentPage
            userName: App.userName
            userInitials: App.userName.length > 0
                          ? App.userName.substring(0, 2).toUpperCase()
                          : "TS"
            // Collapse automatically on narrow windows rather than letting the
            // content area become unusable.
            collapsed: window.width < Theme.layout.compactBreakpoint

            onPageSelected: (pageId) => Nav.navigate(pageId)
            onPrimaryActionTriggered: palette.show()
            onProfileTriggered: Nav.navigate("settings")
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            Header {
                id: header
                Layout.fillWidth: true
                notificationCount: Notifications.unreadCount
                // Installed *and* switched on: offering a microphone that
                // refuses on click is worse than not offering one.
                voiceAvailable: voiceStatus.installed === true
                                && voiceStatus.enabled === true
                voiceActive: voiceStatus.state === "listening"

                onSearchActivated: palette.show()
                onNotificationsTriggered: Nav.navigate("notifications")
                onSettingsTriggered: Nav.navigate("settings")
                onVoiceTriggered: App.toggleVoice()
            }

            // Pages are loaded on demand and released when left, so a session
            // that never opens the calendar never pays for it.
            Loader {
                id: pageLoader
                objectName: "pageLoader"
                Layout.fillWidth: true
                Layout.fillHeight: true
                asynchronous: true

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

                // A brief fade on page change; the design's motion language is
                // restrained, so there is no slide or scale.
                opacity: status === Loader.Ready ? 1 : 0
                Behavior on opacity {
                    NumberAnimation {
                        duration: Theme.durationNormal
                        easing.type: Theme.easing
                    }
                }

                LoadingState {
                    anchors.centerIn: parent
                    visible: pageLoader.status === Loader.Loading
                }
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
}
