import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * A labelled single-line input.
 *
 * Every form field in STC shares this anatomy: a `label-md` label, the control,
 * and a reserved line beneath for a hint or an inline error. Reserving the line
 * means validation feedback never shifts the layout.
 */
ColumnLayout {
    id: root

    property string label: ""
    property alias text: field.text
    property alias placeholder: field.placeholderText
    property string hint: ""
    property string error: ""
    property bool required: false
    property alias iconName: field.iconName
    property alias echoMode: field.echoMode
    property alias maximumLength: field.maximumLength
    property alias readOnly: field.readOnly

    signal accepted()

    function focusField() { field.forceActiveFocus(); }

    Layout.fillWidth: true
    spacing: Theme.space.xs

    RowLayout {
        Layout.fillWidth: true
        spacing: 2

        StcText {
            text: root.label
            variant: "label-md"
            muted: true
        }
        StcText {
            text: "*"
            variant: "label-md"
            color: Theme.danger
            visible: root.required
        }
        Item { Layout.fillWidth: true }
    }

    StcTextField {
        id: field
        Layout.fillWidth: true
        onAccepted: root.accepted()

        // The error state borrows the focus treatment's weight so a problem is
        // as visible as the cursor position.
        background: Rectangle {
            radius: Theme.radius.base
            color: Theme.surfaceInput
            border.width: field.activeFocus || root.error !== "" ? 2 : 1
            border.color: root.error !== "" ? Theme.danger
                        : field.activeFocus ? Theme.primary
                        : field.hovered ? Theme.borderStrong
                        : Theme.border
            antialiasing: true

            Behavior on border.color {
                ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
            }
        }
    }

    StcText {
        Layout.fillWidth: true
        text: root.error !== "" ? root.error : root.hint
        variant: "label-md"
        color: root.error !== "" ? Theme.dangerText : Theme.textSubtle
        visible: text !== ""
        wrapMode: Text.WordWrap
        elide: Text.ElideNone
    }
}
