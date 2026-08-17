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
    implicitWidth: column.implicitWidth + padding * 2

    ColumnLayout {
        id: column
        anchors.fill: parent
        anchors.margins: root.padding
        spacing: root.contentSpacing

        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.sm
            visible: root.title !== ""

            Icon {
                name: root.iconName
                visible: root.iconName !== ""
                size: 22
                color: Theme.primary
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2

                StcText {
                    Layout.fillWidth: true
                    text: root.title
                    variant: "headline-md"
                }
                StcText {
                    Layout.fillWidth: true
                    text: root.subtitle
                    variant: "body-sm"
                    muted: true
                    visible: root.subtitle !== ""
                    wrapMode: Text.WordWrap
                }
            }
        }
    }
}
