import QtQuick
import Stc.Theme

/*
 * A switch.
 *
 * NOT SPECIFIED by the supplied design — none of the four screens has one.
 * It follows the design's established language: the primary indigo for "on",
 * the sunken surface for "off", the same 150ms ease as every other state
 * change, and the 2px focus ring the inputs use.
 *
 * `checked` is not toggled internally. The Settings page writes through the
 * bridge and the stored value comes back, so a rejected write must leave the
 * control showing what is actually stored rather than what was clicked.
 */
Item {
    id: root

    property bool checked: false

    // `enabled` is Item's own property, deliberately not redeclared: shadowing
    // it would break the automatic propagation that already disables the mouse
    // area and the key handlers below.

    signal toggled(bool value)

    implicitWidth: 44
    implicitHeight: 24
    activeFocusOnTab: enabled

    Rectangle {
        id: track
        anchors.fill: parent
        radius: height / 2
        antialiasing: true
        opacity: root.enabled ? 1 : 0.5
        color: root.checked ? Theme.primary : Theme.surfaceHover
        border.width: root.checked ? 0 : 1
        border.color: Theme.border

        Behavior on color {
            ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }

        Rectangle {
            id: knob
            width: 18; height: 18
            radius: 9
            antialiasing: true
            y: 3
            x: root.checked ? parent.width - width - 3 : 3
            color: Theme.surfaceCard
            border.width: 1
            border.color: root.checked ? Theme.primary : Theme.border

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
        border.color: Theme.primary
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
