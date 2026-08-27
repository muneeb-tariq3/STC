"""What the research subsystem is allowed to open.

Every URL crosses this module twice: once before the headless browser is asked
to navigate to it, and once before it is handed to the UI as something the user
could open in their own browser. Both checks are the same function, because a
URL that is not safe to fetch is not safe to offer either.

The rule is an allow-list, not a block-list: `http` and `https` are permitted
and everything else is refused, so a scheme nobody thought of (`file`, `data`,
`javascript`, `ms-settings`, an installed protocol handler) is refused by
default rather than by having been listed.

Hosts on the local machine and on private networks are refused as well. A
search engine that can be steered into fetching `http://127.0.0.1:8080/` is a
way to read whatever else is listening on the user's machine, and no search
result has any business pointing there.
"""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import parse_qs, quote, unquote, urlparse, urlunparse

ALLOWED_SCHEMES = frozenset({"http", "https"})

BLOCKED_HOSTS = frozenset({
    "localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback",
    "broadcasthost", "0.0.0.0", "metadata.google.internal",
})

_TRACKING_PARAMS = frozenset({
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "fbclid", "gclid", "msclkid", "mc_cid", "mc_eid", "ref_src", "ref_url",
    "msockid", "_ga", "igshid",
})
"""Dropped when a URL is canonicalised. They are per-click identifiers: they
make two links to the same page look like two pages to the de-duplicator, and
they are the part of a URL a user would not want copied to a clipboard."""

_WS = re.compile(r"\s+")


def _is_private_host(host: str) -> bool:
    """True for anything that resolves to this machine or a private network.

    Literal addresses only. STC does not perform DNS resolution to decide this:
    a name lookup here would be a network call made to answer a safety
    question, and it would still race with what the browser later resolves.
    Public names that happen to point inside a LAN are accepted, which is the
    same trust boundary the user's own browser applies.
    """
    if host in BLOCKED_HOSTS:
        return True
    if host.endswith((".local", ".localhost", ".internal", ".home.arpa")):
        return True
    candidate = host.strip("[]")
    try:
        address = ipaddress.ip_address(candidate)
    except ValueError:
        return False
    return bool(
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_reserved
        or address.is_multicast
        or address.is_unspecified
    )


def is_safe_url(url: str) -> bool:
    """Is this something STC may fetch, and may offer the user to open?"""
    if not url or len(url) > 2048:
        return False
    text = _WS.sub("", url.strip())
    try:
        parsed = urlparse(text)
    except ValueError:
        return False
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        return False
    host = (parsed.hostname or "").lower()
    if not host or "." not in host and not host.startswith("["):
        return False
    if parsed.username or parsed.password:
        # Credentials in a URL are either a phishing shape or an attempt to
        # reuse someone's login. The guest context has no credentials to reuse
        # and is not going to acquire any here.
        return False
    return not _is_private_host(host)


def domain_of(url: str) -> str:
    """The hostname without `www.`, or "" when there isn't one."""
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def canonical_url(url: str) -> str:
    """A stable form of a URL, for de-duplication and for caching.

    Fragment removed, tracking parameters removed, the remaining query left
    exactly as it was — reordering or re-encoding it would change the page for
    sites that treat their query string as a path.
    """
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return url.strip()
    query = parsed.query
    if query:
        kept = [
            part for part in query.split("&")
            if part and part.split("=", 1)[0].lower() not in _TRACKING_PARAMS
        ]
        query = "&".join(kept)
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parsed.path.rstrip("/") or "/"
    return urlunparse((parsed.scheme.lower(), netloc, path, parsed.params, query, ""))


def absolute_url(base: str, href: str) -> str:
    """Resolve a possibly relative href against the page it was found on.

    `urllib.parse.urljoin` would do this, and does slightly more than is
    wanted: it happily resolves `javascript:` and protocol-relative URLs into
    something that looks navigable. This keeps the result inside the scheme
    allow-list by construction.
    """
    href = (href or "").strip()
    if not href or href.startswith(("#", "javascript:", "mailto:", "data:")):
        return ""
    if href.startswith("//"):
        scheme = urlparse(base).scheme or "https"
        return f"{scheme}:{href}"
    if "://" in href:
        return href
    parsed = urlparse(base)
    if not parsed.scheme or not parsed.netloc:
        return ""
    if href.startswith("/"):
        return f"{parsed.scheme}://{parsed.netloc}{href}"
    directory = parsed.path.rsplit("/", 1)[0]
    return f"{parsed.scheme}://{parsed.netloc}{directory}/{href}"


def redirect_target(url: str) -> str:
    """Unwrap a search engine's click-tracking URL, if that is what this is.

    Bing hands out `bing.com/ck/a?...&u=a1<base64>` rather than the result's
    address, and DuckDuckGo's HTML endpoint uses `duckduckgo.com/l/?uddg=<url>`.
    A result that reported the tracker as its URL would fail the one promise
    this subsystem makes — that the address shown is the address of the page.

    Returns the original string when it is not a wrapper, so this is safe to
    call on every href.
    """
    try:
        parsed = urlparse(url)
    except ValueError:
        return url
    host = (parsed.hostname or "").lower()
    query = parse_qs(parsed.query)

    if host.endswith("bing.com") and parsed.path.startswith("/ck/"):
        encoded = (query.get("u") or [""])[0]
        if encoded.startswith("a1"):
            import base64

            payload = encoded[2:]
            payload += "=" * (-len(payload) % 4)
            try:
                decoded = base64.urlsafe_b64decode(payload).decode("utf-8", "replace")
            except Exception:
                return url
            return decoded if is_safe_url(decoded) else url

    if host.endswith("duckduckgo.com") and parsed.path.startswith("/l/"):
        target = (query.get("uddg") or [""])[0]
        if target:
            decoded = unquote(target)
            return decoded if is_safe_url(decoded) else url

    for key in ("url", "u", "q"):
        values = query.get(key) or []
        if values and values[0].startswith(("http://", "https://")):
            decoded = unquote(values[0])
            if is_safe_url(decoded) and domain_of(decoded) != host.removeprefix("www."):
                return decoded

    return url


def encode_query(query: str) -> str:
    """Percent-encode a query for a provider URL.

    `quote` rather than `quote_plus` with `safe=""`: every provider used here
    accepts `%20`, and leaving `+` unescaped has bitten searches that contain
    a literal plus ("C++ move semantics") on more than one engine.
    """
    return quote(query.strip(), safe="")
