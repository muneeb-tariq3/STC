import QtQuick
import Stc.Theme

/*
 * Status chip: a low-saturation fill with darker text of the same hue —
 * "professional rather than alarming". Seen as ON TRACK, Completed, Pending,
 * Resolved. In Advanced Mode the fills sit a touch brighter against the dark
 * canvas and gain a hairline of the same hue so they don't dissolve.
 */
Rectangle {
    id: root

    /* neutral | success | warning | danger | info */
    property string tone: "neutral"
    property string label: ""
    property bool uppercase: false

    readonly property color _fill: {
        switch (tone) {
        case "success": return Theme.successFill;
        case "warning": return Theme.warningFill;
        case "danger":  return Theme.dangerFill;
        case "info":    return Theme.infoFill;
        default:        return Theme.surfaceHover;
        }
    }
    readonly property color _text: {
        switch (tone) {
        case "success": return Theme.successText;
        case "warning": return Theme.warningText;
        case "danger":  return Theme.dangerText;
        case "info":    return Theme.infoText;
        default:        return Theme.textMuted;
        }
    }
    readonly property color _edge: {
        switch (tone) {
        case "success": return Theme.success;
        case "warning": return Theme.warning;
        case "danger":  return Theme.danger;
        case "info":    return Theme.info;
        default:        return Theme.border;
        }
    }

    implicitWidth: text.implicitWidth + Theme.space.md
    implicitHeight: 22
    radius: Theme.radius.sm
    color: _fill
    border.width: Theme.advanced ? 1 : 0
    border.color: Qt.rgba(_edge.r, _edge.g, _edge.b, 0.35)
    antialiasing: true

    StcText {
        id: text
        anchors.centerIn: parent
        text: root.uppercase ? root.label.toUpperCase() : root.label
        variant: "label-md"
        color: root._text
        font.weight: Font.DemiBold
        font.letterSpacing: root.uppercase
                            ? 0.7
                            : Theme.type.labelMd.tracking * Theme.type.labelMd.size
    }
}
