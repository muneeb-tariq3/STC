import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Stc.Theme

/*
 * The left sidebar from the design, in three presentations driven by one
 * `mode` property (wide | compact | narrow) — a single instance serves every
 * window width, so sidebar state is consistent across pages by construction:
 *
 *   wide    icon + label, full 280px rail
 *   compact icon-only 72px rail (medium windows)
 *   narrow  width 0 in the shell; when `drawerOpen` is set the same rail
 *           slides out as an overlay drawer over the content
 *
 * Structure, top to bottom:
 *   brand block ("Titan Ops" / "Enterprise Tier") — plus a close button
 *   when shown as a narrow drawer
 *   primary navigation
 *   spacer
 *   primary action button ("New Task")
 *   divider
 *   secondary links (Settings)
 *   user profile row
 *
 * Layer 1 in the elevation model: surface-container fill, no shadow.
 */
Rectangle {
    id: root

    property var pages: []
    property string currentPage: ""
    /* wide | compact | narrow */
    property string mode: "wide"
    /* Only meaningful in narrow mode: slides the rail out over the content. */
    property bool drawerOpen: false
    property string userName: ""
    property string userInitials: "—"

    signal pageSelected(string pageId)
    signal primaryActionTriggered()
    signal profileTriggered()
    signal closeRequested()

    readonly property bool _compact: mode !== "wide"
    readonly property bool _drawer: mode === "narrow" && drawerOpen
    readonly property bool _showLabels: mode === "wide" || _drawer

    implicitWidth: mode === "narrow" ? 0
                 : mode === "compact" ? Theme.layout.sidebarCollapsedWidth
                 : Theme.layout.sidebarWidth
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
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: Theme.space.md
            Layout.topMargin: Theme.space.md
            Layout.bottomMargin: Theme.space.xl
            spacing: Theme.space.sm
            visible: root._showLabels || root._drawer

            ColumnLayout {
                Layout.fillWidth: true
                spacing: Theme.space.xs

                StcText {
                    text: "Titan Ops"
                    variant: "headline-md"
                    color: Theme.primary
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }
                StcText {
                    text: "Enterprise Tier"
                    variant: "body-sm"
                    muted: true
                    elide: Text.ElideRight
                }
            }

            // Drawer close — the narrow rail must be dismissible without
            // learning a keyboard shortcut.
            IconButton {
                visible: root._drawer
                iconName: "close"
                iconSize: 20
                tooltip: "Close navigation"
                onClicked: root.closeRequested()
                Accessible.name: "Close navigation"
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
                    collapsed: root._compact
                    onTriggered: {
                        root.pageSelected(modelData.id);
                        // Navigating from a narrow drawer closes it; the shell
                        // reopens it next time the menu is pressed.
                        if (root._drawer)
                            root.closeRequested();
                    }
                }
            }
        }

        Item { Layout.fillHeight: true }   // spacer

        // --- primary action ----------------------------------------------
        StcButton {
            Layout.fillWidth: true
            text: root._showLabels ? "New Task" : ""
            iconName: "add"
            variant: "primary"
            onClicked: root.primaryActionTriggered()
            Accessible.name: root._showLabels ? "New Task" : "New Task"
        }

        Divider { Layout.fillWidth: true; Layout.topMargin: Theme.space.sm }

        // --- secondary links ---------------------------------------------
        NavigationItem {
            Layout.fillWidth: true
            label: "Settings"
            iconName: "settings"
            collapsed: root._compact
            active: root.currentPage === "settings"
            onTriggered: {
                root.pageSelected("settings");
                if (root._drawer)
                    root.closeRequested();
            }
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
                visible: root._showLabels
                opacity: root._showLabels ? 1 : 0
                text: root.userName !== "" ? root.userName : "Set your name"
                variant: "body-sm"
                muted: root.userName === ""
                elide: Text.ElideRight

                Behavior on opacity {
                    NumberAnimation { duration: Theme.durationNormal }
                }
            }

            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: root.profileTriggered()
            }
        }
    }

    // Keyboard: Escape closes a narrow drawer.
    Keys.onEscapePressed: {
        if (root._drawer)
            root.closeRequested();
    }
}
