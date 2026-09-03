import QtQuick
import QtQuick.Controls.Basic
import Stc.Theme

/*
 * Input field: 40px min height, a quietly recessed surface, and a 2px accent
 * border on focus. In Advanced Mode the focused border also carries a faint
 * accent halo so an active field reads at a glance on a dark canvas.
 *
 * The recess is a 1px top inner-shade rather than a real inset shadow —
 * visually equivalent at this subtlety, and free.
 */
TextField {
    id: root

    property string iconName: ""
    property string trailingText: ""

    implicitHeight: Theme.layout.controlHeight
    leftPadding: iconName !== "" ? 38 : Theme.space.md
    rightPadding: trailingText !== "" ? 52 : Theme.space.md
    topPadding: 0
    bottomPadding: 0

    font.family: Theme.fontFamily
    font.pixelSize: Theme.type.bodySm.size
    color: Theme.text
    placeholderTextColor: Theme.textSubtle
    selectionColor: Theme.primary
    selectedTextColor: Theme.textOnPrimary
    verticalAlignment: TextInput.AlignVCenter
    persistentSelection: true

    background: Rectangle {
        radius: Theme.radius.base
        color: root.enabled ? Theme.surfaceInput : Theme.disabledFill
        border.width: root.activeFocus ? 2 : 1
        border.color: root.activeFocus ? Theme.primary
                    : root.hovered ? Theme.borderStrong
                    : Theme.border
        antialiasing: true

        Behavior on border.color {
            ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }

        // Advanced-Mode focus halo.
        Rectangle {
            anchors.fill: parent
            anchors.margins: -3
            radius: parent.radius + 3
            color: "transparent"
            border.width: 2
            border.color: Theme.primary
            opacity: root.activeFocus && Theme.glowEnabled ? 0.35 : 0
            visible: opacity > 0
            Behavior on opacity {
                NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
            }
        }

        // "Recessed field" inner top shade.
        Rectangle {
            anchors { left: parent.left; right: parent.right; top: parent.top }
            anchors.margins: 1
            height: 1
            color: Qt.rgba(0, 0, 0, Theme.advanced ? 0.25 : 0.03)
            visible: !root.activeFocus
        }
    }

    Icon {
        name: root.iconName
        visible: root.iconName !== ""
        size: 18
        color: root.activeFocus ? Theme.primary : Theme.textSubtle
        anchors.left: parent.left
        anchors.leftMargin: Theme.space.md
        anchors.verticalCenter: parent.verticalCenter
    }

    // A key-hint chip on the right of the search field (⌘K-style).
    Rectangle {
        visible: root.trailingText !== "" && root.text === ""
        anchors.right: parent.right
        anchors.rightMargin: Theme.space.sm
        anchors.verticalCenter: parent.verticalCenter
        width: hint.implicitWidth + Theme.space.md
        height: 22
        radius: Theme.radius.sm
        color: Theme.surfaceHover
        border.width: 1
        border.color: Theme.border

        StcText {
            id: hint
            anchors.centerIn: parent
            text: root.trailingText
            variant: "label-md"
            subtle: true
        }
    }
}
