import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Stc.Theme

/*
 * Shared page frame: title block, optional action slot, scrolling content,
 * and the design's page margins and 1440px content cap.
 *
 * Every page uses this, which is what keeps the left edge of every heading on
 * the same line as you move between them.
 */
Item {
    id: root

    default property alias content: contentColumn.data

    property string overline: ""
    property string title: ""
    property string subtitle: ""
    property alias actions: actionRow.data
    property int contentSpacing: Theme.space.lg

    /* Dialogs and other page-level overlays.
     *
     * These must sit *outside* the content ColumnLayout: an anchored,
     * fill-parent item inside a layout is undefined behaviour in Qt Quick, and
     * a modal that the layout tries to size is not a modal. Assign a list:
     *
     *     overlays: [ FormDialog { ... }, ConfirmDialog { ... } ]
     */
    property alias overlays: overlayLayer.data

    readonly property int margin: Theme.pageMarginFor(root.width)
    readonly property int topMargin: Theme.space.lg

    ScrollView {
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            width: Math.min(root.width, Theme.layout.contentMaxWidth)
            x: Math.max(0, (root.width - width) / 2)
            spacing: root.contentSpacing

            Item { Layout.preferredHeight: root.topMargin; Layout.fillWidth: true }

            // Title block and page actions. On narrow windows the actions wrap
            // to their own row underneath rather than squeezing the heading.
            GridLayout {
                id: titleGrid
                Layout.fillWidth: true
                Layout.preferredWidth: 0
                Layout.minimumWidth: 0
                Layout.maximumWidth: parent.width - root.margin * 2
                Layout.leftMargin: root.margin
                Layout.rightMargin: root.margin
                columns: root.width < Theme.layout.breakpointSm ? 1 : 2
                columnSpacing: Theme.space.md
                rowSpacing: Theme.space.sm

                // Qt Quick Layouts computes this column's minimum width once,
                // from the title/subtitle's unwrapped implicit width, and
                // does not re-derive it on a later resize -- `maximumWidth`
                // is a hard clamp it does re-apply every pass, and is what
                // actually keeps a long subtitle from overflowing the page
                // after the *first* layout. See Card.qml's header for the
                // full account and tests/pages/test_every_page_layout.py.
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 0
                    Layout.minimumWidth: 0
                    Layout.maximumWidth: titleGrid.width
                    Layout.column: 0
                    Layout.row: 0
                    spacing: Theme.space.xs

                    StcText {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 0
                        Layout.minimumWidth: 0
                        Layout.bottomMargin: 2
                        text: root.overline
                        variant: "label-md"
                        color: Theme.primary
                        font.weight: Font.DemiBold
                        font.capitalization: Font.AllUppercase
                        font.letterSpacing: 0.9
                        visible: root.overline !== ""
                        wrapMode: Text.WordWrap
                        elide: Text.ElideNone
                    }

                    StcText {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 0
                        Layout.minimumWidth: 0
                        text: root.title
                        variant: "headline-lg"
                        wrapMode: Text.WordWrap
                        elide: Text.ElideNone
                    }
                    StcText {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 0
                        Layout.minimumWidth: 0
                        Layout.topMargin: 2
                        text: root.subtitle
                        variant: "body-sm"
                        muted: true
                        visible: root.subtitle !== ""
                        wrapMode: Text.WordWrap
                        elide: Text.ElideNone
                    }
                }

                RowLayout {
                    id: actionRow
                    Layout.column: root.width < Theme.layout.breakpointSm ? 0 : 1
                    Layout.row: root.width < Theme.layout.breakpointSm ? 1 : 0
                    Layout.fillWidth: root.width < Theme.layout.breakpointSm
                    Layout.preferredWidth: 0
                    Layout.minimumWidth: 0
                    Layout.maximumWidth: titleGrid.width
                    Layout.alignment: root.width < Theme.layout.breakpointSm
                                      ? Qt.AlignLeft : Qt.AlignRight | Qt.AlignVCenter
                    spacing: Theme.space.sm
                }
            }

            ColumnLayout {
                id: contentColumn
                Layout.fillWidth: true
                Layout.preferredWidth: 0
                Layout.minimumWidth: 0
                Layout.maximumWidth: parent.width - root.margin * 2
                Layout.leftMargin: root.margin
                Layout.rightMargin: root.margin
                spacing: root.contentSpacing
            }

            Item { Layout.preferredHeight: Theme.space.xl; Layout.fillWidth: true }
        }
    }

    Item {
        id: overlayLayer
        anchors.fill: parent
        z: 100
    }
}
