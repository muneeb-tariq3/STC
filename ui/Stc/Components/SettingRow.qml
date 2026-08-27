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
 *
 * On narrow windows the control drops below the text instead of fighting it
 * for the same row; the two never overlap or clip.
 */
GridLayout {
    id: root

    property string label: ""
    property string description: ""
    property bool available: true
    property string unavailableReason: ""

    default property alias control: controlSlot.data

    readonly property bool _stacked: width < Theme.layout.breakpointSm

    Layout.fillWidth: true
    // Qt Quick Layouts computes this row's minimum width once, from the
    // control's unwrapped natural size (a ComboBox's widest option, say),
    // and does not re-derive it on a later resize -- `maximumWidth` is a
    // hard clamp it does re-apply every pass. See Card.qml's header for the
    // full account and tests/pages/test_every_page_layout.py.
    Layout.preferredWidth: 0
    Layout.minimumWidth: 0
    Layout.maximumWidth: parent ? parent.width : implicitWidth
    columns: _stacked ? 1 : 2
    columnSpacing: Theme.space.lg
    rowSpacing: Theme.space.sm

    ColumnLayout {
        Layout.fillWidth: true
        Layout.preferredWidth: 0
        Layout.minimumWidth: 0
        Layout.column: 0
        Layout.row: 0
        spacing: 2

        StcText {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            text: root.label
            variant: "body-sm"
            font.weight: Font.Medium
            color: root.available ? Theme.text : Theme.textMuted
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }

        StcText {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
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
        Layout.column: root._stacked ? 0 : 1
        Layout.row: root._stacked ? 1 : 0
        Layout.fillWidth: root._stacked
        Layout.preferredWidth: 0
        Layout.minimumWidth: 0
        Layout.alignment: root._stacked
                          ? Qt.AlignLeft : Qt.AlignRight | Qt.AlignVCenter
        spacing: Theme.space.sm
    }
}
