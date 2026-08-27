"""Saved pages for the search tests.

The whole pipeline above the browser consumes HTML and JSON strings, so a test
supplies a dictionary of URL -> payload and everything else — providers,
adapters, extraction, ranking, grouping — runs exactly as it does against the
real web. Nothing here touches the network.

The markup mirrors the real pages closely enough to be a fair test: a
Startpage result list with its `result-link` anchors, a Stack Exchange API
envelope with `items`, a Wikipedia `query.search` list, a Reddit result page
with `data-testid="post-title"` anchors, and article pages wrapped in the
navigation, cookie banner and footer that extraction has to remove.
"""

from __future__ import annotations

import json
from html import escape
from typing import Any

from stc.research.adapters import (
    GitHubAdapter,
    RedditAdapter,
    StackOverflowAdapter,
    SuperUserAdapter,
    WikipediaAdapter,
)
from stc.research.providers import PROVIDERS
from stc.research.queries import normalize_query, plan_deep

QUERY = "windows 11 high cpu usage"
DEEP_QUERY = "windows 11 high cpu usage fix"

NOISE_HEADER = (
    '<nav class="site-nav"><a href="/">Home</a><a href="/about">About</a></nav>'
    '<div class="cookie-banner">We use cookies to improve your experience. '
    "Accept all cookies</div>"
)
NOISE_FOOTER = (
    '<footer class="site-footer"><a href="/terms">Terms</a>'
    "<p>Copyright 2026. All rights reserved.</p></footer>"
)


def article(title: str, paragraphs: list[str], published: str = "") -> str:
    """A page with real content wrapped in the usual furniture."""
    meta = (
        f'<meta property="article:published_time" content="{published}">'
        if published else ""
    )
    body = "".join(f"<p>{paragraph}</p>" for paragraph in paragraphs)
    return (
        f"<html><head><title>{title}</title>{meta}</head><body>"
        f"{NOISE_HEADER}"
        f"<article><h1>{title}</h1>{body}</article>"
        f'<aside class="related-posts"><a href="/x">Related: buy a new laptop</a></aside>'
        f"{NOISE_FOOTER}</body></html>"
    )


def startpage_serp(rows: list[tuple[str, str, str]]) -> str:
    """A Startpage result page: (url, title, snippet) per row."""
    blocks = "".join(
        f'<div class="result"><a class="result-link" href="{url}">'
        f"<h2>{title}</h2></a>"
        f'<p class="description">{snippet}</p></div>'
        for url, title, snippet in rows
    )
    return f"<html><body><div class=\"w-gl\">{blocks}</div></body></html>"


def brave_serp(rows: list[tuple[str, str, str]]) -> str:
    blocks = "".join(
        f'<div class="snippet"><a href="{url}"><div class="title">{title}</div></a>'
        f'<div class="snippet-description">{snippet}</div></div>'
        for url, title, snippet in rows
    )
    return f"<html><body>{blocks}</body></html>"


def blocked_page(message: str = "Human verification") -> str:
    return f"<html><body><h1>{message}</h1><p>Please verify you are human.</p></body></html>"


def json_page(payload: Any) -> str:
    """How Chromium presents a JSON response: the document *is* the payload.

    Escaped, because the payloads carry HTML inside their strings — a Stack
    Exchange answer body is markup — and the browser escapes it before putting
    it in the document. An unescaped fixture would be parsed as nested markup
    and would not be a fair test of the reader.
    """
    return f"<html><body><pre>{escape(json.dumps(payload))}</pre></body></html>"


def stack_exchange_payload(rows: list[dict[str, Any]]) -> str:
    return json_page({"items": rows, "has_more": False})


def github_payload(rows: list[dict[str, Any]]) -> str:
    return json_page({"total_count": len(rows), "incomplete_results": False, "items": rows})


def wikipedia_payload(rows: list[dict[str, Any]]) -> str:
    return json_page({"batchcomplete": "", "query": {"search": rows}})


def reddit_serp(rows: list[tuple[str, str]]) -> str:
    """The rendered Reddit search list: (path, title)."""
    blocks = "".join(
        f'<div class="post"><h2><a data-testid="post-title" href="{path}" '
        f'aria-label="{title}">{title}</a></h2></div>'
        for path, title in rows
    )
    return f"<html><body>{NOISE_HEADER}<main>{blocks}</main></body></html>"


# --- a complete, coherent world for one query -------------------------------

POWER_PLAN = [
    "Windows 11 pins the CPU at 100% when a power plan setting stops the system "
    "idle process from parking cores, which is the single most common cause of "
    "high CPU usage after an update.",
    "Restoring the balanced power plan and restarting resolves the high CPU usage "
    "for most people; the setting is under Power Options, Change plan settings, "
    "Change advanced power settings.",
    "If the CPU usage stays high after the power plan is restored, the next thing "
    "to check is a third-party shell extension loaded into Windows Explorer.",
]

