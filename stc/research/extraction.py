"""Turning a fetched page into the text that is actually on it.

The problem this solves is not parsing — `dom.py` does that — it is deciding
which of a page's several thousand words are the page. A modern article is
perhaps 15% content by weight: the rest is navigation, a cookie banner, a
newsletter box, a share bar, a footer sitemap and a column of "related" links.
Feeding all of it to the ranker produces results that match on the word
"privacy" because every page mentions cookies.

The approach is the classical one and is deliberately not machine-learned:

1. Drop containers whose role is structural, by tag (`nav`, `header`,
   `footer`, `aside`, `form`) and by the words sites put in their class and id
   attributes (`cookie`, `consent`, `sidebar`, `promo`, `newsletter`, ...).
2. Pick the densest remaining container — `<article>`, `<main>`, or whichever
   block holds the most text — as the body.
3. Keep blocks with enough prose in them and a low proportion of link text.
   Link density is the single most effective boilerplate signal there is: a
   navigation column is 90% anchor text, a paragraph is nearly none.
4. Drop repeated blocks. A header or footer that survives step 1 repeats
   verbatim, and once it has been seen it is boilerplate by definition.

Every limit is passed in. Extraction runs on pages up to a megabyte, so an
unbounded pass is a memory event on the baseline machine, not a slow one.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass

from stc.research.dom import Node, parse_html
from stc.research.models import PageDocument
from stc.research.security import absolute_url, is_safe_url
from stc.research.textkit import collapse, detect_date, jaccard, shingles

STRUCTURAL_TAGS = frozenset({
    "nav", "header", "footer", "aside", "form", "menu", "dialog", "search",
})

NOISE_WORDS = (
    "cookie", "consent", "gdpr", "newsletter", "subscribe", "signup",
    "sign-up", "advert", "advertis", "sponsor", "promo", "banner", "popup",
    "modal", "overlay", "sidebar", "side-bar", "breadcrumb", "pagination",
    "paginator", "social", "share-", "sharing", "related-", "recommend",
    "trending", "navbar", "nav-", "menu", "masthead", "site-header",
    "site-footer", "skip-link", "toolbar", "announcement", "notification",
    "login", "signin", "sign-in", "paywall", "survey", "feedback-widget",
)
"""Matched against `class` and `id`. Substrings rather than whole words: the
real attribute values are `css-1x2y cookie-banner__wrapper` and
`onetrust-consent-sdk`, and no list of exact names survives contact with
them."""

CONTENT_TAGS = ("p", "li", "blockquote", "pre", "dd", "h1", "h2", "h3", "h4", "h5", "h6")
HEADING_TAGS = ("h1", "h2", "h3", "h4", "h5", "h6")

_DATE_META = (
    "article:published_time", "og:published_time", "datepublished",
    "publishdate", "publication_date", "date", "dc.date", "pubdate",
)

_BOILERPLATE = re.compile(
    r"^(accept (all )?cookies|we use cookies|sign in|log in|subscribe|"
    r"skip to (main )?content|share this|advertisement|related articles?)\b",
    re.IGNORECASE,
)


@dataclass(slots=True)
class ExtractionLimits:
    """The ceilings a single page extraction may not cross."""

    max_html_chars: int = 900_000
    max_chars: int = 14_000
    max_paragraphs: int = 120
    max_headings: int = 24
    max_links: int = 30
    min_paragraph_chars: int = 45
    max_link_density: float = 0.45
    """Above this share of anchor text, a block is navigation whatever it
    looks like."""


NEVER_PRUNED = frozenset({"#document", "html", "body", "article", "main"})
"""Pruning these is how the first version of this module removed entire
pages. Wikipedia puts `vector-feature-main-menu-pinned` on `<html>` and Reddit
puts `flex-nav-expanded` on the wrapper around the post — both match the noise
list, and both hold the whole document."""

PRUNE_TEXT_SHARE = 0.35
"""A container holding more than this share of the page cannot be furniture,
whatever its class says. The guard matters more than the word list: a false
positive here costs the entire result, a false negative costs a sentence."""


def _attribute_soup(node: Node) -> str:
    parts = (node.get("class"), node.get("id"), node.get("role"))
    return " ".join(parts).lower()


def is_noise(node: Node, text_share: float = 0.0) -> bool:
    """Is this container structural furniture rather than content?"""
    if node.tag in NEVER_PRUNED:
        return False
    if node.get("role").lower() in ("main", "article"):
        return False
    if node.tag in STRUCTURAL_TAGS:
        return True
    if text_share > PRUNE_TEXT_SHARE:
        return False
    soup = _attribute_soup(node)
    if not soup.strip():
        return False
    if "navigation" in soup or "complementary" in soup or "banner" in soup:
        return True
    return any(word in soup for word in NOISE_WORDS)


def _prune(node: Node, total_chars: int = 0) -> None:
    """Remove noise containers from the tree, in place."""
    if not total_chars:
        total_chars = max(1, len(node.text()))
    kept: list[Node | str] = []
    for child in node.children:
        if isinstance(child, Node):
            share = len(child.text()) / total_chars
            if is_noise(child, share):
                continue
        kept.append(child)
    node.children = kept
    for child in node.elements:
        _prune(child, total_chars)


def _link_density(node: Node) -> float:
    text = node.text()
    if not text:
        return 1.0
    linked = sum(len(anchor.text()) for anchor in node.find_all("a"))
    return min(1.0, linked / max(1, len(text)))


def _pick_body(tree: Node) -> Node:
    """The container that holds the page's actual content.

    Preference order: an explicit `<article>` or `<main>`, then the block with
    the most text. "Most text" is measured after pruning, so a sidebar full of
    links cannot win it.
    """
    for tag in ("article", "main"):
        candidates = tree.find_all(tag)
        if candidates:
            return max(candidates, key=lambda node: len(node.text()))

    for role in ("main", "article"):
        found = tree.find_all(attrs={"role": role})
        if found:
            return max(found, key=lambda node: len(node.text()))

    best: Node = tree
    best_score = 0
    for node in tree.find_all(("div", "section", "td")):
        length = len(node.text())
        if length > best_score and _link_density(node) < 0.5:
            best, best_score = node, length
    body = tree.find("body")
    return best if best_score > 400 else (body or tree)


def _meta_date(tree: Node) -> str:
    for meta in tree.find_all("meta"):
        key = (meta.get("property") or meta.get("name") or meta.get("itemprop")).lower()
        if key in _DATE_META:
            found = detect_date(meta.get("content"))
            if found:
                return found
    for element in tree.find_all("time"):
        found = detect_date(element.get("datetime") or element.text())
        if found:
            return found
    return ""


def _page_title(tree: Node) -> str:
    for meta in tree.find_all("meta"):
        key = (meta.get("property") or meta.get("name")).lower()
        if key in ("og:title", "twitter:title"):
            title = collapse(meta.get("content"))
            if title:
                return title
    heading = tree.find("h1")
    if heading is not None:
        title = collapse(heading.text())
        if title:
            return title
    title_tag = tree.find("title")
    return collapse(title_tag.text()) if title_tag is not None else ""


def _useful_links(body: Node, page_url: str, limit: int) -> list[dict[str, str]]:
    """Links inside the content, which are part of what the page says.

    Kept because a Stack Overflow answer that links to the documentation, or
    an issue that links to the commit that fixed it, is carrying the most
    useful part of its content in the href.
    """
    links: list[dict[str, str]] = []
    seen: set[str] = set()
    for anchor in body.find_all("a"):
        href = absolute_url(page_url, anchor.get("href"))
        text = collapse(anchor.text())
        if not href or not is_safe_url(href) or len(text) < 4:
            continue
        if href in seen:
            continue
        seen.add(href)
        links.append({"text": text[:120], "url": href})
        if len(links) >= limit:
            break
    return links


def extract_document(
    html: str,
    url: str,
    *,
    status: int = 200,
    final_url: str = "",
    fetch_ms: int = 0,
    limits: ExtractionLimits | None = None,
) -> PageDocument:
    """Read a page. Never raises; a page it cannot read comes back not-ok."""
    limits = limits or ExtractionLimits()
    started = time.monotonic()
    document = PageDocument(
        url=url,
        final_url=final_url or url,
        status=status,
        html_bytes=len(html or ""),
        fetch_ms=fetch_ms,
    )
    if not html:
        document.failure = "the page returned no content"
        return document

    try:
        tree = parse_html(html, max_chars=limits.max_html_chars)
        document.title = _page_title(tree)
        document.published = _meta_date(tree)

        _prune(tree)
        body = _pick_body(tree)

        headings: list[str] = []
        paragraphs: list[str] = []
        seen_blocks: list[set[str]] = []
        total = 0

        for node in body.find_all(CONTENT_TAGS):
            text = collapse(node.text())
            if not text or _BOILERPLATE.match(text):
                continue

            if node.tag in HEADING_TAGS:
                if len(headings) < limits.max_headings and 2 < len(text) <= 160:
                    if text not in headings:
                        headings.append(text)
                continue

            if len(text) < limits.min_paragraph_chars:
                continue
            if node.tag != "pre" and _link_density(node) > limits.max_link_density:
                continue
            # A repeated block is boilerplate that survived pruning, and a
            # near-repeat is the same block with a different date on it.
            fingerprint = shingles(text, 4)
            if any(jaccard(fingerprint, seen) > 0.85 for seen in seen_blocks[-40:]):
                continue
            seen_blocks.append(fingerprint)

            paragraphs.append(text)
            total += len(text)
            if total >= limits.max_chars or len(paragraphs) >= limits.max_paragraphs:
                break

        document.headings = headings
        document.paragraphs = paragraphs
        document.links = _useful_links(body, final_url or url, limits.max_links)
        if not document.published:
            document.published = detect_date("\n".join(paragraphs[:3]))
        document.ok = bool(paragraphs)
        if not document.ok:
            document.failure = "no readable text on the page"
    except Exception as exc:  # pragma: no cover - defensive
        document.failure = f"could not read the page ({type(exc).__name__})"
    finally:
        document.extract_ms = int((time.monotonic() - started) * 1000)

    return document
