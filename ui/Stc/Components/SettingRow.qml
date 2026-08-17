import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * One preference: a label and its explanation on the left, the control on the
 * right.
 *
 * The explanation is not optional decoration. Several of STC's settings grant
 * the application power over the machine ("Allow launching applications"), and
 * a switch with no stated consequence is not informed consent.
 *
 * The control is supplied by the caller as the default child, so this component
 * knows nothing about toggles, selects or buttons.
 */
RowLayout {
    id: root

    property string label: ""
    property string description: ""
    property bool available: true
    property string unavailableReason: ""

    default property alias control: controlSlot.data

    Layout.fillWidth: true
    spacing: Theme.space.lg

    ColumnLayout {
        Layout.fillWidth: true
        spacing: 2

        StcText {
            Layout.fillWidth: true
            text: root.label
            variant: "body-sm"
            font.weight: Font.Medium
            color: root.available ? Theme.text : Theme.textMuted
        }

        StcText {
            Layout.fillWidth: true
            text: root.available || root.unavailableReason === ""
                  ? root.description : root.unavailableReason
            variant: "label-md"
            color: root.available ? Theme.textSubtle : Theme.warningText
            visible: text !== ""
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }
    }

    RowLayout {
        id: controlSlot
        Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
        spacing: Theme.space.sm
    }
}
