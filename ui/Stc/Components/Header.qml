import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * The 56px top bar from the design: navigation toggle, search on the left,
 * icon actions on the right, a hairline bottom border, and a level-1 surface.
 *
 * `menuVisible` exposes the navigation toggle. The shell turns it on whenever
 * the sidebar is compact or hidden, so the drawer is reachable at every width
 * below the full rail.
 *
 * The search field is a shortcut to the command palette, and the palette is
 * one Ctrl+K away, so on narrow windows the field yields its width rather than
 * crushing the action icons beside it.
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

    implicitHeight: Theme.layout.headerHeight
    color: Theme.surface

    Rectangle {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 1
        color: Theme.borderSubtle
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

        SearchBar {
            Layout.maximumWidth: 420
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignVCenter
            Layout.leftMargin: root.menuVisible ? Theme.space.xs : Theme.space.md
            visible: root.width >= Theme.layout.breakpointSm
            onActivated: root.searchActivated()
        }

        Item { Layout.fillWidth: true }

        // Voice toggle. Hidden entirely rather than disabled when the speech
        // model isn't installed — a permanently dead control is noise.
        IconButton {
            visible: root.voiceAvailable
            iconName: root.voiceActive ? "mic" : "mic_off"
            iconColor: root.voiceActive ? Theme.primary : Theme.textMuted
            tooltip: root.voiceActive ? "Stop listening" : "Start listening"
            onClicked: root.voiceTriggered()

            // A slow pulse while listening; suppressed under reduced motion.
            SequentialAnimation on opacity {
                running: root.voiceActive && !Theme.reducedMotion
                loops: Animation.Infinite
                NumberAnimation { to: 0.55; duration: 900; easing.type: Easing.InOutQuad }
                NumberAnimation { to: 1.0; duration: 900; easing.type: Easing.InOutQuad }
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
                anchors { right: parent.right; top: parent.top; rightMargin: 4; topMargin: 4 }
                width: 8; height: 8
                radius: 4
                color: Theme.danger
            }
        }

        IconButton {
            iconName: "settings"
            tooltip: "Settings"
            onClicked: root.settingsTriggered()
        }
    }
}
