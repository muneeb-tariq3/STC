import QtQuick
import Stc.Theme

/*
 * Text with the design's type scale applied by name.
 *
 *     StcText { variant: "headline-lg"; text: "Projects Hub" }
 *
 * Naming the variant rather than setting sizes at the call site is what keeps
 * the scale intact: there is no way to end up with a 23px heading.
 */
Text {
    id: root

    /* display-lg | headline-lg | headline-md | body-lg | body-md | body-sm | label-md */
    property string variant: "body-md"
    property bool muted: false
    property bool subtle: false

    readonly property var _spec: {
        switch (variant) {
        case "display-lg":  return Theme.type.displayLg;
        case "headline-lg": return Theme.type.headlineLg;
        case "headline-md": return Theme.type.headlineMd;
        case "body-lg":     return Theme.type.bodyLg;
        case "body-sm":     return Theme.type.bodySm;
        case "label-md":    return Theme.type.labelMd;
        default:            return Theme.type.bodyMd;
        }
    }

    // Theme resolves this once against the fonts actually installed, so a
    // missing Inter falls back to the platform UI font rather than to
    // whatever Qt's default happens to be.
    font.family: Theme.fontFamily
    font.pixelSize: _spec.size
    font.weight: _spec.weight
    // Qt expresses letter spacing in pixels; the design expresses it in em.
    font.letterSpacing: _spec.tracking * _spec.size
    lineHeight: _spec.lineHeight
    lineHeightMode: Text.FixedHeight

    color: subtle ? Theme.textSubtle : (muted ? Theme.textMuted : Theme.text)
    renderType: Text.NativeRendering
    textFormat: Text.PlainText
    elide: Text.ElideRight
}
