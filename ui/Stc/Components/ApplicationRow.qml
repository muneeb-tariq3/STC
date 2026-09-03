import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * One application — either an installed one that can be opened, or a running
 * window that can be closed.
 *
 * One component for both lists because the two rows differ only in which
 * buttons are live, and a second near-identical row was how the pair would
 * quietly drift apart.
 *
 * "Close" is worded as a request throughout, and the tooltip says so: STC
 * posts WM_CLOSE, exactly as clicking the window's × does. The application may
 * still ask to save, and it may decline. Nothing here kills a process.
 */
Rectangle {
    id: root

    property var application: ({})
    property bool running: false
    property bool canOpen: true
    property bool canClose: true
    property bool blocked: false
    /* A Windows-owned process. Shown, so the list is not mysteriously
     * incomplete, but never closeable. */

    signal openRequested()
    signal closeRequested()

    readonly property string primaryText: application.name || application.title || ""
    readonly property string secondaryText: application.title || application.target || ""

    implicitHeight: 60
    radius: Theme.radius.base
    color: hover.hovered ? Theme.surfaceHover : "transparent"
    antialiasing: true

    Behavior on color {
        ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
    }

    HoverHandler { id: hover }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: Theme.space.md
        anchors.rightMargin: Theme.space.sm
        spacing: Theme.space.md

        Rectangle {
            Layout.alignment: Qt.AlignVCenter
            width: 34; height: 34; radius: Theme.radius.base
            antialiasing: true
            color: root.running ? Theme.successFill : Theme.primarySoft
            border.width: 1
            border.color: root.running
                          ? Qt.rgba(Theme.success.r, Theme.success.g, Theme.success.b, 0.28)
                          : Qt.rgba(Theme.primary.r, Theme.primary.g, Theme.primary.b, 0.2)

            Icon {
                anchors.centerIn: parent
                name: root.blocked ? "shield" : root.running ? "desktop_windows" : "apps"
                size: 18
                color: root.running ? Theme.successText : Theme.primary
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 1

            StcText {
                Layout.fillWidth: true
                text: root.primaryText
                variant: "body-sm"
                font.weight: Font.Medium
            }

            StcText {
                Layout.fillWidth: true
                text: root.secondaryText
                variant: "label-md"
                subtle: true
                visible: text !== "" && text !== root.primaryText
            }
        }

        Badge {
            Layout.alignment: Qt.AlignVCenter
            label: root.blocked ? "Windows" : "Running"
            tone: root.blocked ? "neutral" : "success"
            visible: root.running || root.blocked
        }

        RowLayout {
            Layout.alignment: Qt.AlignVCenter
            spacing: Theme.space.xs

            StcButton {
                text: "Open"
                iconName: "launch"
                variant: "secondary"
                compact: true
                visible: root.canOpen
                enabled: !root.blocked
                onClicked: root.openRequested()
            }

            StcButton {
                text: "Close"
                iconName: "close"
                variant: "ghost"
                compact: true
                visible: root.canClose && (root.running || root.blocked)
                enabled: !root.blocked
                onClicked: root.closeRequested()
            }
        }
    }

    Accessible.role: Accessible.ListItem
    Accessible.name: root.primaryText + (root.running ? ", running" : "")
}
