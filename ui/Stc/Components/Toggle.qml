import QtQuick
import QtQuick.Effects
import Stc.Theme

/*
 * A switch. `checked` is never toggled internally — the Settings page writes
 * through the bridge and the stored value comes back, so a rejected write
 * leaves the control showing what is actually stored.
 *
 * `enabled` is Item's own property, deliberately not redeclared: shadowing it
 * would break the automatic propagation that already disables the mouse area
 * and the key handlers.
 */
Item {
    id: root

    property bool checked: false

    signal toggled(bool value)

    implicitWidth: 46
    implicitHeight: 26
    activeFocusOnTab: enabled

    Rectangle {
        id: track
        anchors.fill: parent
        radius: height / 2
        antialiasing: true
        opacity: root.enabled ? 1 : 0.5
        color: root.checked ? Theme.primary : Theme.surfaceSunken
        border.width: root.checked ? 0 : 1
        border.color: Theme.border

        Behavior on color {
            ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }

        layer.enabled: Theme.glowEnabled && root.checked && root.enabled
        layer.effect: MultiEffect {
            shadowEnabled: true
            shadowColor: Theme.primary
            shadowBlur: 0.7
            shadowVerticalOffset: 0
        }

        Rectangle {
            id: knob
            width: 20; height: 20
            radius: 10
            antialiasing: true
            y: 3
            x: root.checked ? parent.width - width - 3 : 3
            color: root.checked ? Theme.textOnPrimary : Theme.surfaceCard
            border.width: root.checked ? 0 : 1
            border.color: Theme.border

            Behavior on x {
                NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
            }
        }
    }

    Rectangle {
        anchors.fill: parent
        anchors.margins: -3
        radius: height / 2
        color: "transparent"
        border.width: 2
        border.color: Theme.focusRing
        visible: root.activeFocus
    }

    MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: root.toggled(!root.checked)
    }

    Keys.onSpacePressed: root.toggled(!root.checked)
    Keys.onReturnPressed: root.toggled(!root.checked)

    Accessible.role: Accessible.CheckBox
    Accessible.checked: root.checked
    Accessible.onToggleAction: if (root.enabled) root.toggled(!root.checked)
}
