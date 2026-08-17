import QtQuick
import Stc.Theme

/*
 * One sidebar row.
 *
 * From the design: 8px radius, icon + label with 16px gap, active state uses
 * the primary-container fill with on-primary-container text, hover uses
 * surface-container-high. Transitions are 150ms.
 */
Item {
    id: root

    property string label: ""
    property string iconName: ""
    property bool active: false
    property bool collapsed: false
    property int badgeCount: 0

    signal triggered()

    implicitHeight: 40
    implicitWidth: 200

    Rectangle {
        id: fill
        anchors.fill: parent
        radius: Theme.radius.base
        antialiasing: true
        color: root.active ? Theme.navActiveFill
             : mouse.containsMouse ? Theme.surfaceHover
             : "transparent"

        Behavior on color {
            ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }
    }

    Icon {
        id: icon
        name: root.iconName
        filled: root.active
        size: 20
        anchors.left: parent.left
        anchors.leftMargin: Theme.space.md
        anchors.verticalCenter: parent.verticalCenter
        color: root.active ? Theme.navActiveText
             : mouse.containsMouse ? Theme.text
             : Theme.textMuted
    }

    StcText {
        anchors.left: icon.right
        anchors.leftMargin: Theme.space.md
        anchors.right: badge.visible ? badge.left : parent.right
        anchors.rightMargin: Theme.space.sm
        anchors.verticalCenter: parent.verticalCenter
        visible: !root.collapsed
        opacity: root.collapsed ? 0 : 1

        text: root.label
        variant: "label-md"
        font.pixelSize: Theme.type.bodySm.size
        font.weight: root.active ? Font.DemiBold : Font.Medium
        color: root.active ? Theme.navActiveText
             : mouse.containsMouse ? Theme.text
             : Theme.textMuted

        Behavior on opacity {
            NumberAnimation { duration: Theme.durationNormal }
        }
    }

    Rectangle {
        id: badge
        visible: root.badgeCount > 0 && !root.collapsed
        anchors.right: parent.right
        anchors.rightMargin: Theme.space.sm
        anchors.verticalCenter: parent.verticalCenter
        width: Math.max(20, count.implicitWidth + Theme.space.sm)
        height: 20
        radius: height / 2
        color: root.active ? Qt.rgba(1, 1, 1, 0.24) : Theme.primary

        StcText {
            id: count
            anchors.centerIn: parent
            text: root.badgeCount > 99 ? "99+" : root.badgeCount
            variant: "label-md"
            color: Theme.textOnPrimary
        }
    }

    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.triggered()
    }

    // Accessibility: the sidebar is the primary navigation, so each row must
    // be reachable and announced.
    Accessible.role: Accessible.PageTab
    Accessible.name: root.label
    Accessible.selected: root.active
    Accessible.onPressAction: root.triggered()
}
