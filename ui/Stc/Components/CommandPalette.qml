import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * Universal Search — a scrim over the app, a centred panel with the level-3
 * treatment, a large input, results grouped under category headings, and a
 * keyboard-hint footer.
 *
 * Also the command bar: whatever is typed can be run, so this is the keyboard
 * route into the same pipeline voice uses. Pressing Enter with no match runs
 * the text as a command — the "No matches" panel says so, and (BUG-2) now has
 * a real height so it is actually visible.
 */
Item {
    id: root

    property bool open: false
    property var results: []
    property string busyText: ""

    signal queryChanged(string text)
    signal accepted(string text)
    signal resultActivated(var result)

    anchors.fill: parent
    visible: opacity > 0
    opacity: open ? 1 : 0
    enabled: open

    Behavior on opacity {
        NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
    }

    readonly property bool _showNoMatch: input.text.length >= 2 && list.count === 0

    // BUG-3: a fresh result set starts the cursor at the top rather than
    // wherever the previous query left it.
    onResultsChanged: list.currentIndex = results.length > 0 ? 0 : -1

    function show() {
        open = true;
        input.text = "";
        input.forceActiveFocus();
    }

    function hide() {
        open = false;
        input.focus = false;
    }

    // --- scrim ------------------------------------------------------------
    Rectangle {
        anchors.fill: parent
        color: Theme.overlayScrim

        MouseArea {
            anchors.fill: parent
            onClicked: root.hide()
        }
    }

    // --- panel ------------------------------------------------------------
    Surface {
        id: panel
        elevation: 3
        radius: Theme.radius.lg
        borderColor: Theme.border

        width: Math.min(660, root.width - Theme.space.xl * 2)
        height: Math.min(header.height + _bodyHeight + footer.height + 2,
                         root.height - Theme.space.xxl * 2)
        readonly property real _bodyHeight: root._showNoMatch
                                            ? 170
                                            : Math.max(list.contentHeight, 8)
        anchors.horizontalCenter: parent.horizontalCenter
        y: Math.max(Theme.space.xxl, root.height * 0.13)

        transform: Translate {
            y: root.open ? 0 : 10
            Behavior on y {
                NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
            }
        }

        // --- input ---------------------------------------------------------
        Item {
            id: header
            anchors { left: parent.left; right: parent.right; top: parent.top }
            height: 74

            Icon {
                id: searchIcon
                name: "search"
                size: 22
                color: input.text !== "" ? Theme.primary : Theme.textMuted
                anchors.left: parent.left
                anchors.leftMargin: Theme.space.lg
                anchors.verticalCenter: parent.verticalCenter
            }

            TextInput {
                id: input
                anchors {
                    left: searchIcon.right; leftMargin: Theme.space.md
                    right: escChip.left; rightMargin: Theme.space.md
                    verticalCenter: parent.verticalCenter
                }
                font.family: Theme.fontFamily
                font.pixelSize: Theme.type.headlineMd.size
                font.weight: Font.Medium
                color: Theme.text
                selectionColor: Theme.primary
                selectedTextColor: Theme.textOnPrimary
                clip: true

                onTextChanged: root.queryChanged(text)
                Keys.onEscapePressed: root.hide()
                Keys.onReturnPressed: {
                    if (list.currentIndex >= 0 && root.results.length > 0)
                        root.resultActivated(root.results[list.currentIndex]);
                    else if (text.trim() !== "")
                        root.accepted(text);
                }
                Keys.onDownPressed: list.incrementCurrentIndex()
                Keys.onUpPressed: list.decrementCurrentIndex()

                StcText {
                    anchors.fill: parent
                    verticalAlignment: Text.AlignVCenter
                    text: "Search Titan Controls…"
                    variant: "headline-md"
                    color: Theme.textSubtle
                    font.weight: Font.Medium
                    visible: input.text === ""
                }
            }

            Rectangle {
                id: escChip
                anchors.right: parent.right
                anchors.rightMargin: Theme.space.lg
                anchors.verticalCenter: parent.verticalCenter
                width: escText.implicitWidth + Theme.space.md
                height: 24
                radius: Theme.radius.sm
                color: Theme.surfaceHover
                border.width: 1
                border.color: Theme.border

                StcText {
                    id: escText
                    anchors.centerIn: parent
                    text: "ESC"
                    variant: "label-md"
                    font.weight: Font.DemiBold
                    subtle: true
                }
            }

            Divider { anchors { left: parent.left; right: parent.right; bottom: parent.bottom } }
        }

        // --- results -------------------------------------------------------
        ListView {
            id: list
            anchors {
                left: parent.left; right: parent.right
                top: header.bottom; bottom: footer.top
                margins: Theme.space.sm
            }
            clip: true
            model: root.results
            currentIndex: 0
            highlightMoveDuration: Theme.durationFast
            boundsBehavior: Flickable.StopAtBounds

            delegate: Column {
                width: ListView.view.width
                spacing: 0

                StcText {
                    visible: index === 0
                            || root.results[index - 1].category !== modelData.category
                    text: (modelData.category || "").toUpperCase()
                    variant: "label-md"
                    subtle: true
                    font.weight: Font.DemiBold
                    font.letterSpacing: 0.9
                    leftPadding: Theme.space.sm
                    topPadding: Theme.space.md
                    bottomPadding: Theme.space.xs
                }

                Item {
                    width: parent.width
                    height: 46

                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: 1
                        radius: Theme.radius.base
                        color: (rowMouse.containsMouse || list.currentIndex === index)
                               ? Theme.surfaceHover : "transparent"

                        Behavior on color {
                            ColorAnimation { duration: Theme.durationFast }
                        }

                        Rectangle {
                            anchors.verticalCenter: parent.verticalCenter
                            x: 0; width: 3
                            height: list.currentIndex === index ? 22 : 0
                            radius: 1.5
                            color: Theme.primary
                            Behavior on height {
                                NumberAnimation { duration: Theme.durationFast; easing.type: Theme.easing }
                            }
                        }
                    }

                    Icon {
                        id: rowIcon
                        name: modelData.icon || "chevron_right"
                        size: 19
                        color: modelData.category === "Commands" ? Theme.primary : Theme.textMuted
                        anchors.left: parent.left
                        anchors.leftMargin: Theme.space.md
                        anchors.verticalCenter: parent.verticalCenter
                    }

                    Column {
                        anchors {
                            left: rowIcon.right; leftMargin: Theme.space.md
                            right: parent.right; rightMargin: Theme.space.md
                            verticalCenter: parent.verticalCenter
                        }
                        spacing: 1

                        StcText {
                            width: parent.width
                            text: modelData.title || ""
                            variant: "body-md"
                            font.weight: Font.Medium
                        }
                        StcText {
                            width: parent.width
                            text: modelData.subtitle || ""
                            variant: "label-md"
                            muted: true
                            visible: (modelData.subtitle || "") !== ""
                        }
                    }

                    MouseArea {
                        id: rowMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onEntered: list.currentIndex = index
                        onClicked: root.resultActivated(modelData)
                    }
                }
            }

            EmptyState {
                anchors.centerIn: parent
                width: parent.width
                visible: root._showNoMatch
                iconName: "bolt"
                title: "No matches"
                description: "Press Enter to run this as a command."
            }
        }

        // --- footer --------------------------------------------------------
        Rectangle {
            id: footer
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
            height: 42
            color: Theme.surfaceSunken
            radius: Theme.radius.lg

            Rectangle {
                anchors { left: parent.left; right: parent.right; top: parent.top }
                height: parent.radius
                color: parent.color
            }

            Divider { anchors { left: parent.left; right: parent.right; top: parent.top } }

            Row {
                anchors.left: parent.left
                anchors.leftMargin: Theme.space.md
                anchors.verticalCenter: parent.verticalCenter
                spacing: Theme.space.md

                StcText { text: "↵  select"; variant: "label-md"; muted: true }
                StcText { text: "↑↓  navigate"; variant: "label-md"; muted: true }
                StcText { text: "esc  close"; variant: "label-md"; muted: true }
            }

            StcText {
                anchors.right: parent.right
                anchors.rightMargin: Theme.space.md
                anchors.verticalCenter: parent.verticalCenter
                text: root.busyText
                variant: "label-md"
                font.weight: Font.DemiBold
                color: Theme.primary
                visible: root.busyText !== ""
            }
        }
    }
}
