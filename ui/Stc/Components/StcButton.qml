import QtQuick
import QtQuick.Controls.Basic
import Stc.Theme

/*
 * Buttons.
 *
 *   primary    accent fill, on-accent text, a soft top highlight for a tactile
 *              convex read.
 *   secondary  surface fill, hairline border, primary text.
 *   ghost      no fill until hovered — toolbars, card headers, inline actions.
 *   danger     destructive confirmation only.
 *
 * Every state is covered: hover (150ms fill), press (0.985 scale + inner
 * sink), focus (2px ring, offset), disabled (recedes a layer, muted text).
 * Glow is deliberately NOT used here — it is reserved for genuinely live
 * surfaces (the sidebar's active rail, the voice pulse) so it stays meaningful.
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
    readonly property bool _isSecondary: !_isPrimary && !_isDanger && !_isGhost
    readonly property bool _filled: _isPrimary || _isDanger

    implicitHeight: compact ? 32 : Theme.layout.controlHeight
    implicitWidth: contentRow.implicitWidth + (compact ? Theme.space.md : Theme.space.lg) * 2
    padding: 0
    hoverEnabled: true
    font.family: Theme.fontFamily

    scale: pressed && enabled ? Theme.pressScale : 1.0
    Behavior on scale {
        NumberAnimation { duration: Theme.durationFast; easing.type: Theme.easing }
    }

    background: Rectangle {
        radius: Theme.radius.base
        antialiasing: true

        color: {
            if (!root.enabled)
                return root._isGhost ? "transparent" : Theme.disabledFill;
            if (root._isPrimary)
                return root.hovered ? Theme.primaryHover : Theme.primary;
            if (root._isDanger)
                return root.hovered ? Qt.lighter(Theme.danger, 1.1) : Theme.danger;
            if (root._isGhost)
                return root.hovered ? Theme.surfaceHover : "transparent";
            return root.hovered ? Theme.surfaceHover : Theme.surfaceCard;
        }

        border.width: root._isSecondary ? 1 : 0
        border.color: root.hovered ? Theme.borderStrong : Theme.border

        Behavior on color {
            ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }
        Behavior on border.color {
            ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }

        // The design's "subtle inner light edge" on filled buttons — a top
        // highlight that gives a tactile, slightly convex read.
        Rectangle {
            anchors { left: parent.left; right: parent.right; top: parent.top }
            anchors.margins: 1
            height: parent.height / 2
            radius: parent.radius - 1
            visible: root._filled && root.enabled
            gradient: Gradient {
                GradientStop { position: 0.0; color: Qt.rgba(1, 1, 1, 0.16) }
                GradientStop { position: 1.0; color: Qt.rgba(1, 1, 1, 0.0) }
            }
        }

        // Press sink — a hairline inner shade, cheaper and crisper than
        // resampling the label under a large scale.
        Rectangle {
            anchors.fill: parent
            radius: parent.radius
            visible: root.pressed && root.enabled
            color: root._filled ? Qt.rgba(0, 0, 0, 0.12) : Theme.pressedOverlay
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
                size: root.compact ? 16 : 18
                color: label.color
                anchors.verticalCenter: parent.verticalCenter
            }

            StcText {
                id: label
                text: root.text
                variant: root.compact ? "label-md" : "body-sm"
                font.weight: Font.DemiBold
                visible: root.text !== ""
                anchors.verticalCenter: parent.verticalCenter
                color: !root.enabled ? Theme.disabledText
                     : root._filled ? Theme.textOnPrimary
                     : Theme.text
            }
        }
    }

    // Keyboard focus — a 2px ring, offset outside the control, matching inputs.
    Rectangle {
        anchors.fill: parent
        anchors.margins: -3
        radius: Theme.radius.base + 3
        color: "transparent"
        border.width: 2
        border.color: Theme.focusRing
        visible: root.visualFocus
    }
}
