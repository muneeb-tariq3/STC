"""Every page, at every width STC claims to support.

Two failures motivate this suite, both of which were invisible to the
per-page tests because only three of the sixteen pages had any.

* A component that does not *compile* takes down every page that uses it,
  silently: the `Loader` reaches `Loader.Error` rather than `Ready`, so the
  shell shows an empty area with no toast and no log line. A missing
  `import QtQuick.Layouts` in `SegmentedControl` broke twelve pages that way.
* A control with a fixed preferred width pushes the layout past the window,
  which is only visible at the narrow end of the supported range.

So this walks the real routing table rather than a copy of it: a page added to
`Main.qml` is covered here the day it is added, and a page removed from the
catalogue stops being asserted on.
"""

from __future__ import annotations

import pytest

from stc.bridge.navigation_bridge import PAGES

# The widths STC is expected to be usable at: desktop down through a laptop,
# the 1024px baseline, a half-screen split and a quarter-screen rail.
WIDTHS = (1920, 1600, 1366, 1280, 1024, 960, 768, 480, 360)

# The baseline height from the design notes. Short enough that a page which
# only lays out correctly on a tall window is caught.
BASELINE_HEIGHT = 640


def _resize(shell, width: int, height: int = BASELINE_HEIGHT) -> None:
    shell.window.setProperty("width", width)
    shell.window.setProperty("height", height)
    shell.pump(0.1)


def _overflowing(item, limit: float) -> list[tuple[str, int]]:
    """Visible descendants wider than `limit`.

    An invisible subtree is skipped whole rather than per node: a collapsed
    pane or an inactive tab is laid out at whatever width it likes and none of
    it is on screen, so measuring inside one reports overflow the user cannot
    see.
    """
    found: list[tuple[str, int]] = []

    def walk(node):
        for child in node.children():
            if child.property("visible") is False:
                continue
            width = child.property("width")
            if isinstance(width, (int, float)) and width > limit:
                found.append((child.metaObject().className(), round(width)))
            walk(child)

    walk(item)
    return found


@pytest.mark.parametrize("page_id", sorted(PAGES))
def test_every_page_builds(shell, page_id):
    """The page compiles and becomes resident.

    `shell.open` fails if the Loader never reaches `Ready`, which is what a
    QML compile error looks like from the outside.
    """
    assert shell.open(page_id) is not None, f"{page_id} built no item"


@pytest.mark.parametrize("width", WIDTHS)
def test_no_page_overflows_at(shell, width):
    """Nothing on any page is wider than the window it is shown in."""
    _resize(shell, width)

    offenders: dict[str, list[tuple[str, int]]] = {}
    for page_id in sorted(PAGES):
        page = shell.open(page_id)
        if page is None:
            continue
        # The page is inset by the sidebar, so the limit is the page's own
        # width, not the window's. +1 absorbs fractional layout rounding.
        limit = page.property("width") + 1
        too_wide = _overflowing(page, limit)
        if too_wide:
            offenders[page_id] = too_wide[:20]

    assert not offenders, f"overflow at {width}px: {offenders}"


def test_the_routing_table_covers_the_page_catalogue(shell):
    """Python's catalogue and `Main.qml`'s routing table must agree.

    When they drift the Loader falls back to the placeholder, which renders a
    plausible-looking page rather than an error — the failure mode the
    placeholder's own copy warns about.
    """
    sources = shell.window.property("pageSources")
    routed = set(sources.toVariant() if hasattr(sources, "toVariant") else sources)
    assert set(PAGES) == routed, (
        f"catalogue-only: {set(PAGES) - routed}; routing-only: {routed - set(PAGES)}"
    )
