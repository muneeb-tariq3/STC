import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * A section title with an optional right-hand action link — the
 * "Pulse Feed … View All" and "Critical Path … View Full Roadmap" pattern
 * from the designs.
 */
RowLayout {
    id: root

    property string title: ""
    property string actionText: ""
    property string variant: "headline-md"

    signal actionTriggered()

    spacing: Theme.space.md
    // Qt Quick Layouts computes this row's minimum width once, from the
    // title's unwrapped implicit width, and does not re-derive it on a later
    // resize -- `Layout.maximumWidth` is a hard clamp it does re-apply every
    // pass, so it is what actually keeps this row from overflowing its
    // container after the *first* layout. See Card.qml's header for the full
    // account and tests/pages/test_every_page_layout.py for the regression.
    Layout.preferredWidth: 0
    Layout.minimumWidth: 0
    Layout.maximumWidth: parent ? parent.width : implicitWidth

    StcText {
        Layout.fillWidth: true
        Layout.preferredWidth: 0
        Layout.minimumWidth: 0
        text: root.title
        variant: root.variant
        elide: Text.ElideRight
    }

    StcText {
        text: root.actionText
        variant: "body-sm"
        visible: root.actionText !== ""
        color: linkArea.containsMouse ? Theme.primaryHover : Theme.primary
        font.weight: Font.Medium

        MouseArea {
            id: linkArea
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: root.actionTriggered()
        }
    }
}
