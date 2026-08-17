import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * Transient confirmation.
 *
 * NOT SPECIFIED by the supplied design; derived from its dialog treatment —
 * level-3 surface, 8px radius, body-sm text, status colour on the leading
 * icon only.
 *
 * This is where STC's spoken replies appear on screen, so it must stay legible
 * at a glance and never steal focus.
 */
Surface {
    id: root

    property string message: ""
    property string severity: "info"   // info | success | warning | error
    property int duration: 3200

    readonly property color _accent: {
        switch (severity) {
        case "success": return Theme.successText;
        case "warning": return Theme.warningText;
        case "error":   return Theme.dangerText;
        default:        return Theme.primary;
        }
    }
    readonly property string _icon: {
        switch (severity) {
        case "success": return "check_circle";
        case "warning": return "warning";
        case "error":   return "error";
        default:        return "info";
        }
    }

    function show(text, level) {
        message = text;
        severity = level || "info";
        opacity = 1;
        lifetime.restart();
    }

    elevation: 3
    radius: Theme.radius.base
    implicitWidth: Math.min(row.implicitWidth + Theme.space.lg * 2, 460)
    implicitHeight: 48

    opacity: 0
    visible: opacity > 0
    Behavior on opacity {
        NumberAnimation { duration: Theme.durationSlow; easing.type: Theme.easing }
    }

    transform: Translate {
        y: root.opacity > 0 ? 0 : 12
        Behavior on y {
            NumberAnimation { duration: Theme.durationSlow; easing.type: Theme.easing }
        }
    }

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: Theme.space.lg
        anchors.rightMargin: Theme.space.lg
        spacing: Theme.space.sm

        Icon {
            name: root._icon
            size: 20
            color: root._accent
        }

        StcText {
            Layout.fillWidth: true
            text: root.message
            variant: "body-sm"
        }
    }

    Timer {
        id: lifetime
        interval: root.duration
        onTriggered: root.opacity = 0
    }

    MouseArea {
        anchors.fill: parent
        onClicked: root.opacity = 0
    }

    Accessible.role: Accessible.StaticText
    Accessible.name: root.message
}
