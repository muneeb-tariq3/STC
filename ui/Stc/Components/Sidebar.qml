import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * The fixed 280px left sidebar from the design.
 *
 * Structure, top to bottom:
 *   brand block ("Titan Ops" / "Enterprise Tier")
 *   primary navigation
 *   spacer
 *   primary action button ("New Workspace")
 *   divider
 *   secondary links (Help, Logout)
 *   user profile row
 *
 * Layer 1 in the elevation model: surface-container fill, no shadow.
 */
Rectangle {
    id: root

    property var pages: []
    property string currentPage: ""
    property bool collapsed: false
    property string userName: ""
    property string userInitials: "—"

    signal pageSelected(string pageId)
    signal primaryActionTriggered()
    signal profileTriggered()

    implicitWidth: collapsed ? Theme.layout.sidebarCollapsedWidth : Theme.layout.sidebarWidth
    color: Theme.surfaceLow

    Behavior on implicitWidth {
        NumberAnimation { duration: Theme.durationSlow; easing.type: Theme.easing }
    }

    // The design shows no border on the sidebar, only the tonal step. A single
    // hairline keeps the edge readable on bright displays.
    Rectangle {
        anchors { right: parent.right; top: parent.top; bottom: parent.bottom }
        width: 1
        color: Theme.borderSubtle
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Theme.space.md
        spacing: Theme.space.sm

        // --- brand -------------------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            Layout.leftMargin: Theme.space.md
            Layout.topMargin: Theme.space.md
            Layout.bottomMargin: Theme.space.xl
            spacing: Theme.space.xs
            visible: !root.collapsed

            StcText {
                text: "Titan Ops"
                variant: "headline-md"
                color: Theme.primary
                font.weight: Font.DemiBold
            }
            StcText {
                text: "Enterprise Tier"
                variant: "body-sm"
                muted: true
            }
        }

        // --- primary navigation ------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            spacing: Theme.space.xs

            Repeater {
                model: root.pages
                NavigationItem {
                    Layout.fillWidth: true
                    label: modelData.label
                    iconName: modelData.icon
                    active: modelData.id === root.currentPage
                    collapsed: root.collapsed
                    onTriggered: root.pageSelected(modelData.id)
                }
            }
        }

        Item { Layout.fillHeight: true }   // spacer

        // --- primary action ----------------------------------------------
        StcButton {
            Layout.fillWidth: true
            text: root.collapsed ? "" : "New Task"
            iconName: "add"
            variant: "primary"
            onClicked: root.primaryActionTriggered()
        }

        Divider { Layout.fillWidth: true; Layout.topMargin: Theme.space.sm }

        // --- secondary links ---------------------------------------------
        NavigationItem {
            Layout.fillWidth: true
            label: "Settings"
            iconName: "settings"
            collapsed: root.collapsed
            active: root.currentPage === "settings"
            onTriggered: root.pageSelected("settings")
        }

        // --- profile ------------------------------------------------------
        Item {
            Layout.fillWidth: true
            Layout.topMargin: Theme.space.sm
            implicitHeight: 44

            Rectangle {
                id: avatar
                width: 32; height: 32
                radius: 16
                color: Theme.secondarySoft
                anchors.left: parent.left
                anchors.leftMargin: Theme.space.md
                anchors.verticalCenter: parent.verticalCenter

                StcText {
                    anchors.centerIn: parent
                    text: root.userInitials
                    variant: "label-md"
                    color: Theme.secondary
                    font.weight: Font.DemiBold
                }
            }

            StcText {
                anchors.left: avatar.right
                anchors.leftMargin: Theme.space.md
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                visible: !root.collapsed
                text: root.userName !== "" ? root.userName : "Set your name"
                variant: "body-sm"
                muted: root.userName === ""
            }

            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: root.profileTriggered()
            }
        }
    }
}
