import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * One entry in the activity log.
 *
 * The activity page is STC's audit trail — the answer to "what did this thing
 * do to my machine". So the row is deliberately factual: a category icon, the
 * summary the service recorded, the verb, and the timestamp. No paraphrasing,
 * no friendly rewording, nothing inferred at display time.
 */
RowLayout {
    id: root

    property var entry: ({})
    property bool showDate: true

    readonly property string _category: entry.category || "system"

    readonly property string _icon: {
        switch (_category) {
        case "task":     return "task_alt";
        case "project":  return "folder_open";
        case "schedule": return "calendar_month";
        case "note":     return "edit_note";
        case "resource": return "link";
        case "command":  return "terminal";
        case "voice":    return "mic";
        default:         return "settings";
        }
    }

    readonly property color _tint: {
        switch (_category) {
        case "task":     return Theme.primary;
        case "project":  return Theme.secondary;
        case "schedule": return Theme.warning;
        case "resource": return Theme.success;
        case "voice":    return Theme.primary;
        default:         return Theme.textMuted;
        }
    }

    spacing: Theme.space.md

    Rectangle {
        Layout.alignment: Qt.AlignTop
        width: 32; height: 32
        radius: Theme.radius.base
        antialiasing: true
        color: Qt.rgba(root._tint.r, root._tint.g, root._tint.b, Theme.advanced ? 0.16 : 0.10)
        border.width: 1
        border.color: Qt.rgba(root._tint.r, root._tint.g, root._tint.b, 0.22)

        Icon {
            anchors.centerIn: parent
            name: root._icon
            size: 16
            color: root._tint
        }
    }

    ColumnLayout {
        Layout.fillWidth: true
        spacing: 1

        StcText {
            Layout.fillWidth: true
            text: root.entry.summary || ""
            variant: "body-sm"
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.sm

            StcText {
                text: (root.entry.action || "").replace(/_/g, " ")
                variant: "label-md"
                subtle: true
            }

            StcText {
                text: root.entry.entityType || ""
                variant: "label-md"
                subtle: true
                visible: text !== ""
            }

            Item { Layout.fillWidth: true }
        }
    }

    StcText {
        Layout.alignment: Qt.AlignTop
        text: root.showDate ? (root.entry.occurredAt || "")
                            : (root.entry.occurredAt || "").substring(11, 16)
        variant: "label-md"
        mono: true
        subtle: true
    }
}
