import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * A date field with shortcut chips.
 *
 * Typing `2026-08-14` works, but almost nobody wants to. The chips cover what
 * people actually pick — today, tomorrow, next week — which is the same
 * vocabulary the voice normalizer understands, so the two input routes agree.
 *
 * The value is always ISO `YYYY-MM-DD` or empty; Python never receives a
 * localised string it would have to guess at.
 */
ColumnLayout {
    id: root

    property string label: "Date"
    property string value: ""
    property string hint: ""
    property string error: ""
    property bool required: false
    property bool showChips: true

    function focusField() { field.focusField(); }

    function _iso(daysFromToday) {
        var d = new Date();
        d.setDate(d.getDate() + daysFromToday);
        return Qt.formatDate(d, "yyyy-MM-dd");
    }

    readonly property string _todayIso: _iso(0)

    Layout.fillWidth: true
    spacing: Theme.space.xs

    FormField {
        id: field
        Layout.fillWidth: true
        label: root.label
        required: root.required
        placeholder: "YYYY-MM-DD"
        iconName: "calendar_month"
        text: root.value
        error: root.error
        hint: root.hint
        maximumLength: 10
        onTextChanged: root.value = text
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: Theme.space.xs
        visible: root.showChips

        Repeater {
            model: [
                { label: "Today",     days: 0 },
                { label: "Tomorrow",  days: 1 },
                { label: "Next week", days: 7 },
            ]

            Rectangle {
                id: chip
                readonly property string iso: root._iso(modelData.days)
                readonly property bool selected: root.value === iso

                implicitWidth: chipLabel.implicitWidth + Theme.space.md
                implicitHeight: 26
                radius: Theme.radius.pill
                color: selected ? Theme.primarySoft
                     : chipMouse.containsMouse ? Theme.surfaceHover
                     : "transparent"
                border.width: 1
                border.color: selected ? Theme.primary : Theme.border
                antialiasing: true

                Behavior on color {
                    ColorAnimation { duration: Theme.durationFast; easing.type: Theme.easing }
                }

                StcText {
                    id: chipLabel
                    anchors.centerIn: parent
                    text: modelData.label
                    variant: "label-md"
                    color: chip.selected ? Theme.textOnPrimarySoft : Theme.textMuted
                }

                MouseArea {
                    id: chipMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    // Tapping the active chip clears the date, so a date set by
                    // accident is one click to undo.
                    onClicked: root.value = chip.selected ? "" : chip.iso
                }
            }
        }

        Item { Layout.fillWidth: true }

        StcText {
            text: "Clear"
            variant: "label-md"
            color: clearMouse.containsMouse ? Theme.primary : Theme.textSubtle
            visible: root.value !== ""

            MouseArea {
                id: clearMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.value = ""
            }
        }
    }
}
