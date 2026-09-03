import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * Transient confirmation — the level-3 floating surface, status colour on the
 * leading icon and a thin status rail down the left edge. This is where STC's
 * spoken replies appear on screen, so it wraps rather than truncates and never
 * steals focus.
 */
Surface {
    id: root

    property string message: ""
    property string severity: "info"   // info | success | warning | error
    property int duration: 3600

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
    radius: Theme.radius.md
    implicitWidth: parent ? Math.min(440, parent.width - Theme.space.xxl) : 420
    implicitHeight: Math.max(52, row.implicitHeight + Theme.space.md * 2)

    opacity: 0
    visible: opacity > 0
    Behavior on opacity {
        NumberAnimation { duration: Theme.durationSlow; easing.type: Theme.easing }
    }

    transform: Translate {
        y: root.opacity > 0 ? 0 : 14
        Behavior on y {
            NumberAnimation { duration: Theme.durationSlow; easing.type: Theme.easing }
        }
    }

    // Status rail.
    Rectangle {
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
        anchors.margins: 1
        width: 3
        radius: 1.5
        color: root._accent
    }

    RowLayout {
        id: row
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        anchors.leftMargin: Theme.space.lg
        anchors.rightMargin: Theme.space.lg
        spacing: Theme.space.md

        Icon {
            Layout.alignment: Qt.AlignTop
            Layout.topMargin: 1
            name: root._icon
            size: 20
            color: root._accent
        }

        StcText {
            Layout.fillWidth: true
            text: root.message
            variant: "body-sm"
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
            maximumLineCount: 4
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
