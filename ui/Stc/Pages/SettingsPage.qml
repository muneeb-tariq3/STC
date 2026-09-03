import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * Settings.
 *
 * Every control writes through `App.setSetting` and then re-reads what was
 * stored. The settings service validates against a registry, so a rejected
 * value must leave the control showing the value that is actually persisted
 * rather than the one that was clicked — which is why nothing here keeps its
 * own copy of a toggle's state.
 *
 * Several sections describe what STC *can* do to the machine. Those read their
 * capability from the Windows layer, so a switch is never offered for something
 * this machine cannot do, and the reason is stated instead.
 */
PageScaffold {
    id: root

    title: "Settings"
    subtitle: "Preferences, permissions and the state of your machine."

    property var values: ({})
    property var aiStatus: ({})
    property var voiceStatus: ({})
    property var capabilities: ({})
    property var resources: ({})
    property var backupList: []
    property string lastMessage: ""
    property bool lastMessageOk: true

    function refresh() {
        values = App.settings();
        aiStatus = App.aiStatus();
        voiceStatus = App.voiceStatus();
        capabilities = App.systemCapabilities();
        resources = App.resourceStatus();
        backupList = App.backups();
    }

    function value(key, fallback) {
        var v = values[key];
        return v === undefined ? fallback : v;
    }

    function write(key, newValue) {
        App.setSetting(key, newValue);
        values = App.settings();
    }

    Component.onCompleted: refresh()

    Connections {
        target: App
        function onSettingsChanged() { root.values = App.settings(); }
        function onAiStatusChanged(status) { root.aiStatus = status; }
        function onVoiceStatusChanged(status) { root.voiceStatus = status; }
        function onBackupsChanged() { root.backupList = App.backups(); }
        function onMaintenanceFinished(operation, ok, message) {
            root.lastMessage = message;
            root.lastMessageOk = ok;
        }
    }

    // ======================================================================
    // Appearance
    // ======================================================================
    Card {
        Layout.fillWidth: true
        title: "Appearance"
        iconName: "palette"

        Divider { Layout.fillWidth: true }

        SettingRow {
            label: "Mode"
            description: "Normal is a refined light workspace for everyday work. "
                         + "Advanced is a dark, data-forward command centre for power "
                         + "workflows. Auto follows your operating system."

            SegmentedControl {
                implicitWidth: 300
                options: [
                    { value: "light",  label: "Normal" },
                    { value: "dark",   label: "Advanced" },
                    { value: "system", label: "Auto" },
                ]
                value: ThemeCtl.theme
                onSelected: function (v) { ThemeCtl.setTheme(v); }
            }
        }

        SettingRow {
            label: "Reduced motion"
            description: "Turns off animation and card shadows. Enabled automatically "
                         + "on machines with 8 GB or less."

            Toggle {
                checked: ThemeCtl.reducedMotion
                onToggled: function (v) { ThemeCtl.setReducedMotion(v); }
            }
        }

        SettingRow {
            label: "Start page"
            description: "Where Titan Controls opens."

            FormSelect {
                implicitWidth: 200
                options: [
                    { value: "dashboard",  label: "Home" },
                    { value: "tasks",      label: "Tasks" },
                    { value: "projects",   label: "Projects" },
                    { value: "calendar",   label: "Calendar" },
                    { value: "operations", label: "Operations" },
                ]
                value: root.value("ui.start_page", "dashboard")
                onValueChosen: function (v) { root.write("ui.start_page", v); }
            }
        }

        SettingRow {
            label: "Your name"
            description: "Used when STC addresses you. Stays on this machine."

            StcTextField {
                implicitWidth: 220
                placeholderText: "Optional"
                text: root.value("app.user_display_name", "")
                onEditingFinished: root.write("app.user_display_name", text)
            }
        }
    }

    // ======================================================================
    // Local assistant
    // ======================================================================
    Card {
        Layout.fillWidth: true
        title: "Local assistant"
        subtitle: "Understands commands that aren't an exact match. Runs on this machine; nothing is sent anywhere."
        iconName: "neurology"

        Divider { Layout.fillWidth: true }

        RowLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            spacing: Theme.space.md

            Badge {
                label: {
                    switch (root.aiStatus.state) {
                    case "ready":   return "Loaded";
                    case "loading": return "Loading…";
                    case "failed":  return "Unavailable";
                    default:        return root.aiStatus.installed ? "Not loaded" : "Not installed";
                    }
                }
                tone: root.aiStatus.state === "ready" ? "success"
                    : root.aiStatus.state === "failed" ? "danger"
                    : root.aiStatus.installed ? "neutral" : "warning"
            }

            StcText {
                Layout.fillWidth: true
                Layout.preferredWidth: 0
                Layout.minimumWidth: 0
                // Where it runs, not what it is. A user deciding whether to
                // leave this on needs to know it is local and roughly what it
                // costs; the model's name and quantisation are in the log for
                // whoever is actually debugging one.
                text: "On this computer"
                variant: "body-sm"
                muted: true
            }

            StcText {
                text: root.aiStatus.estimatedRamMb
                      ? "~" + root.aiStatus.estimatedRamMb + " MB when loaded" : ""
                variant: "label-md"
                subtle: true
            }
        }

        StcText {
            Layout.fillWidth: true
            visible: !root.aiStatus.installed
            // A packaged install cannot pip-install anything, so it is told
            // where to put the file instead of how to build an environment.
            text: App.isPackaged
                  ? "The language file this needs is not installed. STC works without "
                    + "it — commands still run on the deterministic path. The setup "
                    + "guide explains what to download; it belongs in:\n"
                    + App.modelsDirectory
                  : "The language file this needs is not installed. STC works without "
                    + "it — commands still run on the deterministic path. To add it: "
                    + "pip install llama-cpp-python, then python scripts/fetch_model.py."
            variant: "label-md"
            subtle: true
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }

        StcText {
            Layout.fillWidth: true
            visible: (root.aiStatus.failureReason || "") !== ""
            text: root.aiStatus.failureReason || ""
            variant: "label-md"
            color: Theme.warningText
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }

        SettingRow {
            label: "Use the local assistant"
            description: "When off, only exact typed and spoken patterns are understood."

            Toggle {
                checked: root.value("ai.enabled", true) === true
                onToggled: function (v) { root.write("ai.enabled", v); }
            }
        }

        Divider { Layout.fillWidth: true }

        SettingRow {
            label: "Use Titan"
            // Two switches rather than one, because they cost separately and
            // a user may well want the Assistant's understanding without a
            // conversation partner. Turning this off releases the chat model
            // immediately if it happened to be resident.
            description: "Titan answers questions and suggests approaches. "
                         + "It never carries out actions."

            Toggle {
                objectName: "chatEnabledToggle"
                checked: root.value("chat.enabled", true) === true
                onToggled: function (v) { root.write("chat.enabled", v); }
            }
        }

        SettingRow {
            label: "Unload after"
            description: "Idle time before the model releases its memory. It reloads "
                         + "on the next command that needs it."
            available: root.value("ai.enabled", true) === true

            FormSelect {
                implicitWidth: 180
                options: [
                    { value: 60,   label: "1 minute" },
                    { value: 300,  label: "5 minutes" },
                    { value: 900,  label: "15 minutes" },
                    { value: 1800, label: "30 minutes" },
                    { value: 3600, label: "1 hour" },
                ]
                value: root.value("ai.idle_unload_seconds", 300)
                onValueChosen: function (v) { root.write("ai.idle_unload_seconds", v); }
            }
        }

        SettingRow {
            label: "Model memory"
            description: "Load it now to avoid the pause on your first natural-language "
                         + "command, or release it to reclaim the memory."
            available: root.aiStatus.installed === true
            unavailableReason: "No model file installed."

            StcButton {
                text: "Load now"
                variant: "secondary"
                compact: true
                enabled: root.aiStatus.installed === true
                         && root.aiStatus.state !== "ready"
                         && root.aiStatus.state !== "loading"
                onClicked: App.loadModel()
            }
            StcButton {
                text: "Release"
                variant: "ghost"
                compact: true
                enabled: root.aiStatus.state === "ready"
                onClicked: App.releaseModel()
            }
        }
    }

    // ======================================================================
    // Voice
    // ======================================================================
    Card {
        Layout.fillWidth: true
        title: "Voice"
        subtitle: "Offline speech recognition. Audio never leaves this machine."
        iconName: "mic"

        Divider { Layout.fillWidth: true }

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.md

            Badge {
                label: root.voiceStatus.state === "listening" ? "Listening"
                     : root.voiceStatus.installed ? "Ready" : "Not installed"
                tone: root.voiceStatus.state === "listening" ? "success"
                    : root.voiceStatus.installed ? "neutral" : "warning"
            }

            StcText {
                Layout.fillWidth: true
                text: root.voiceStatus.installed
                      ? "Wake word: “" + (root.voiceStatus.wakeWord || "titan") + "”"
                      : App.isPackaged
                        ? "The speech model is not present. Put "
                          + (root.voiceStatus.modelId || "the Vosk model") + " in:\n"
                          + App.modelsDirectory
                        : "Install vosk, sounddevice and pyttsx3, then place the Vosk "
                          + "model in models/."
                variant: "label-md"
                subtle: true
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }
        }

        SettingRow {
            label: "Voice control"
            description: "Adds the microphone button to the header."
            available: root.voiceStatus.installed === true
            unavailableReason: "Speech recognition is not installed on this machine."

            Toggle {
                checked: root.value("voice.enabled", false) === true
                enabled: root.voiceStatus.installed === true
                onToggled: function (v) { root.write("voice.enabled", v); }
            }
        }

        SettingRow {
            label: "Wake word"
            description: "Listen for “titan” before acting on what follows."
            available: root.value("voice.enabled", false) === true

            Toggle {
                checked: root.value("voice.wake_word_enabled", true) === true
                enabled: root.value("voice.enabled", false) === true
                onToggled: function (v) { root.write("voice.wake_word_enabled", v); }
            }
        }

        SettingRow {
            label: "Spoken replies"
            description: "Read answers aloud when the command was spoken."
            available: root.value("voice.enabled", false) === true

            Toggle {
                checked: root.value("voice.tts_enabled", true) === true
                enabled: root.value("voice.enabled", false) === true
                onToggled: function (v) { root.write("voice.tts_enabled", v); }
            }
        }
    }

    // ======================================================================
    // Windows integration
    // ======================================================================
    Card {
        Layout.fillWidth: true
        title: "Windows"
        subtitle: "What STC is permitted to do to this machine."
        iconName: "desktop_windows"

        Divider { Layout.fillWidth: true }

        SettingRow {
            label: "Launch applications"
            description: "Only applications you have registered under Resources, or "
                         + "that appear in the Start Menu index."

            Toggle {
                checked: root.value("system.allow_app_launch", true) === true
                onToggled: function (v) { root.write("system.allow_app_launch", v); }
            }
        }

        SettingRow {
            label: "Close applications"
            description: "Asks a window to close. STC never force-kills a process."

            Toggle {
                checked: root.value("system.allow_app_close", true) === true
                onToggled: function (v) { root.write("system.allow_app_close", v); }
            }
        }

        SettingRow {
            label: "Search engine"
            description: "Used when you ask STC to search the web."

            FormSelect {
                implicitWidth: 180
                options: [
                    { value: "duckduckgo", label: "DuckDuckGo" },
                    { value: "google",     label: "Google" },
                    { value: "bing",       label: "Bing" },
                ]
                value: root.value("system.search_engine", "duckduckgo")
                onValueChosen: function (v) { root.write("system.search_engine", v); }
            }
        }

        SettingRow {
            label: "Application index"
            description: "A cached scan of the Start Menu, so “open notepad” resolves "
                         + "without searching the disk."

            StcButton {
                text: "Rescan"
                variant: "secondary"
                compact: true
                onClicked: App.refreshApplicationIndex()
            }
        }
    }

    // ======================================================================
    // Web and Deep Search
    // ======================================================================
    Card {
        Layout.fillWidth: true
        title: "Web and Deep Search"
        subtitle: "Reads public pages in a headless guest browser — no profile, no "
                  + "cookies, no logins, and no model. Only “Open Source” uses your "
                  + "own browser."
        iconName: "travel_explore"

        Divider { Layout.fillWidth: true }

        SettingRow {
            label: "Search the web"
            description: "Turns the Web and Deep modes of the Search page off entirely. "
                         + "Searching inside Titan Controls is unaffected."

            Toggle {
                checked: root.value("research.enabled", true) === true
                onToggled: function (v) { root.write("research.enabled", v); }
            }
        }

        SettingRow {
            label: "Pages read in a Deep Search"
            description: "The expensive half of a search. Fewer pages is faster and "
                         + "lighter; more pages finds more."

            FormSelect {
                implicitWidth: 140
                options: [
                    { value: 4,  label: "4 pages" },
                    { value: 6,  label: "6 pages" },
                    { value: 10, label: "10 pages" },
                    { value: 14, label: "14 pages" },
                ]
                value: root.value("research.deep_max_pages", 10)
                onValueChosen: function (v) { root.write("research.deep_max_pages", v); }
            }
        }

        SettingRow {
            label: "Close the search browser after"
            description: "An idle guest browser is a few hundred megabytes doing "
                         + "nothing. It reopens in about a second."

            FormSelect {
                implicitWidth: 160
                options: [
                    { value: 60,  label: "1 minute" },
                    { value: 120, label: "2 minutes" },
                    { value: 300, label: "5 minutes" },
                    { value: 900, label: "15 minutes" },
                ]
                value: root.value("research.browser_idle_seconds", 120)
                onValueChosen: function (v) {
                    root.write("research.browser_idle_seconds", v);
                }
            }
        }

        SettingRow {
            label: "Search browser"
            description: Research.status().browserInstalled
                         ? "Installed. Started on the first search and closed when idle."
                         : "Not installed. Run: pip install playwright, then "
                           + "python -m playwright install chromium"

            StcButton {
                text: "Close it now"
                variant: "secondary"
                compact: true
                enabled: Research.status().browserOpen === true
                onClicked: Research.releaseBrowser()
            }
        }

        SettingRow {
            label: "Search cache"
            description: "Recent results and read pages, kept briefly so refining a "
                         + "query does not re-read the web. Bounded by age and size."

            StcButton {
                text: "Clear cache"
                variant: "secondary"
                compact: true
                onClicked: Research.clearCache()
            }
        }
    }

    // ======================================================================
    // Notifications
    // ======================================================================
    Card {
        Layout.fillWidth: true
        title: "Notifications"
        iconName: "notifications"

        Divider { Layout.fillWidth: true }

        SettingRow {
            label: "Reminders and alerts"
            description: "Calendar reminders you set, and tasks dated today."

            Toggle {
                checked: root.value("notifications.enabled", true) === true
                onToggled: function (v) { root.write("notifications.enabled", v); }
            }
        }

        SettingRow {
            label: "Remind me early"
            description: "How far ahead of a calendar reminder to speak up."
            available: root.value("notifications.enabled", true) === true

            FormSelect {
                implicitWidth: 180
                options: [
                    { value: 0,  label: "On time" },
                    { value: 5,  label: "5 minutes" },
                    { value: 10, label: "10 minutes" },
                    { value: 30, label: "30 minutes" },
                    { value: 60, label: "1 hour" },
                ]
                value: root.value("notifications.reminder_lead_minutes", 10)
                onValueChosen: function (v) {
                    root.write("notifications.reminder_lead_minutes", v);
                }
            }
        }
    }

    // ======================================================================
    // Data
    // ======================================================================
    Card {
        Layout.fillWidth: true
        title: "Your data"
        subtitle: App.dataDirectory
        iconName: "database"

        Divider { Layout.fillWidth: true }

        SettingRow {
            label: "Keep activity for"
            description: "Older entries are removed at startup."

            FormSelect {
                implicitWidth: 180
                options: [
                    { value: 30,   label: "30 days" },
                    { value: 90,   label: "90 days" },
                    { value: 180,  label: "6 months" },
                    { value: 365,  label: "1 year" },
                    { value: 3650, label: "Forever" },
                ]
                value: root.value("data.activity_retention_days", 180)
                onValueChosen: function (v) { root.write("data.activity_retention_days", v); }
            }
        }

        SettingRow {
            label: "Automatic backups"
            description: "One snapshot a day, kept for the last ten."

            Toggle {
                checked: root.value("data.autobackup_enabled", true) === true
                onToggled: function (v) { root.write("data.autobackup_enabled", v); }
            }
        }

        SettingRow {
            label: "Backup and export"
            description: "A backup is an exact copy of the database. An export is "
                         + "portable JSON you can read and re-import anywhere."

            StcButton {
                text: "Back up now"
                variant: "secondary"
                compact: true
                onClicked: App.createBackup()
            }
            StcButton {
                text: "Export"
                variant: "ghost"
                compact: true
                onClicked: App.exportData()
            }
        }

        StcText {
            Layout.fillWidth: true
            text: root.lastMessage
            variant: "label-md"
            color: root.lastMessageOk ? Theme.successText : Theme.dangerText
            visible: text !== ""
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }

        // --- backups list ---
        StcText {
            Layout.fillWidth: true
            Layout.topMargin: Theme.space.sm
            text: "Recent backups"
            variant: "label-md"
            muted: true
            visible: root.backupList.length > 0
        }

        Repeater {
            model: root.backupList.slice(0, 5)

            RowLayout {
                id: backupRow
                required property var modelData

                Layout.fillWidth: true
                spacing: Theme.space.md

                Icon { name: "database"; size: 16; color: Theme.textSubtle }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0

                    StcText {
                        Layout.fillWidth: true
                        text: backupRow.modelData.name || ""
                        variant: "body-sm"
                    }
                    StcText {
                        Layout.fillWidth: true
                        text: (backupRow.modelData.createdAt || "").replace("T", " ")
                              + " · " + Math.round((backupRow.modelData.sizeBytes || 0) / 1024)
                              + " KB"
                        variant: "label-md"
                        subtle: true
                    }
                }

                StcButton {
                    text: "Restore"
                    variant: "ghost"
                    compact: true
                    onClicked: root.askRestore(backupRow.modelData)
                }
            }
        }

        StcText {
            Layout.fillWidth: true
            visible: root.backupList.length === 0
            text: "No backups yet."
            variant: "label-md"
            subtle: true
        }
    }

    // ======================================================================
    // This machine
    // ======================================================================
    Card {
        Layout.fillWidth: true
        title: "This machine"
        subtitle: App.appName + " " + App.version
        iconName: "memory"

        Divider { Layout.fillWidth: true }

        GridLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: parent.width
            columns: root.width > 900 ? 4 : (root.width > 480 ? 2 : 1)
            columnSpacing: Theme.space.lg
            rowSpacing: Theme.space.md

            Repeater {
                model: [
                    { label: "Memory in use by STC",
                      value: (root.resources.processRamMb || 0) + " MB" },
                    { label: "Free memory",
                      value: (root.resources.availableRamMb || 0) + " MB" },
                    { label: "Cores",
                      value: (root.resources.physicalCores || 0) + " physical" },
                    { label: "Mode",
                      value: root.resources.mode || "unknown" },
                ]

                ColumnLayout {
                    id: statCell
                    required property var modelData
                    spacing: 0

                    StcText {
                        text: statCell.modelData.label
                        variant: "label-md"
                        subtle: true
                    }
                    StcText {
                        text: statCell.modelData.value
                        variant: "body-md"
                        font.weight: Font.Medium
                    }
                }
            }
        }

        StcButton {
            Layout.alignment: Qt.AlignLeft
            text: "Refresh"
            variant: "ghost"
            compact: true
            onClicked: root.refresh()
        }
    }

    // ======================================================================
    // Restore confirmation
    // ======================================================================

    property var pendingRestore: null

    function askRestore(backup) {
        pendingRestore = backup;
        restoreConfirm.ask(
            backup.name,
            "This replaces everything currently stored with the contents of that "
            + "backup. A copy of your current data is saved first, so this is "
            + "itself undoable."
        );
    }

    overlays: [
        ConfirmDialog {
            id: restoreConfirm
            title: "Restore this backup?"
            confirmText: "Restore"

            onConfirmed: {
                if (root.pendingRestore)
                    App.restoreBackup(root.pendingRestore.path);
                restoreConfirm.close();
                root.pendingRestore = null;
            }
            onCancelled: { restoreConfirm.close(); root.pendingRestore = null; }
        }
    ]
}
