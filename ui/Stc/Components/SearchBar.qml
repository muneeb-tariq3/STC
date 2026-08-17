import QtQuick
import Stc.Theme

/*
 * The header search field from the design — a search icon on the left, a ⌘K
 * hint on the right, capped at a comfortable reading width.
 *
 * Clicking it opens the command palette rather than searching inline: the
 * design's Universal Search screen is a modal palette, not a dropdown.
 */
Item {
    id: root

    property string placeholder: "Search commands, projects…"
    property string shortcutHint: "Ctrl K"

    signal activated()

    implicitHeight: Theme.layout.controlHeight
    implicitWidth: 420

    StcTextField {
        id: field
        anchors.fill: parent
        placeholderText: root.placeholder
        iconName: "search"
        trailingText: root.shortcutHint
        readOnly: true

        // The field is a button in disguise: focusing it opens the palette,
        // which is where typing actually happens.
        onActiveFocusChanged: if (activeFocus) { focus = false; root.activated(); }

        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.IBeamCursor
            onClicked: root.activated()
        }
    }

    Accessible.role: Accessible.Button
    Accessible.name: root.placeholder
    Accessible.onPressAction: root.activated()
}
