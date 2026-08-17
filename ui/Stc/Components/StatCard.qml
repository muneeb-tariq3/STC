import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * The metric tile from the dashboard design: label + optional status icon on
 * one line, a large figure below, and an optional trend or progress footer.
 *
 * Seen as: Active Operations / 24 / ↑12% from last week,
 *          Critical Alerts / 3 / Requires immediate attention,
 *          System Health / 99.9% / green progress bar.
 */
Surface {
    id: root

    property string label: ""
    property string value: ""
    property string caption: ""
    property string iconName: ""
    property color iconColor: Theme.textMuted

    /* none | up | down */
    property string trend: "none"
    property string trendText: ""

    property real progress: -1      // < 0 hides the bar

    elevation: 1
    implicitHeight: layout.implicitHeight + Theme.space.lg * 2
    implicitWidth: 200

    ColumnLayout {
        id: layout
        anchors.fill: parent
        anchors.margins: Theme.space.lg
        spacing: Theme.space.sm

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.sm

            StcText {
                Layout.fillWidth: true
                text: root.label
                variant: "body-sm"
                muted: true
            }
            Icon {
                name: root.iconName
                visible: root.iconName !== ""
                size: 20
                color: root.iconColor
            }
        }

        StcText {
            Layout.fillWidth: true
            text: root.value
            variant: "headline-lg"
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.xs
            visible: root.trendText !== "" || root.caption !== ""

            Icon {
                name: root.trend === "up" ? "arrow_upward" : "arrow_downward"
                visible: root.trend !== "none"
                size: 14
                color: root.trend === "up" ? Theme.successText : Theme.dangerText
            }
            StcText {
                Layout.fillWidth: true
                text: root.trendText !== "" ? root.trendText : root.caption
                variant: "body-sm"
                muted: root.trend === "none"
                color: root.trend === "up" ? Theme.successText
                     : root.trend === "down" ? Theme.dangerText
                     : Theme.textMuted
                wrapMode: Text.WordWrap
            }
        }

        ProgressBar {
            Layout.fillWidth: true
            visible: root.progress >= 0
            value: root.progress
            fillColor: Theme.success
        }
    }
}
