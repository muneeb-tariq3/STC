import QtQuick
import QtQuick.Effects
import Stc.Theme

/*
 * One sidebar row.
 *
 * From the design: rounded, icon + label with a 16px gap, active state uses the
 * accent fill with on-accent text, hover uses the raised surface. 150ms.
 *
 * The active row also carries a short accent bar on its leading edge — a solid
 * indent marker in Normal Mode, a lit rail (with a soft glow) in Advanced Mode.
 * The bar is what lets the eye find "where am I" in one glance down the rail.
 */
Item {
    id: root

    property string label: ""
    property string iconName: ""
    property bool active: false
    property bool collapsed: false
    property int badgeCount: 0

    signal triggered()

    implicitHeight: 42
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

        border.width: root.active && Theme.advanced ? 1 : 0
        border.color: Qt.rgba(Theme.navActiveBar.r, Theme.navActiveBar.g,
                              Theme.navActiveBar.b, 0.28)
    }

    // Leading accent bar for the active row.
    Rectangle {
        id: rail
        anchors.verticalCenter: parent.verticalCenter
        x: 0
        width: 3
        height: root.active ? 20 : 0
        radius: 1.5
        antialiasing: true
        color: Theme.navActiveBar

        Behavior on height {
            NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }

        layer.enabled: Theme.glowEnabled && root.active
        layer.effect: MultiEffect {
            shadowEnabled: true
            shadowColor: Theme.navActiveBar
            shadowBlur: 1.0
            shadowVerticalOffset: 0
            shadowHorizontalOffset: 0
        }
    }

    Icon {
        id: icon
        name: root.iconName
        filled: root.active
        size: 20
        anchors.verticalCenter: parent.verticalCenter
        anchors.horizontalCenter: root.collapsed ? parent.horizontalCenter : undefined
        anchors.left: root.collapsed ? undefined : parent.left
        anchors.leftMargin: root.collapsed ? 0 : Theme.space.md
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
        variant: "body-sm"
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
        color: root.active ? Qt.rgba(1, 1, 1, 0.22) : Theme.primary

        StcText {
            id: count
            anchors.centerIn: parent
            text: root.badgeCount > 99 ? "99+" : root.badgeCount
            variant: "label-md"
            font.weight: Font.DemiBold
            color: root.active ? Theme.navActiveText : Theme.textOnPrimary
        }
    }

    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.triggered()
    }

    Accessible.role: Accessible.PageTab
    Accessible.name: root.label
    Accessible.selected: root.active
    Accessible.onPressAction: root.triggered()
}
