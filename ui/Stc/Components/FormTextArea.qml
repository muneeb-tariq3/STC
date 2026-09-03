import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Stc.Theme

/* A labelled multi-line input, matching FormField's anatomy. */
ColumnLayout {
    id: root

    property string label: ""
    property alias text: area.text
    property string placeholder: ""
    property string hint: ""
    property string error: ""
    property int minimumLines: 3

    function focusField() { area.forceActiveFocus(); }

    Layout.fillWidth: true
    spacing: Theme.space.xs

    StcText {
        text: root.label
        variant: "label-md"
        muted: true
    }

    Rectangle {
        Layout.fillWidth: true
        Layout.preferredHeight: Math.max(
            root.minimumLines * Theme.type.bodySm.lineHeight + Theme.space.md * 2,
            area.implicitHeight + Theme.space.md * 2)
        radius: Theme.radius.base
        color: Theme.surfaceInput
        border.width: area.activeFocus || root.error !== "" ? 2 : 1
        border.color: root.error !== "" ? Theme.danger
                    : area.activeFocus ? Theme.primary
                    : areaHover.hovered ? Theme.borderStrong
                    : Theme.border
        antialiasing: true

        HoverHandler { id: areaHover }

        Behavior on border.color {
            ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }

        ScrollView {
            anchors.fill: parent
            anchors.margins: Theme.space.md
            clip: true

            TextArea {
                id: area
                wrapMode: TextArea.Wrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.type.bodySm.size
                color: Theme.text
                placeholderText: root.placeholder
                placeholderTextColor: Theme.textSubtle
                selectionColor: Theme.primary
                selectedTextColor: Theme.textOnPrimary
                background: null
                padding: 0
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
