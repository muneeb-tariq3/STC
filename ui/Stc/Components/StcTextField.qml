import QtQuick
import QtQuick.Controls.Basic
import Stc.Theme

/*
 * Input field, per the design system: minimum 40px height, a subtle inset
 * shadow for the "hollow field" effect, and a 2px indigo border on focus.
 *
 * The inset shadow is rendered as a 1px top highlight line rather than a real
 * inner shadow — visually equivalent at this subtlety, and free.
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

    background: Rectangle {
        radius: Theme.radius.base
        color: Theme.surfaceCard
        border.width: root.activeFocus ? 2 : 1
        border.color: root.activeFocus ? Theme.primary : Theme.border
        antialiasing: true

        Behavior on border.color {
            ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }

        // "Hollow field" inset hint.
        Rectangle {
            anchors { left: parent.left; right: parent.right; top: parent.top }
            anchors.margins: 1
            height: 1
            color: Qt.rgba(0, 0, 0, 0.02)
            visible: !root.activeFocus
        }
    }

    Icon {
        name: root.iconName
        visible: root.iconName !== ""
        size: 20
        color: root.activeFocus ? Theme.primary : Theme.textSubtle
        anchors.left: parent.left
        anchors.leftMargin: Theme.space.md
        anchors.verticalCenter: parent.verticalCenter
        Behavior on color {
            ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }
    }

    // The design shows a ⌘K-style key hint on the right of the search field.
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
