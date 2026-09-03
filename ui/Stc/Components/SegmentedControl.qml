import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * The filter / view-switch control (All / In Progress / Done …).
 *
 * The selected pill is one Rectangle that slides between segments — one moving
 * object reads as one control, and it costs one animation instead of N.
 *
 * Keyboard: Tab focuses the control, Left/Right (and Up/Down) move the
 * selection, Home/End jump to the ends. A 2px focus ring surrounds the track.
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

    function _move(delta) {
        if (options.length === 0)
            return;
        var next = Math.max(0, Math.min(options.length - 1, _index + delta));
        if (next !== _index) {
            root.value = options[next].value;
            root.selected(options[next].value);
        }
    }

    // Fills the space it is given, but never grows past its natural width —
    // so a filter row stays a compact pill and a right-aligned header control
    // does not stretch off the page. A caller that wants it wider overrides
    // Layout.maximumWidth itself.
    readonly property real _naturalWidth: Math.min(560, Math.max(160, options.length * 128))
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    Layout.maximumWidth: _naturalWidth
    implicitWidth: _naturalWidth
    implicitHeight: 36
    radius: Theme.radius.base
    color: Theme.surfaceSunken
    border.width: 1
    border.color: activeFocus ? Theme.focusRing : Theme.border
    antialiasing: true
    activeFocusOnTab: true

    Keys.onLeftPressed: root._move(-1)
    Keys.onRightPressed: root._move(1)
    Keys.onUpPressed: root._move(-1)
    Keys.onDownPressed: root._move(1)
    Keys.onPressed: (event) => {
        if (event.key === Qt.Key_Home) { root._move(-options.length); event.accepted = true; }
        else if (event.key === Qt.Key_End) { root._move(options.length); event.accepted = true; }
    }

    // Focus ring.
    Rectangle {
        anchors.fill: parent
        anchors.margins: -3
        radius: parent.radius + 3
        color: "transparent"
        border.width: 2
        border.color: Theme.focusRing
        visible: root.activeFocus
    }

    // Sliding indicator.
    Rectangle {
        id: indicator
        width: root._segmentWidth - 6
        height: parent.height - 8
        x: root._index * root._segmentWidth + 3
        y: 4
        radius: Theme.radius.sm
        color: Theme.surfaceCard
        antialiasing: true
        border.width: 1
        border.color: Theme.advanced ? Qt.rgba(Theme.primary.r, Theme.primary.g, Theme.primary.b, 0.4)
                                     : Theme.borderSubtle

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
                readonly property bool showCount: modelData.count !== undefined
                                                 && modelData.count > 0
                                                 && root._segmentWidth >= 80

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
                            font.weight: Font.DemiBold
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
                        root.forceActiveFocus();
                        root.value = modelData.value;
                        root.selected(modelData.value);
                    }
                }
            }
        }
    }

    Accessible.role: Accessible.PageTabList
    Accessible.name: "Filter"
}
