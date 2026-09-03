import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * The top bar: navigation toggle, a context label, the search affordance, and
 * the icon actions. A hairline sits along the bottom — a faint accent seam in
 * Advanced Mode — and the bar itself is the `surface` plane, one step below
 * the cards on the page.
 *
 * `menuVisible` exposes the navigation toggle; the shell turns it on whenever
 * the sidebar is compact or hidden. The search field yields its width before
 * the action icons on narrow windows (the palette is one Ctrl+K away).
 */
Rectangle {
    id: root

    property string title: ""
    property int notificationCount: 0
    property bool voiceActive: false
    property bool voiceAvailable: false
    property bool menuVisible: false

    signal menuTriggered()
    signal searchActivated()
    signal notificationsTriggered()
    signal settingsTriggered()
    signal voiceTriggered()
    signal modeToggleTriggered()

    implicitHeight: Theme.layout.headerHeight
    color: Theme.surface

    // Bottom seam.
    Rectangle {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 1
        gradient: Theme.advanced ? seamGradient : null
        color: Theme.advanced ? "transparent" : Theme.borderSubtle
    }
    Gradient {
        id: seamGradient
        orientation: Gradient.Horizontal
        GradientStop { position: 0.0; color: "transparent" }
        GradientStop { position: 0.5; color: Theme.panelEdge }
        GradientStop { position: 1.0; color: "transparent" }
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: Theme.space.sm
        anchors.rightMargin: Theme.space.lg
        spacing: Theme.space.sm

        IconButton {
            visible: root.menuVisible
            iconName: "menu"
            iconSize: 22
            tooltip: "Toggle navigation"
            onClicked: root.menuTriggered()
            Accessible.name: "Toggle navigation"
        }

        StcText {
            visible: root.title !== "" && root.width >= Theme.layout.breakpointNarrow
            Layout.leftMargin: root.menuVisible ? Theme.space.xs : Theme.space.md
            text: root.title
            variant: "body-md"
            font.weight: Font.DemiBold
            elide: Text.ElideRight
            Layout.maximumWidth: 260
        }

        Item {
            Layout.leftMargin: Theme.space.md
            Layout.preferredWidth: 1
            Layout.preferredHeight: 22
            visible: root.title !== "" && root.width >= Theme.layout.breakpointSm

            Rectangle {
                anchors.centerIn: parent
                width: 1; height: 22
                color: Theme.divider
            }
        }

        SearchBar {
            Layout.maximumWidth: 400
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignVCenter
            Layout.leftMargin: Theme.space.sm
            visible: root.width >= Theme.layout.breakpointSm
            onActivated: root.searchActivated()
        }

        Item { Layout.fillWidth: true }

        // Mode switch — Normal <-> Advanced. The most discoverable place for it
        // in a desktop app; Settings still has the three-way Normal/Advanced/Auto.
        IconButton {
            iconName: Theme.advanced ? "light_mode" : "dark_mode"
            iconColor: Theme.advanced ? Theme.warning : Theme.textMuted
            tooltip: Theme.advanced ? "Switch to Normal Mode" : "Switch to Advanced Mode"
            onClicked: root.modeToggleTriggered()
            Accessible.name: "Toggle Normal and Advanced mode"
        }

        Rectangle {
            Layout.leftMargin: Theme.space.xs
            Layout.rightMargin: Theme.space.xs
            Layout.preferredWidth: 1
            Layout.preferredHeight: 20
            color: Theme.divider
        }

        // Voice toggle — hidden (not disabled) when speech isn't installed.
        IconButton {
            visible: root.voiceAvailable
            iconName: root.voiceActive ? "mic" : "mic_off"
            iconColor: root.voiceActive ? Theme.primary : Theme.textMuted
            tooltip: root.voiceActive ? "Stop listening" : "Start listening"
            onClicked: root.voiceTriggered()

            Rectangle {
                anchors.centerIn: parent
                width: parent.width - 6
                height: width
                radius: width / 2
                color: "transparent"
                border.width: 1
                border.color: Theme.primary
                visible: root.voiceActive
                opacity: 0

                SequentialAnimation on opacity {
                    running: root.voiceActive && !Theme.reducedMotion
                    loops: Animation.Infinite
                    NumberAnimation { to: 0.6; duration: 900; easing.type: Easing.InOutQuad }
                    NumberAnimation { to: 0.0; duration: 900; easing.type: Easing.InOutQuad }
                }
            }
        }

        Item {
            implicitWidth: 36
            implicitHeight: 36

            IconButton {
                anchors.fill: parent
                iconName: "notifications"
                tooltip: "Notifications"
                onClicked: root.notificationsTriggered()
            }

            Rectangle {
                visible: root.notificationCount > 0
                anchors { right: parent.right; top: parent.top; rightMargin: 5; topMargin: 5 }
                width: 9; height: 9
                radius: 4.5
                color: Theme.danger
                border.width: 2
                border.color: Theme.surface
            }
        }

        IconButton {
            iconName: "settings"
            tooltip: "Settings"
            onClicked: root.settingsTriggered()
        }
    }
}
