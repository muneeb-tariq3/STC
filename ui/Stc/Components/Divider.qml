import QtQuick
import QtQuick.Layouts
import Stc.Theme

/* A 1px rule. The design uses these for table rows and sidebar separators. */
Rectangle {
    property bool vertical: false

    implicitWidth: vertical ? 1 : parent ? parent.width : 0
    implicitHeight: vertical ? (parent ? parent.height : 0) : 1
    color: Theme.borderSubtle

    // implicitWidth above is derived from `parent.width`, which Qt Quick
    // Layouts computes once (for `Layout.minimumWidth`, which defaults to
    // implicitWidth when unset) and does not re-derive on a later resize --
    // the same failure Card.qml's header comment explains in full. Stating
    // 0 here is what actually lets a fillWidth divider shrink after a
    // resize rather than staying pinned at whatever width it first saw.
    Layout.preferredWidth: vertical ? 1 : 0
    Layout.minimumWidth: vertical ? 1 : 0
}
