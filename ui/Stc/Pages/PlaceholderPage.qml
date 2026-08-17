import QtQuick
import QtQuick.Layouts
import Stc.Components
import Stc.Theme

/*
 * The frame every not-yet-built page uses.
 *
 * It states plainly which phase implements the page, so an unfinished area of
 * the app is never mistaken for a bug — and so the roadmap stays visible from
 * inside the product.
 */
PageScaffold {
    id: root

    property string iconName: "construction"
    property string phase: ""

    /* Overrides the "not built yet" wording. The shell sets this when a page
     * exists in the navigation catalogue but has no route — which is not the
     * same thing as unbuilt, and telling the user it is would send them
     * looking for the wrong problem. */
    property string message: ""

    EmptyState {
        Layout.fillWidth: true
        Layout.topMargin: Theme.space.xxl
        iconName: root.iconName
        title: root.title
        description: root.message !== "" ? root.message
                   : root.phase !== "" ? "Arrives in " + root.phase + "."
                   : "Not built yet."
    }
}
