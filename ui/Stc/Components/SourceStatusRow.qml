import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * One line of the source table: who was asked, and what they said.
 *
 * This row is why the Search page can be trusted. A source that refused, timed
 * out or was never reached shows exactly that, with the reason — STC never
 * lists a source as searched because it was on the list, and a deep search
 * that reached three of five says three of five.
 */
Item {
    id: root

    required property var status

    readonly property string sourceState: status && status.state ? status.state : "skipped"

    readonly property string toneForState: {
        switch (sourceState) {
        case "ok":        return "success";
        case "empty":     return "neutral";
        case "blocked":   return "warning";
        case "timeout":   return "warning";
        case "cancelled": return "neutral";
        case "skipped":   return "neutral";
        default:          return "danger";
        }
    }

    readonly property string iconForState: {
        switch (sourceState) {
        case "ok":        return "check_circle";
        case "empty":     return "remove_circle";
        case "blocked":   return "block";
        case "timeout":   return "timer_off";
        case "cancelled": return "cancel";
        case "skipped":   return "skip_next";
        default:          return "error";
        }
    }

    readonly property string label: {
        switch (sourceState) {
        case "ok":        return status.results + " result" + (status.results === 1 ? "" : "s");
        case "empty":     return "no results";
        case "blocked":   return "refused";
        case "timeout":   return "timed out";
        case "cancelled": return "cancelled";
        case "skipped":   return "not reached";
        default:          return "failed";
        }
    }

    implicitHeight: row.implicitHeight + Theme.space.sm

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: Theme.space.xs
        anchors.rightMargin: Theme.space.xs
        spacing: Theme.space.md

        Icon {
            name: root.iconForState
            size: 18
            color: root.sourceState === "ok" ? Theme.successText
                 : root.sourceState === "blocked" || root.sourceState === "timeout" ? Theme.warningText
                 : root.sourceState === "failed" ? Theme.dangerText
                 : Theme.textMuted
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0

            StcText {
                Layout.fillWidth: true
                text: root.status && root.status.name ? root.status.name : ""
                variant: "body-sm"
                font.weight: Font.Medium
            }
            StcText {
                Layout.fillWidth: true
                text: root.status && root.status.detail ? root.status.detail : ""
                variant: "label-md"
                subtle: true
                visible: text !== ""
                elide: Text.ElideRight
            }
        }

        StcText {
            text: root.status && root.status.durationMs > 0
                  ? (root.status.durationMs / 1000).toFixed(1) + "s" : ""
            variant: "label-md"
            subtle: true
        }

        Badge {
            label: root.label
            tone: root.toneForState
        }
    }
}
