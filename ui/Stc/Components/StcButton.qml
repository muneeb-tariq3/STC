import QtQuick
import QtQuick.Controls.Basic
import Stc.Theme

/*
 * Buttons, per the design system:
 *
 *   Primary   — indigo fill, white text, subtle inner light border for a
 *               tactile "pressed" look.
 *   Secondary — white fill, soft slate border, deep slate text.
 *   Ghost     — no fill until hovered. Used in toolbars and card headers.
 *   Danger    — destructive confirmation only.
 *
 * Interaction follows the design's micro-interaction rule: 150ms ease-in-out
 * on hover, scale to 0.98 on press.
 */
Button {
    id: root

    /* primary | secondary | ghost | danger */
    property string variant: "primary"
    property string iconName: ""
    property bool compact: false

    readonly property bool _isPrimary: variant === "primary"
    readonly property bool _isDanger: variant === "danger"
    readonly property bool _isGhost: variant === "ghost"

    implicitHeight: compact ? 32 : Theme.layout.controlHeight
    implicitWidth: contentRow.implicitWidth + (compact ? Theme.space.md : Theme.space.lg) * 2
    padding: 0
    hoverEnabled: true
    font.family: Theme.fontFamily

    scale: pressed ? Theme.pressScale : 1.0
    Behavior on scale {
        NumberAnimation { duration: Theme.durationFast; easing.type: Theme.easing }
    }

    background: Rectangle {
        radius: Theme.radius.base
        antialiasing: true

        color: {
            if (!root.enabled)
                return root._isGhost ? "transparent" : Theme.surfaceHover;
            if (root._isPrimary)
                return root.hovered ? Theme.primaryHover : Theme.primary;
            if (root._isDanger)
                return root.hovered ? Qt.lighter(Theme.danger, 1.08) : Theme.danger;
            if (root._isGhost)
                return root.hovered ? Theme.surfaceHover : "transparent";
            return root.hovered ? Theme.surfaceHover : Theme.surfaceCard;
        }

        border.width: root._isPrimary || root._isDanger || root._isGhost ? 0 : 1
        border.color: Theme.border

        Behavior on color {
            ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }

        // The design's "subtle 1px inner light border" on primary buttons.
        Rectangle {
            anchors.fill: parent
            anchors.margins: 1
            radius: parent.radius - 1
            color: "transparent"
            visible: (root._isPrimary || root._isDanger) && root.enabled
            border.width: 1
            border.color: Qt.rgba(1, 1, 1, 0.12)
        }
    }

    contentItem: Item {
        implicitWidth: contentRow.implicitWidth
        implicitHeight: contentRow.implicitHeight

        Row {
            id: contentRow
            anchors.centerIn: parent
            spacing: Theme.space.sm

            Icon {
                name: root.iconName
                visible: root.iconName !== ""
                size: 18
                color: label.color
                anchors.verticalCenter: parent.verticalCenter
            }

            StcText {
                id: label
                text: root.text
                variant: "label-md"
                anchors.verticalCenter: parent.verticalCenter
                color: {
                    if (!root.enabled) return Theme.textSubtle;
                    if (root._isPrimary || root._isDanger) return Theme.textOnPrimary;
                    return Theme.text;
                }
            }
        }
    }

    // Keyboard focus must be visible; the design's focus treatment is a 2px
    // indigo ring, matching the input-field focus state.
    Rectangle {
        anchors.fill: parent
        anchors.margins: -2
        radius: Theme.radius.base + 2
        color: "transparent"
        border.width: 2
        border.color: Theme.primary
        visible: root.visualFocus
    }
}
