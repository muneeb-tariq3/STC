import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * The filter control from the Projects Hub design (All / In Progress / Done /
 * Archived).
 *
 * The selected pill is a single Rectangle that slides between segments rather
 * than a per-segment highlight fading in and out — one moving object reads as
 * one control, and it costs one animation instead of N.
 */
Rectangle {
    id: root

    /* [{ value, label, count }] — count is optional. */
    property var options: []
    property var value: options.length > 0 ? options[0].value : null

    signal selected(var value)

    readonly property int _index: {
        for (var i = 0; i < options.length; ++i)
            if (options[i].value === value)
                return i;
        return 0;
    }
    readonly property real _segmentWidth: options.length > 0 ? width / options.length : 0

    // The control stretches to whatever the page gives it; the labels elide
    // rather than force the window wider. `implicitWidth` is only a fallback
    // when a page forgets fillWidth.
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    implicitWidth: Math.min(560, Math.max(280, options.length * 108))
    implicitHeight: 36
    radius: Theme.radius.base
    color: Theme.surfaceSunken
    border.width: 1
    border.color: Theme.border
    antialiasing: true

    // The sliding indicator.
    Rectangle {
        id: indicator
        width: root._segmentWidth - 4
        height: parent.height - 6
        x: root._index * root._segmentWidth + 2
        y: 3
        radius: Theme.radius.sm
        color: Theme.surfaceCard
        antialiasing: true
        border.width: 1
        border.color: Theme.borderSubtle

        Behavior on x {
            NumberAnimation { duration: Theme.durationNormal; easing.type: Theme.easing }
        }
    }

    Row {
        anchors.fill: parent

        Repeater {
            model: root.options

            Item {
                width: root._segmentWidth
                height: root.height

                readonly property bool isSelected: index === root._index
                // Under ~72px per segment there is no room for the count pill
                // next to the label, so the pill yields first.
                readonly property bool showCount: modelData.count !== undefined
                                                 && modelData.count > 0
                                                 && root._segmentWidth >= 76

                RowLayout {
                    anchors.centerIn: parent
                    width: Math.min(implicitWidth, parent.width - Theme.space.sm)
                    spacing: Theme.space.xs

                    StcText {
                        Layout.fillWidth: true
                        text: modelData.label
                        variant: "label-md"
                        elide: Text.ElideRight
                        horizontalAlignment: Text.AlignHCenter
                        color: parent.parent.isSelected ? Theme.text
                             : segmentMouse.containsMouse ? Theme.text
                             : Theme.textMuted
                        font.weight: parent.parent.isSelected ? Font.DemiBold : Font.Medium
                        Behavior on color { ColorAnimation { duration: Theme.durationFast } }
                    }

                    Rectangle {
                        Layout.alignment: Qt.AlignVCenter
                        visible: parent.parent.showCount
                        width: countLabel.implicitWidth + Theme.space.sm
                        height: 16
                        radius: 8
                        color: parent.parent.isSelected
                               ? Theme.primarySoft : Theme.surfaceHover

                        StcText {
                            id: countLabel
                            anchors.centerIn: parent
                            text: modelData.count !== undefined ? modelData.count : ""
                            variant: "label-md"
                            font.pixelSize: 10
                            color: parent.parent.parent.isSelected
                                   ? Theme.textOnPrimarySoft : Theme.textMuted
                        }
                    }
                }

                MouseArea {
                    id: segmentMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        root.value = modelData.value;
                        root.selected(modelData.value);
                    }
                }
            }
        }
    }

    Accessible.role: Accessible.PageTabList
}
