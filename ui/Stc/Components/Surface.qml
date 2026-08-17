import QtQuick
import QtQuick.Effects
import Stc.Theme

/*
 * A rectangle that knows the design's elevation model.
 *
 * The supplied design layers surfaces with a dual "product shadow" plus a 1px
 * hairline border that stays visible even when the shadow is present. Qt Quick
 * has no box-shadow, so the two shadow passes are approximated by one
 * MultiEffect tuned to the outer (softer, wider) of the pair — visually near
 * identical at a fraction of the cost.
 *
 * On low-end hardware (Theme.effectsEnabled === false) the shadow is dropped
 * entirely and the border carries the layering. This is the single biggest
 * performance lever in the UI: a blurred shadow per card is what makes a
 * dashboard crawl on Intel HD 520.
 */
Rectangle {
    id: root

    /* 0 = flat (sidebar), 1 = card/panel, 3 = modal/popover */
    property int elevation: 0
    property bool showBorder: true
    property color borderColor: Theme.borderSubtle

    color: Theme.surfaceCard
    radius: Theme.radius.base
    border.width: showBorder ? 1 : 0
    border.color: borderColor
    antialiasing: radius > 0

    layer.enabled: Theme.effectsEnabled && elevation > 0
    layer.effect: MultiEffect {
        shadowEnabled: true
        shadowColor: Qt.rgba(0, 0, 0, root.elevation >= 3
                                      ? Theme.elevation.level3.opacity
                                      : Theme.elevation.level2.opacity)
        shadowBlur: root.elevation >= 3 ? 1.0 : 0.35
        shadowVerticalOffset: root.elevation >= 3
                              ? Theme.elevation.level3.y
                              : Theme.elevation.level2.y
        shadowHorizontalOffset: 0
    }
}
