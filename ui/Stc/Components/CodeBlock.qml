import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import Stc.Theme

/*
 * A code block rendered from a fenced section in assistant text.
 *
 * Anatomy:
 *   header — language label (optional) + copy button
 *   body   — monospace scrollable code area
 *   footer — optional instruction/reference text
 *
 * The code area is selectable (the user can copy a portion) and wraps on
 * narrow windows so it never forces a horizontal scroll at the page level.
 *
 * The copy button copies the *entire* code block, not the visible portion.
 */
Surface {
    id: root

    /* The raw code text. */
    property string code: ""
    /* Optional language hint (e.g. "python", "bash", "json"). */
    property string language: ""
    /* Optional instruction/reference text shown below the block. */
    property string instruction: ""

    elevation: 1
    radius: Theme.radius.base
    color: Theme.surfaceSunken
    borderColor: Theme.borderSubtle
    implicitHeight: layout.implicitHeight + Theme.space.md * 2

    // Allow the layout to squeeze this block to the actual column width.
    implicitWidth: 0
    Layout.minimumWidth: 0
    Layout.fillWidth: true

    ColumnLayout {
        id: layout
        anchors.fill: parent
        anchors.margins: Theme.space.md
        spacing: Theme.space.sm

        // --- header (language + copy) --------------------------------------------
        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.sm
            visible: root.language !== "" || root.code !== ""

            StcText {
                Layout.fillWidth: true
                Layout.preferredWidth: 0
                text: root.language
                variant: "label-md"
                color: Theme.textSubtle
                font.weight: Font.DemiBold
                visible: root.language !== ""
                elide: Text.ElideRight
            }

            Item { Layout.fillWidth: true; visible: root.language !== "" }

            StcButton {
                text: "Copy"
                iconName: "content_copy"
                variant: "ghost"
                compact: true
                onClicked: App.copyToClipboard(root.code)
                Accessible.name: "Copy code"
            }
        }

        // --- code body ------------------------------------------------------------
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(codeArea.implicitHeight, 320)
            radius: Theme.radius.sm
            color: Theme.advanced ? Qt.lighter(root.color, 1.5) : Qt.darker(root.color, 1.03)
            border.width: 1
            border.color: Theme.borderSubtle
            clip: true

            ScrollView {
                anchors.fill: parent
                anchors.margins: 1
                // Horizontal scroll is available but the code text wraps by
                // default so a narrow window does not force a page-wide scroll.
                ScrollBar.horizontal.policy: ScrollBar.AsNeeded

                TextArea {
                    id: codeArea
                    objectName: "codeBlockArea"
                    text: root.code
                    // BUG-1: `font.family` takes one family name, not a CSS
                    // stack. Theme.monoFamily resolves against installed fonts.
                    font.family: Theme.monoFamily
                    font.pixelSize: Theme.type.bodySm.size
                    font.weight: Font.Normal
                    color: Theme.text
                    selectionColor: Theme.primary
                    selectedTextColor: Theme.textOnPrimary
                    wrapMode: TextArea.Wrap
                    readOnly: true
                    selectByKeyboard: true
                    selectByMouse: true
                    padding: Theme.space.sm
                    background: null
                    // Make the area behave like a block of text, not a field.
                    textFormat: TextArea.PlainText
                }
            }
        }

        // --- footer instruction ---------------------------------------------------
        StcText {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            text: root.instruction
            variant: "body-sm"
            muted: true
            visible: root.instruction !== ""
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }
    }
}