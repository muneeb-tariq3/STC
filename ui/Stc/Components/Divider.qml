import QtQuick
import Stc.Theme

/* A 1px rule. The design uses these for table rows and sidebar separators. */
Rectangle {
    property bool vertical: false

    implicitWidth: vertical ? 1 : parent ? parent.width : 0
    implicitHeight: vertical ? (parent ? parent.height : 0) : 1
    color: Theme.borderSubtle
}
