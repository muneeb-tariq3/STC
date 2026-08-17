import QtQuick
import Stc.Theme

/*
 * Status chip. The design's rule: low-saturation background with darker text
 * of the same hue — "professional rather than alarming".
 *
 * Seen in the designs as ON TRACK (soft green), Completed (soft green),
 * Pending (soft amber), Resolved (soft red).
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
        case "info":    return Theme.primarySoft;
        default:        return Theme.surfaceHover;
        }
    }
    readonly property color _text: {
        switch (tone) {
        case "success": return Theme.successText;
        case "warning": return Theme.warningText;
        case "danger":  return Theme.dangerText;
        case "info":    return Theme.textOnPrimarySoft;
        default:        return Theme.textMuted;
        }
    }

    implicitWidth: text.implicitWidth + Theme.space.md
    implicitHeight: 22
    radius: Theme.radius.sm
    color: _fill
    antialiasing: true

    StcText {
        id: text
        anchors.centerIn: parent
        text: root.uppercase ? root.label.toUpperCase() : root.label
        variant: "label-md"
        color: root._text
        font.letterSpacing: root.uppercase ? 0.6 : Theme.type.labelMd.tracking * Theme.type.labelMd.size
    }
}
