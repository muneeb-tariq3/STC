import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * The 56px top bar from the design: search on the left, icon actions on the
 * right, a hairline bottom border, and a level-1 surface.
 */
Rectangle {
    id: root

    property string title: ""
    property int notificationCount: 0
    property bool voiceActive: false
    property bool voiceAvailable: false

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
        anchors.leftMargin: Theme.space.lg
        anchors.rightMargin: Theme.space.lg
        spacing: Theme.space.md

        SearchBar {
            Layout.maximumWidth: 420
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignVCenter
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
