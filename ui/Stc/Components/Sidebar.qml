import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Effects
import Stc.Theme

/*
 * The left navigation rail, in three presentations driven by one `mode`
 * property (wide | compact | narrow):
 *
 *   wide     wordmark + labelled items, full rail
 *   compact  icon-only rail (medium windows)
 *   narrow   width 0 in the shell; slides out as an overlay drawer when
 *            `drawerOpen` is set
 *
 * Layer 1 of the elevation model: the raised sidebar plane, no shadow, a
 * single hairline edge (a faint accent gradient in Advanced Mode).
 */
Rectangle {
    id: root

    property var pages: []
    property string currentPage: ""
    /* wide | compact | narrow */
    property string mode: "wide"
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

    // Width is driven and animated by the shell (Main.qml sets `width`
    // explicitly with its own Behavior); no second timeline here.

    // Right edge — a hairline in Normal Mode, a faint top-lit accent seam in
    // Advanced Mode.
    Rectangle {
        anchors { right: parent.right; top: parent.top; bottom: parent.bottom }
        width: 1
        gradient: Theme.advanced ? edgeGradient : null
        color: Theme.advanced ? "transparent" : Theme.borderSubtle
    }
    Gradient {
        id: edgeGradient
        GradientStop { position: 0.0; color: Theme.panelEdge }
        GradientStop { position: 0.35; color: Theme.borderSubtle }
        GradientStop { position: 1.0; color: "transparent" }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.leftMargin: root._compact ? Theme.space.sm : Theme.space.md
        anchors.rightMargin: root._compact ? Theme.space.sm : Theme.space.md
        anchors.topMargin: Theme.space.md
        anchors.bottomMargin: Theme.space.md
        spacing: Theme.space.xs

        // --- brand -----------------------------------------------------------
        Item {
            Layout.fillWidth: true
            Layout.leftMargin: root._showLabels ? Theme.space.sm : 0
            Layout.topMargin: Theme.space.xs
            Layout.bottomMargin: Theme.space.lg
            implicitHeight: 36

            RowLayout {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: Theme.space.sm

                Rectangle {
                    id: mark
                    Layout.alignment: Qt.AlignVCenter
                    Layout.leftMargin: root._showLabels ? 0
                                        : (parent.width - 30) / 2
                    width: 30
                    height: 30
                    radius: Theme.radius.base
                    color: Theme.primary
                    antialiasing: true

                    StcText {
                        anchors.centerIn: parent
                        text: "T"
                        variant: "headline-md"
                        font.weight: Font.DemiBold
                        color: Theme.textOnPrimary
                    }

                    layer.enabled: Theme.glowEnabled
                    layer.effect: MultiEffect {
                        shadowEnabled: true
                        shadowColor: Theme.primary
                        shadowBlur: 0.8
                        shadowVerticalOffset: 0
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    visible: root._showLabels
                    spacing: 0

                    StcText {
                        text: "Titan Ops"
                        variant: "body-md"
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                    }
                    StcText {
                        text: "Enterprise Tier"
                        variant: "label-md"
                        subtle: true
                        elide: Text.ElideRight
                    }
                }

                IconButton {
                    visible: root._drawer
                    iconName: "close"
                    iconSize: 20
                    tooltip: "Close navigation"
                    onClicked: root.closeRequested()
                    Accessible.name: "Close navigation"
                }
            }
        }

        StcText {
            Layout.fillWidth: true
            Layout.leftMargin: Theme.space.sm
            Layout.bottomMargin: Theme.space.xs
            visible: root._showLabels
            text: "Navigation"
            variant: "label-md"
            subtle: true
            font.capitalization: Font.AllUppercase
            font.letterSpacing: 0.8
        }

        // --- primary navigation --------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2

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
                        if (root._drawer)
                            root.closeRequested();
                    }
                }
            }
        }

        Item { Layout.fillHeight: true }

        // --- primary action -----------------------------------------------
        StcButton {
            Layout.fillWidth: true
            Layout.topMargin: Theme.space.sm
            text: root._showLabels ? "New Task" : ""
            iconName: "add"
            variant: "primary"
            onClicked: root.primaryActionTriggered()
            Accessible.name: "New Task"
        }

        Divider {
            Layout.fillWidth: true
            Layout.topMargin: Theme.space.sm
            Layout.bottomMargin: Theme.space.xs
        }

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

        // --- profile ----------------------------------------------------
        Rectangle {
            Layout.fillWidth: true
            Layout.topMargin: Theme.space.xs
            implicitHeight: 48
            radius: Theme.radius.base
            antialiasing: true
            color: profileMouse.containsMouse ? Theme.surfaceHover : "transparent"
            Behavior on color {
                ColorAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
            }

            Rectangle {
                id: avatar
                width: 30; height: 30
                radius: Theme.radius.base
                color: Theme.secondarySoft
                border.width: 1
                border.color: Theme.borderSubtle
                antialiasing: true
                anchors.left: parent.left
                anchors.leftMargin: root._compact ? (parent.width - width) / 2 : Theme.space.sm
                anchors.verticalCenter: parent.verticalCenter

                StcText {
                    anchors.centerIn: parent
                    text: root.userInitials
                    variant: "label-md"
                    font.weight: Font.DemiBold
                    color: Theme.secondary
                }
            }

            ColumnLayout {
                anchors.left: avatar.right
                anchors.leftMargin: Theme.space.sm
                anchors.right: parent.right
                anchors.rightMargin: Theme.space.sm
                anchors.verticalCenter: parent.verticalCenter
                visible: root._showLabels
                spacing: 0

                StcText {
                    Layout.fillWidth: true
                    text: root.userName !== "" ? root.userName : "Set your name"
                    variant: "body-sm"
                    font.weight: Font.Medium
                    muted: root.userName === ""
                    elide: Text.ElideRight
                }
                StcText {
                    Layout.fillWidth: true
                    text: "View settings"
                    variant: "label-md"
                    subtle: true
                    elide: Text.ElideRight
                }
            }

            MouseArea {
                id: profileMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.profileTriggered()
            }

            Accessible.role: Accessible.Button
            Accessible.name: (root.userName !== "" ? root.userName : "Profile") + ", open settings"
            Accessible.onPressAction: root.profileTriggered()
        }
    }

    Keys.onEscapePressed: {
        if (root._drawer)
            root.closeRequested();
    }
}
