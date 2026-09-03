import QtQuick
import QtQuick.Layouts
import Stc.Theme

/*
 * One web result, in the shape both Search modes use.
 *
 * The card is the source-transparency contract made visible: the title, the
 * source that found it, the domain, the exact URL and the publication date if
 * the page stated one — and the passage below is text copied out of the page,
 * never a summary written by STC. When the page could not be read, the card
 * says so and shows the search snippet instead, because a result that is
 * honest about being thin is more useful than one that pretends.
 *
 * `compact` is the Web-mode density: the same card with one passage and a
 * shorter URL line. Deep search shows the fuller form.
 */
Surface {
    id: root

    required property var result
    property bool compact: false
    property bool showSignals: false

    signal openRequested(string url)
    signal copyUrlRequested(string url)
    signal copyResultRequested(var result)

    readonly property string url: result && result.url ? result.url : ""
    readonly property var passages: result && result.passages ? result.passages : []

    elevation: 1
    implicitHeight: column.implicitHeight + Theme.space.lg * 2

    // A layout child cannot be squeezed below its implicit width, and this
    // card contains a URL and a page title that are hundreds of pixels wide
    // unwrapped. Without these two lines a long result pushes the whole page
    // wider than the window — visible only when the window is actually 1024,
    // which is the baseline machine's screen.
    implicitWidth: 0
    Layout.minimumWidth: 0

    ColumnLayout {
        id: column
        anchors.fill: parent
        anchors.margins: Theme.space.lg
        spacing: Theme.space.sm

        // --- title and relevance ---------------------------------------------
        RowLayout {
            Layout.fillWidth: true
            spacing: Theme.space.md

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2

                StcText {
                    id: titleText
                    Layout.fillWidth: true
                    Layout.preferredWidth: 0
                    text: root.result && root.result.title ? root.result.title : "Untitled page"
                    variant: "body-lg"
                    font.weight: Font.DemiBold
                    wrapMode: Text.WordWrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                    color: titleHover.hovered ? Theme.primary : Theme.text

                    HoverHandler { id: titleHover }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.openRequested(root.url)
                    }
                    Accessible.role: Accessible.Link
                    Accessible.name: titleText.text
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: Theme.space.sm

                    Badge {
                        label: root.result && root.result.sourceName
                               ? root.result.sourceName : "Web"
                        tone: "info"
                    }
                    StcText {
                        text: root.result && root.result.domain ? root.result.domain : ""
                        variant: "label-md"
                        muted: true
                    }
                    StcText {
                        text: root.result && root.result.published ? root.result.published : ""
                        variant: "label-md"
                        subtle: true
                        visible: text !== ""
                    }
                    Badge {
                        visible: root.result && root.result.extracted === false
                        label: "search snippet only"
                        tone: "warning"
                    }
                    Item { Layout.fillWidth: true }
                }
            }

            ColumnLayout {
                Layout.alignment: Qt.AlignTop | Qt.AlignRight
                spacing: 2

                Badge {
                    Layout.alignment: Qt.AlignRight
                    label: root.result ? Math.round(root.result.relevance) + "% match" : ""
                    tone: root.result && root.result.relevance >= 60 ? "success"
                        : root.result && root.result.relevance >= 35 ? "info" : "neutral"
                }
                StcText {
                    Layout.alignment: Qt.AlignRight
                    text: root.result && root.result.extractedChars > 0
                          ? root.result.extractedChars + " chars read" : ""
                    variant: "label-md"
                    subtle: true
                    visible: text !== ""
                }
            }
        }

        // --- the exact address ------------------------------------------------
        StcText {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            text: root.url
            variant: "label-md"
            subtle: true
            elide: Text.ElideMiddle
        }

        Divider { Layout.fillWidth: true }

        // --- passages ---------------------------------------------------------
        Repeater {
            model: root.compact ? Math.min(1, root.passages.length) : root.passages.length

            ColumnLayout {
                required property int index
                Layout.fillWidth: true
                spacing: 2

                RowLayout {
                    Layout.fillWidth: true
                    spacing: Theme.space.xs
                    visible: root.passages[index].heading !== ""
                             || root.passages[index].kind !== "info"

                    Badge {
                        visible: root.passages[index].kind === "problem"
                        label: "problem"
                        tone: "warning"
                    }
                    Badge {
                        visible: root.passages[index].kind === "solution"
                        label: "solution"
                        tone: "success"
                    }
                    StcText {
                        Layout.fillWidth: true
                        text: root.passages[index].heading
                        variant: "label-md"
                        subtle: true
                        visible: text !== ""
                    }
                }

                StcText {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 0
                    text: root.passages[index].text
                    variant: "body-sm"
                    muted: true
                    wrapMode: Text.WordWrap
                    elide: Text.ElideNone
                }
            }
        }

        StcText {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            text: root.result && root.result.snippet ? root.result.snippet : ""
            variant: "body-sm"
            muted: true
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
            visible: root.passages.length === 0 && text !== ""
        }

        StcText {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            text: root.result && root.result.note ? root.result.note : ""
            variant: "label-md"
            subtle: true
            visible: text !== ""
        }

        // --- how this result scored -------------------------------------------
        Flow {
            Layout.fillWidth: true
            Layout.preferredWidth: 0
            spacing: Theme.space.xs
            visible: root.showSignals && root.result && root.result.signals

            Repeater {
                model: root.result && root.result.signals
                       ? Object.keys(root.result.signals) : []

                Badge {
                    required property var modelData
                    label: modelData + " " + Math.round(
                               root.result.signals[modelData] * 100) / 100
                    tone: "neutral"
                }
            }
        }

        // --- actions -----------------------------------------------------------
        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: Theme.space.xs
            spacing: Theme.space.sm

            StcButton {
                text: "Open Source"
                variant: "secondary"
                iconName: "open_in_new"
                compact: true
                onClicked: root.openRequested(root.url)
            }
            StcButton {
                text: "Copy URL"
                variant: "ghost"
                iconName: "link"
                compact: true
                onClicked: root.copyUrlRequested(root.url)
            }
            StcButton {
                text: "Copy Result"
                variant: "ghost"
                iconName: "content_copy"
                compact: true
                onClicked: root.copyResultRequested(root.result)
            }
            Item { Layout.fillWidth: true }
        }
    }
}
