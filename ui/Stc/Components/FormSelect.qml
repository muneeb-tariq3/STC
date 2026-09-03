import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Stc.Theme

/*
 * A labelled dropdown.
 *
 * `options` is a list of `{ value, label }`. Selection is exposed as `value`
 * rather than an index, so a caller never has to track list positions — and a
 * value that isn't in the list leaves the control on its placeholder rather
 * than silently selecting the first entry.
 */
ColumnLayout {
    id: root

    property string label: ""
    property var options: []
    property var value: null
    property string placeholder: "Select…"
    property string hint: ""
    property string error: ""

    signal valueChosen(var value)

    function focusField() { box.forceActiveFocus(); }

    readonly property int _index: {
        for (var i = 0; i < options.length; ++i)
            if (options[i].value === value)
                return i;
        return -1;
    }

    Layout.fillWidth: true
    Layout.preferredWidth: 0
    Layout.minimumWidth: 0
    spacing: Theme.space.xs

    StcText {
        text: root.label
        variant: "label-md"
        muted: true
    }

    ComboBox {
        id: box
        Layout.fillWidth: true
        Layout.preferredWidth: 0
        Layout.minimumWidth: 0
        implicitHeight: Theme.layout.controlHeight
        model: root.options
        textRole: "label"
        valueRole: "value"
        currentIndex: root._index

        onActivated: function (index) {
            root.value = root.options[index].value;
            root.valueChosen(root.value);
        }

        background: Rectangle {
            radius: Theme.radius.base
            color: Theme.surfaceInput
            border.width: box.activeFocus || root.error !== "" ? 2 : 1
            border.color: root.error !== "" ? Theme.danger
                        : box.activeFocus ? Theme.primary
                        : box.hovered ? Theme.borderStrong
                        : Theme.border
            antialiasing: true
            Behavior on border.color {
                ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
            }
        }

        contentItem: StcText {
            leftPadding: Theme.space.md
            rightPadding: Theme.space.xl
            verticalAlignment: Text.AlignVCenter
            text: root._index >= 0 ? root.options[root._index].label : root.placeholder
            variant: "body-sm"
            muted: root._index < 0
        }

        indicator: Icon {
            name: "expand_more"
            size: 20
            anchors.right: parent.right
            anchors.rightMargin: Theme.space.sm
            anchors.verticalCenter: parent.verticalCenter
            color: Theme.textMuted
            rotation: box.popup.visible ? 180 : 0
            Behavior on rotation {
                NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
            }
        }

        popup: Popup {
            // Above every dialog. A ComboBox popup is parented to the same
            // window overlay as the modals, and defaults to z 0 — while
            // FormDialog sits at 300 and ConfirmDialog at 320. Left alone the
            // list opens *underneath* the panel that contains it, so every
            // dropdown inside a form looks like a control that does nothing
            // when clicked. It is drawn, sized and populated correctly; it is
            // simply behind an opaque surface.
            z: 400

            y: box.height + 4
            width: box.width
            implicitHeight: Math.min(contentItem.implicitHeight + 8, 260)
            padding: 4

            // The popup is a Layer-3 surface, like every other floating panel.
            background: Surface {
                elevation: 3
                radius: Theme.radius.base
                borderColor: Theme.border
            }

            enter: Transition {
                NumberAnimation {
                    property: "opacity"; from: 0; to: 1
                    duration: Theme.durationFast; easing.type: Theme.easing
                }
            }
            exit: Transition {
                NumberAnimation {
                    property: "opacity"; from: 1; to: 0
                    duration: Theme.durationFast; easing.type: Theme.easing
                }
            }

            contentItem: ListView {
                clip: true
                implicitHeight: contentHeight
                model: box.popup.visible ? box.delegateModel : null
                boundsBehavior: Flickable.StopAtBounds
                ScrollIndicator.vertical: ScrollIndicator {}
            }
        }

        delegate: ItemDelegate {
            width: box.width - 8
            height: 34

            background: Rectangle {
                radius: Theme.radius.sm
                color: highlighted ? Theme.surfaceHover : "transparent"
                Behavior on color { ColorAnimation { duration: Theme.durationFast } }
            }

            contentItem: StcText {
                leftPadding: Theme.space.sm
                verticalAlignment: Text.AlignVCenter
                text: modelData.label
                variant: "body-sm"
                color: index === box.currentIndex ? Theme.primary : Theme.text
                font.weight: index === box.currentIndex ? Font.Medium : Font.Normal
            }

            highlighted: box.highlightedIndex === index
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
