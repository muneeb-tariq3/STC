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

    ScrollView {
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            width: Math.min(root.width, Theme.layout.contentMaxWidth)
            x: Math.max(0, (root.width - width) / 2)
            spacing: root.contentSpacing

            // The design uses generous margins (32-48px) to signal premium.
            Item { Layout.preferredHeight: Theme.space.xl; Layout.fillWidth: true }

            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: Theme.layout.pageMarginDesktop
                Layout.rightMargin: Theme.layout.pageMarginDesktop
                spacing: Theme.space.md

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: Theme.space.xs

                    // The design places a small dated line *above* the page
                    // headline, not below it.
                    StcText {
                        Layout.fillWidth: true
                        text: root.overline
                        variant: "body-md"
                        muted: true
                        visible: root.overline !== ""
                    }

                    StcText {
                        Layout.fillWidth: true
                        text: root.title
                        variant: "headline-lg"
                    }
                    StcText {
                        Layout.fillWidth: true
                        text: root.subtitle
                        variant: "body-md"
                        muted: true
                        visible: root.subtitle !== ""
                        wrapMode: Text.WordWrap
                        elide: Text.ElideNone
                    }
                }

                RowLayout {
                    id: actionRow
                    Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
                    spacing: Theme.space.sm
                }
            }

            ColumnLayout {
                id: contentColumn
                Layout.fillWidth: true
                Layout.leftMargin: Theme.layout.pageMarginDesktop
                Layout.rightMargin: Theme.layout.pageMarginDesktop
                spacing: root.contentSpacing
            }

            Item { Layout.preferredHeight: Theme.space.xxl; Layout.fillWidth: true }
        }
    }

    // Overlay layer: above the scrolling content, outside any layout.
    Item {
        id: overlayLayer
        anchors.fill: parent
        z: 100
    }
}