SEARCH_INDEXER = [
    "The Windows Search indexer rebuilds its index after a feature update and can "
    "hold one core busy for several hours on a laptop with a slow disk.",
    "Pausing indexing from Indexing Options confirms the diagnosis: if CPU usage "
    "drops immediately, the indexer was the cause and the rebuild simply needs to "
    "finish.",
]


def web_pages() -> dict[str, str]:
    """Saved pages for a Web-mode search of QUERY."""
    startpage = PROVIDERS["startpage"]
    brave = PROVIDERS["brave"]
    rows = [
        ("https://example.org/power-plan",
         "Windows 11 high CPU usage: the power plan fix",
         "A power plan setting stops the system idle process from parking cores."),
        ("https://example.net/search-indexer",
         "Why the Windows search indexer uses so much CPU",
         "The indexer rebuilds after a feature update and holds one core busy."),
        ("https://example.com/unrelated",
         "Buy a refurbished laptop today",
         "Great prices on refurbished hardware."),
    ]
    return {
        startpage.url_for(QUERY, 10): startpage_serp(rows),
        brave.url_for(QUERY, 10): brave_serp(rows),
        "https://example.org/power-plan": article(
            "Windows 11 high CPU usage: the power plan fix", POWER_PLAN, "2026-02-11"
        ),
        "https://example.net/search-indexer": article(
            "Why the Windows search indexer uses so much CPU", SEARCH_INDEXER, "2025-11-02"
        ),
        "https://example.com/unrelated": article(
            "Buy a refurbished laptop today",
            ["Refurbished laptops from every major brand, tested and warrantied for "
             "twelve months, shipped free to your door within three working days."],
        ),
    }


def deep_pages(query: str = QUERY) -> dict[str, str]:
    """Saved pages for a Deep-mode search: five sources plus the web."""
    reddit = RedditAdapter()
    stack = StackOverflowAdapter()
    superuser = SuperUserAdapter()
    github = GitHubAdapter()
    wikipedia = WikipediaAdapter()

    # The queries the adapters will actually send, taken from the planner
    # rather than guessed: each source prefers a different variant, and a
    # fixture keyed on the wrong string tests nothing but the fixture.
    plan = plan_deep(normalize_query(query))

    pages = dict(web_pages())
    pages.update({
        # Reddit: the rendered search page.
        reddit.native_url(reddit.query_for(plan), 6): reddit_serp([
            ("/r/techsupport/comments/aaa111/windows_11_high_cpu_usage/",
             "Windows 11 high CPU usage after update"),
            ("/r/pcmasterrace/comments/bbb222/cpu_pinned_at_100/",
             "CPU pinned at 100 percent on Windows 11"),
        ]),
        "https://www.reddit.com/r/techsupport/comments/aaa111/windows_11_high_cpu_usage/":
            article("Windows 11 high CPU usage after update", POWER_PLAN, "2026-01-20"),
        "https://www.reddit.com/r/pcmasterrace/comments/bbb222/cpu_pinned_at_100/":
            article("CPU pinned at 100 percent on Windows 11", SEARCH_INDEXER, "2026-03-02"),

        # Stack Overflow and Super User: the Stack Exchange API.
        stack.native_url(stack.query_for(plan), 6): stack_exchange_payload([
            {
                "title": "Windows 11 high CPU usage from a background service",
                "link": "https://stackoverflow.com/questions/1/high-cpu",
                "creation_date": 1700000000,
                "score": 14,
                "answer_count": 3,
                "is_answered": True,
                "body": "<p>" + POWER_PLAN[0] + "</p><p>" + POWER_PLAN[1] + "</p>",
            }
        ]),
        superuser.native_url(superuser.query_for(plan), 6): stack_exchange_payload([
            {
                "title": "High CPU usage in Windows Explorer on Windows 11",
                "link": "https://superuser.com/questions/2/explorer-high-cpu",
                "creation_date": 1710000000,
                "score": 9,
                "answer_count": 2,
                "is_answered": True,
                "body": "<p>" + POWER_PLAN[2] + "</p>",
            }
        ]),

        # GitHub: the issue search API.
        github.native_url(github.query_for(plan), 6): github_payload([
            {
                "title": "High CPU usage on Windows 11 when idle",
                "html_url": "https://github.com/example/project/issues/42",
                "repository_url": "https://api.github.com/repos/example/project",
                "created_at": "2026-04-05T10:00:00Z",
                "state": "open",
                "comments": 12,
                "body": SEARCH_INDEXER[0],
            }
        ]),

        # Wikipedia: the MediaWiki search API.
        wikipedia.native_url(wikipedia.query_for(plan), 6): wikipedia_payload([
            {
                "title": "CPU power management",
                "snippet": "Processor <span class=\"searchmatch\">power</span> management "
                           "parks cores when the system is idle.",
                "timestamp": "2026-05-01T12:00:00Z",
            }
        ]),
        "https://en.wikipedia.org/wiki/CPU_power_management": article(
            "CPU power management",
            ["Processor power management parks idle cores so that a modern operating "
             "system can keep power consumption low while remaining responsive, and "
             "Windows exposes the behaviour through its power plans."],
        ),
    })
    return pages
