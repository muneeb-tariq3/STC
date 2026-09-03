import QtQuick
import Stc.Theme

/*
 * An icon from the Material Symbols Outlined set, which is what the supplied
 * design uses throughout (`<span class="material-symbols-outlined">`).
 *
 * The font is expected at assets/fonts/MaterialSymbolsOutlined.ttf and is
 * registered at startup by ui/Stc/Components/FontLoader usage in AppShell.
 * When the font is absent this renders nothing rather than a tofu box — an
 * icon-shaped hole is less damaging to the layout than a fallback glyph.
 */
Text {
    id: root

    /* The ligature name, e.g. "dashboard", "folder_open", "task_alt". */
    property string name: ""
    property int size: 20
    property bool filled: false

    // Renders nothing when the icon font is absent: an icon-shaped hole
    // disturbs the layout far less than a row of tofu boxes.
    text: Theme.iconFontAvailable ? name : ""

    font.family: Theme.iconFontFamily
    font.pixelSize: size
    // Material Symbols is a variable font; FILL is exposed as a weight-like
    // axis. Qt cannot set variable axes directly, so a filled appearance is
    // approximated with weight, which the variable font maps sensibly.
    font.weight: filled ? Font.DemiBold : Font.Normal

    color: Theme.textMuted
    Behavior on color {
        ColorAnimation { duration: Theme.durationFast; easing.type: Theme.easing }
    }
    verticalAlignment: Text.AlignVCenter
    horizontalAlignment: Text.AlignHCenter
    renderType: Text.NativeRendering

    width: size
    height: size
}
