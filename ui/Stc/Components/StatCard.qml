import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * The metric tile: a label with an optional status icon, a large figure, and
 * an optional trend or progress footer.
 *
 * The figure is set in the monospace family so a column of tiles keeps its
 * digits aligned and, in Advanced Mode, reads as instrumentation. A hairline
 * accent sits at the top-left corner as a quiet "read me" marker.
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
    property color accentColor: Theme.primary

    elevation: 1
    implicitHeight: layout.implicitHeight + Theme.space.lg * 2
    implicitWidth: 200

    // Corner marker.
    Rectangle {
        x: 0; y: 0
        width: 3
        height: 22
        radius: 1.5
        color: root.accentColor
        opacity: 0.9
        antialiasing: true
    }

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
                variant: "label-md"
                muted: true
                font.capitalization: Font.AllUppercase
                font.letterSpacing: 0.6
            }
            Icon {
                name: root.iconName
                visible: root.iconName !== ""
                size: 18
                color: root.iconColor
            }
        }

        StcText {
            Layout.fillWidth: true
            Layout.topMargin: 2
            text: root.value
            variant: "headline-lg"
            mono: true
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.xs
            visible: root.trendText !== "" || root.caption !== ""

            Icon {
                name: root.trend === "up" ? "trending_up" : "trending_down"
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
            Layout.topMargin: 2
            visible: root.progress >= 0
            value: root.progress
            fillColor: root.accentColor
        }
    }
}
