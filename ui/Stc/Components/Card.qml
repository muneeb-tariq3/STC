import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * The standard content container: Layer 2 surface, 8px radius, product shadow,
 * hairline border, 24px padding.
 *
 * Children are laid out in a ColumnLayout by default, which covers nearly
 * every card in the supplied designs. Set `contentItem` usage aside and use
 * `Surface` directly for anything that needs a different layout.
 */
Surface {
    id: root

    default property alias content: column.data

    property string title: ""
    property string subtitle: ""
    property string iconName: ""
    property int contentSpacing: Theme.space.md
    property int padding: Theme.space.lg

    elevation: 1
    implicitHeight: column.implicitHeight + padding * 2
    // A Card header is an unwrapped Text, whose implicit width can exceed the
    // window on a long page title. Saying 0 here lets every layout squeeze a
    // Card to what it is actually given; the header wraps instead of widening
    // the page (see tests/pages/test_search_page.py — the width regression).
    implicitWidth: 0
    Layout.minimumWidth: 0

    ColumnLayout {
        id: column
        anchors.fill: parent
        anchors.margins: root.padding
        spacing: root.contentSpacing

        RowLayout {
            id: header
            // `Layout.preferredWidth: 0` alone is the documented idiom for
            // letting a wrapped Text shrink inside a Layout, but on a row
            // nested this deep (ColumnLayout > RowLayout > ColumnLayout >
            // Text) Qt Quick Layouts computes this row's minimum width once,
            // from the *unwrapped* title/subtitle, and never re-derives it on
            // a later resize -- every subsequent layout pass reasserts that
            // stale minimum, overwriting whatever the fillWidth negotiation
            // just correctly computed. `Layout.maximumWidth` is a hard clamp
            // Qt Quick Layouts *does* re-apply every pass, so it is what
            // actually keeps this row inside the card on every resize, not
            // just the first one. See tests/pages/test_every_page_layout.py.
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            Layout.minimumWidth: 0
            Layout.maximumWidth: column.width
            spacing: Theme.space.md
            visible: root.title !== ""

            Rectangle {
                visible: root.iconName !== ""
                Layout.alignment: Qt.AlignTop
                width: 30
                height: 30
                radius: Theme.radius.base
                color: Theme.primarySoft
                antialiasing: true

                Icon {
                    anchors.centerIn: parent
                    name: root.iconName
                    size: 18
                    color: Theme.primary
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.preferredWidth: 0
                Layout.minimumWidth: 0
                spacing: 2

                StcText {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 0
                    Layout.minimumWidth: 0
                    text: root.title
                    variant: "headline-md"
                    wrapMode: Text.WordWrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }
                StcText {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 0
                    Layout.minimumWidth: 0
                    text: root.subtitle
                    variant: "body-sm"
                    muted: true
                    visible: root.subtitle !== ""
                    wrapMode: Text.WordWrap
                    elide: Text.ElideNone
                }
            }
        }
    }
}
