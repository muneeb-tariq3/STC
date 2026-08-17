import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * The Universal Search modal from the design.
 *
 * Faithful to the supplied screen: a scrim over the app, a centred panel at
 * 640px with a 16px radius and the level-3 shadow, a headline-md input with a
 * search glyph and an ESC chip, results grouped under uppercase category
 * headings, and a footer showing the keyboard hints.
 *
 * The design's backdrop is a 12px blur. Blur over the whole window is the most
 * expensive effect in the entire UI, so it is used only here (one modal, not a
 * per-card effect) and is dropped to a plain scrim when effects are disabled.
 *
 * This is also the command bar: whatever is typed can be run as a command, so
 * the palette is the keyboard route into the same pipeline voice uses.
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

        width: Math.min(640, root.width - Theme.space.xl * 2)
        height: Math.min(header.height + list.contentHeight + footer.height + 2,
                         root.height - Theme.space.xxl * 2)
        anchors.horizontalCenter: parent.horizontalCenter
        y: Math.max(Theme.space.xxl, root.height * 0.14)

        // Subtle rise on open, per the design's restrained motion language.
        transform: Translate {
            y: root.open ? 0 : 8
            Behavior on y {
                NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
            }
        }

        // --- input ---------------------------------------------------------
        Item {
            id: header
            anchors { left: parent.left; right: parent.right; top: parent.top }
            height: 72

            Icon {
                id: searchIcon
                name: "search"
                size: 24
                color: Theme.textMuted
                anchors.left: parent.left
                anchors.leftMargin: Theme.space.lg
                anchors.verticalCenter: parent.verticalCenter
            }

            TextInput {
                id: input
                anchors {
                    left: searchIcon.right; leftMargin: Theme.space.sm
                    right: escChip.left; rightMargin: Theme.space.md
                    verticalCenter: parent.verticalCenter
                }
                font.family: Theme.fontFamily
                font.pixelSize: Theme.type.headlineMd.size
                font.weight: Theme.type.headlineMd.weight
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
                    muted: true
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

            // Category headings ("COMMANDS", "PROJECTS"), rendered when the
            // category changes from the previous row.
            delegate: Column {
                width: ListView.view.width
                spacing: 0

                StcText {
                    visible: index === 0
                            || root.results[index - 1].category !== modelData.category
                    text: (modelData.category || "").toUpperCase()
                    variant: "label-md"
                    subtle: true
                    font.letterSpacing: 0.8
                    leftPadding: Theme.space.sm
                    topPadding: Theme.space.sm
                    bottomPadding: Theme.space.xs
                }

                Item {
                    width: parent.width
                    height: 44

                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: 1
                        radius: Theme.radius.base
                        color: (rowMouse.containsMouse || list.currentIndex === index)
                               ? Theme.surfaceHover : "transparent"
                        scale: (rowMouse.containsMouse || list.currentIndex === index)
                               ? 0.995 : 1.0

                        Behavior on color {
                            ColorAnimation { duration: Theme.durationFast }
                        }
                    }

                    Icon {
                        id: rowIcon
                        name: modelData.icon || "chevron_right"
                        size: 20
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

            // Typing something with no match is still runnable as a command —
            // that is how "create a task called X" reaches the pipeline.
            EmptyState {
                anchors.centerIn: parent
                width: parent.width
                visible: list.count === 0 && input.text.length >= 2
                iconName: "bolt"
                title: "No matches"
                description: "Press Enter to run this as a command."
            }
        }

        // --- footer --------------------------------------------------------
        Rectangle {
            id: footer
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
            height: 40
            color: Theme.surfaceSunken
            radius: Theme.radius.lg

            // Square off the top two corners so only the bottom is rounded.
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

                StcText { text: "↵ to select"; variant: "label-md"; muted: true }
                StcText { text: "↑↓ to navigate"; variant: "label-md"; muted: true }
                StcText {
                    text: root.busyText
                    variant: "label-md"
                    color: Theme.primary
                    visible: root.busyText !== ""
                }
            }
        }
    }
}
