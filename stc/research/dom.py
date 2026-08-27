"""A small, dependency-free HTML reader.

Every page and every result list in this subsystem is parsed here, and it is
deliberately the standard library and nothing else. Three reasons, in order of
weight:

* **The parse must be a pure function of a string.** The browser's job ends at
  producing HTML; provider parsing, extraction and de-duplication then run on
  text, with no live DOM and no page attached. That is what makes them
  testable against saved fixtures and what stops "did the search work" from
  meaning "is the network up".
* **STC ships no HTML library.** Adding lxml or BeautifulSoup to a local-only
  desktop application to read a few result pages would be a 10 MB dependency
  and a packaging problem for something `html.parser` already does.
* **Malformed markup is the normal case.** Real result pages have unclosed
  `<p>`, stray `</div>` and attributes without quotes. This parser never
  raises on any of it; the worst outcome is a shallower tree.

The query surface is intentionally tiny — tag, class, attribute prefix — and
is not a CSS selector engine. Every selector in `providers.py` and
`extraction.py` is expressible with it, and a bigger one would invite the kind
of brittle selector chain that breaks the moment a site reshuffles a wrapper.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html import unescape
from html.parser import HTMLParser

VOID_TAGS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
})

DROPPED_TAGS = frozenset({
    "script", "style", "noscript", "template", "svg", "canvas", "iframe",
    "object", "embed", "math",
})
"""Content inside these never becomes text. Dropping them at parse time rather
than at extraction time is what keeps a 1 MB page's inline JavaScript out of
memory in the first place."""

UNTEXTED_TAGS = frozenset({"head"})
"""Parsed but never contributing text. `<head>` has to stay in the tree —
`<meta property="article:published_time">` is the only place most pages state
their date, and dropping the head outright was how the first version of this
module lost every publication date."""

BLOCK_TAGS = frozenset({
    "address", "article", "aside", "blockquote", "br", "div", "dd", "dl", "dt",
    "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3",
    "h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol", "p", "pre",
    "section", "table", "tbody", "td", "tfoot", "th", "thead", "tr", "ul",
})

# Tags that close an open tag of the same name when a new one opens.
_SELF_CLOSING_PEERS = {
    "p": {"p", "div", "section", "article", "ul", "ol", "table", "h1", "h2",
          "h3", "h4", "h5", "h6", "blockquote", "pre", "form"},
    "li": {"li"},
    "dt": {"dt", "dd"},
    "dd": {"dt", "dd"},
    "td": {"td", "th", "tr"},
    "th": {"td", "th", "tr"},
    "tr": {"tr"},
    "option": {"option"},
}

_WS = re.compile(r"[ \t\r\f\v]+")
_BLANKS = re.compile(r"\n{2,}")


@dataclass(slots=True)
class Node:
    """One element, or the synthetic root of a document."""

    tag: str = ""
    attrs: dict[str, str] = field(default_factory=dict)
    children: list[Node | str] = field(default_factory=list)
    parent: Node | None = None

    # --- attributes ----------------------------------------------------------

    def get(self, name: str, default: str = "") -> str:
        return self.attrs.get(name, default)

    @property
    def classes(self) -> list[str]:
        return self.attrs.get("class", "").split()

    def has_class(self, name: str) -> bool:
        return name in self.classes

    # --- traversal -----------------------------------------------------------

    @property
    def elements(self) -> list[Node]:
        return [child for child in self.children if isinstance(child, Node)]

    def walk(self):
        """Every element below this one, in document order."""
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.walk()

    def find_all(
        self,
        tag: str | tuple[str, ...] | None = None,
        *,
        cls: str = "",
        attrs: dict[str, str] | None = None,
        prefix: dict[str, str] | None = None,
        limit: int = 0,
    ) -> list[Node]:
        """Elements matching every condition given.

        `attrs` matches exactly, `prefix` matches the start of the value —
        which is how a link is selected by where it points (`href` starting
        `/questions/`) without a regular expression at every call site.
        """
        wanted = (tag,) if isinstance(tag, str) else tag
        found: list[Node] = []
        for node in self.walk():
            if wanted and node.tag not in wanted:
                continue
            if cls and not node.has_class(cls):
                continue
            if attrs and any(node.get(key) != value for key, value in attrs.items()):
                continue
            if prefix and any(
                not node.get(key).startswith(value) for key, value in prefix.items()
            ):
                continue
            found.append(node)
            if limit and len(found) >= limit:
                break
        return found

    def find(self, tag: str | tuple[str, ...] | None = None, **kwargs) -> Node | None:
        matches = self.find_all(tag, limit=1, **kwargs)
        return matches[0] if matches else None

    def ancestors(self):
        node = self.parent
        while node is not None:
            yield node
            node = node.parent

    # --- text ----------------------------------------------------------------

    def text(self, separator: str = " ") -> str:
        """The visible text of this subtree, whitespace-collapsed.

        Block elements contribute a newline so that two paragraphs do not run
        into one sentence — which matters a great deal downstream, where
        sentence splitting decides what a passage is.
        """
        parts: list[str] = []
        self._collect_text(parts)
        joined = separator.join(part for part in parts if part)
        joined = _WS.sub(" ", joined)
        joined = _BLANKS.sub("\n\n", joined)
        return joined.strip()

    def _collect_text(self, parts: list[str]) -> None:
        for child in self.children:
            if isinstance(child, str):
                parts.append(child)
                continue
            if child.tag in DROPPED_TAGS or child.tag in UNTEXTED_TAGS:
                continue
            if child.tag in BLOCK_TAGS:
                parts.append("\n")
            child._collect_text(parts)
            if child.tag in BLOCK_TAGS:
                parts.append("\n")

    @property
    def own_text(self) -> str:
        """Text belonging directly to this element, not to its children."""
        return _WS.sub(" ", " ".join(
            child for child in self.children if isinstance(child, str)
        )).strip()


class _TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node(tag="#document")
        self._stack: list[Node] = [self.root]
        self._dropped = 0

    @property
    def _current(self) -> Node:
        return self._stack[-1]

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if self._dropped:
            if tag in DROPPED_TAGS:
                self._dropped += 1
            return
        if tag in DROPPED_TAGS:
            self._dropped = 1
            return

        peers = _SELF_CLOSING_PEERS.get(self._current.tag)
        if peers and tag in peers:
            self._stack.pop()

        node = Node(
            tag=tag,
            attrs={key.lower(): (value or "") for key, value in attrs},
            parent=self._current,
        )
        self._current.children.append(node)
        if tag not in VOID_TAGS:
            self._stack.append(node)

    def handle_startendtag(self, tag: str, attrs) -> None:
        if self._dropped:
            return
        tag = tag.lower()
        if tag in DROPPED_TAGS:
            return
        node = Node(
            tag=tag,
            attrs={key.lower(): (value or "") for key, value in attrs},
            parent=self._current,
        )
        self._current.children.append(node)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self._dropped:
            if tag in DROPPED_TAGS:
                self._dropped -= 1
            return
        if tag in VOID_TAGS:
            return
        # Close to the nearest matching ancestor; a stray `</div>` with no open
        # `<div>` is ignored rather than unwinding the whole document.
        for depth in range(len(self._stack) - 1, 0, -1):
            if self._stack[depth].tag == tag:
                del self._stack[depth:]
                return

    def handle_data(self, data: str) -> None:
        if self._dropped or not data.strip():
            return
        self._current.children.append(data)

    def error(self, message: str) -> None:  # pragma: no cover - Python 3.9 API
        return


def parse_html(html: str, max_chars: int = 0) -> Node:
    """Build a tree. Never raises; a broken document yields a shallow tree.

    `max_chars` truncates the input before parsing. Result pages of well over
    a megabyte are routine and almost all of that is markup and inline data,
    so the cap is a memory bound rather than a fidelity choice — the fetch
    layer applies the same limit to what it keeps.
    """
    if not html:
        return Node(tag="#document")
    if max_chars and len(html) > max_chars:
        html = html[:max_chars]
    builder = _TreeBuilder()
    try:
        builder.feed(html)
        builder.close()
    except Exception:
        # `html.parser` is tolerant, but not infinitely so. A partially built
        # tree is more useful than an exception at every call site.
        pass
    return builder.root


def text_of(html: str, max_chars: int = 0) -> str:
    """Shortcut: the visible text of a fragment."""
    return parse_html(html, max_chars=max_chars).text()


def unescape_text(value: str) -> str:
    return unescape(value or "").strip()
