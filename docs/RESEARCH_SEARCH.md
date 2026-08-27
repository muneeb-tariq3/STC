# Web Search and Deep Search

STC's research subsystem: one Search page, two web modes, no model.

- **Web Search** — the default. One provider, a handful of pages read, compact
  cards. Measured: **18 s** for a typical query on the baseline machine.
- **Deep Search** — an advanced mode of the same page and the same pipeline:
  five named sources plus the open web, up to ten pages read, results grouped
  into findings that carry every source behind them. Measured: **44 s**.

Both modes share the query box, the result area, the actions and the source
table. Deep Search is not a second product and does not live on a second page.

---

## 1. The no-AI rule

Nothing in Web or Deep Search consults a model — not for query planning, source
selection, extraction, ranking, de-duplication, grouping or summarisation. The
two local models STC ships (intent parsing and the Chatbot) are unreachable
from this subsystem, and `tests/test_architecture.py::test_search_consults_no_model`
fails the build if that changes.

What replaces a model is arithmetic, in [`stc/research/textkit.py`](../stc/research/textkit.py):
stop-word filtering, term frequency, IDF computed over the pages this search
actually collected, cosine similarity between TF-IDF vectors, Jaccard overlap
of word shingles for near-duplicates, and phrase matching. It costs microseconds
and gives the same answer twice.

The consequence to understand: **STC never writes a sentence about what it
found.** A passage is text copied verbatim out of the page it names, and a
finding's headline is the title of its highest-scoring source. There is no
synthesis step because there is nothing here that could synthesise.

## 2. The pipeline

```
query
  → normalizer          queries.py      clean, never rewrite
  → planner             queries.py      1 query (Web) / up to 3 (Deep)
  → provider router     providers.py    first provider that answers, with fallback
  → source adapters     adapters.py     Deep only: five isolated sources
  → result collector    collector.py    canonical URLs, per-domain caps, bounded
  → headless browser    browser.py      guest Chromium, bounded, cancellable
  → extraction          extraction.py   noise removed, bounded
  → information         information.py  passages, TF-IDF over what was collected
  → ranking             ranking.py      nine signals, explainable
  → grouping            grouping.py     Deep only: cross-source findings
  → SearchOutcome       models.py       results + findings + source states
```

`engine.py` runs those stages in that order for both modes. The differences are
three numbers and one step: how many sources are asked, how many pages are
opened, how long the budget is, and whether the ranked results are grouped.

## 3. Providers

Seven, interchangeable, tried in order until one answers with usable rows:

    brave → startpage → bing → duckduckgo → searxng → google → mojeek

A provider is a URL builder and a parser over HTML — about thirty lines — and
owns no browser, no session and no retry policy. Three things this arrangement
buys, all of them observed rather than anticipated:

- **Fallback is routine, not exceptional.** On any given day one endpoint is
  rate-limiting or serving a challenge page. In the live smoke run Brave was
  cooling off and Startpage answered; an hour earlier it was the other way
  round.
- **A blocked provider is left alone for three minutes.** Otherwise a deep
  search walks into the same 429 six times and spends ten seconds learning what
  the first one said.
- **`site:` is a declared capability.** Bing currently answers a site-restricted
  query with results from everywhere rather than refusing, so it is marked as
  not honouring operators and the deep adapters never fall back to it. Rows
  whose domain does not match are dropped regardless.

When a specific parser finds nothing, a generic one reads the page's outbound
links. It produces poorer titles and no snippets, and it produces them when the
alternative is nothing — which is the correct trade for markup that was
reshuffled overnight.

## 4. The five deep sources

| Source | Route | Why it is in the list |
| --- | --- | --- |
| Reddit | rendered search page (JavaScript, so the fetch waits for idle) | what people actually did, in their own words |
| Stack Overflow | Stack Exchange API, `filter=withbody` | a question with an accepted answer and a vote count |
| GitHub | issue search API, `is:issue` | the maintainers of the software itself |
| Wikipedia | MediaWiki search API | the definition the other four assume you know |
| Super User | Stack Exchange API (`site=superuser`) | Windows, hardware, desktop troubleshooting |

Each adapter owns its endpoint, its parser and its fallback, returns its own
`SourceStatus`, and is called inside its own `try`/`except`. One site changing
its markup removes one row from the source table and nothing else.

Where a site publishes a read interface, that is what is used — and not only
out of politeness. The Stack Exchange API returns the question body, the score,
the answer count and the creation date in 300 ms; its search page returns a bot
challenge. Because those sources hand over their content directly, their pages
are **not** fetched again: the passage would be identical and the budget is
better spent elsewhere.

**A source that failed says so.** `SourceStatus` distinguishes ok / empty /
blocked / failed / timeout / cancelled / skipped, each with a reason, and the
page draws one row per source. Nothing reports a source as searched because it
was on the list.

## 5. The guest browser

One implementation — Chromium through Playwright — and it is never visible.

- Fresh incognito context per session. No user profile, no extensions, no
  cookies, no stored credentials, no downloads.
- Images, fonts, media and stylesheets are refused at the network layer. A
  search reads text.
- Bounded: concurrent pages (2 Web / 3 Deep), navigation timeout, idle wait,
  bytes kept per page, pages per search, and pages per domain (2).
- Closed when idle (2 minutes by default), when the resource manager asks for
  memory, when the user clicks *Close it now* in Settings, and at shutdown.
- Playwright's sync API cannot overlap two navigations, so the browser owns a
  private event-loop thread and exposes ordinary blocking methods over it.

Only **Open Source** touches the user's own browser, and it goes through the
`OPEN_URL` command — the same validator, the same activity record — rather than
through any private route of the Search page.

Install is on demand and the application is fully usable without it:

```powershell
pip install playwright
python -m playwright install chromium
```

Absent, a search fails with that instruction rather than with an empty page.

## 6. URL safety

`security.py` is the only place a URL is judged, and every URL passes it twice:
before the browser is asked to navigate, and before it is offered to the user.

- Allow-list of schemes: `http` and `https`. Everything else — `file:`,
  `data:`, `javascript:`, an installed protocol handler — is refused by not
  being listed.
- Loopback, private, link-local and reserved addresses are refused. A search
  engine that can be steered into `http://127.0.0.1:8080/` is a way to read
  whatever else is listening on the machine.
- Credentials in a URL are refused.
- Search-engine click trackers are unwrapped, so the address shown is the
  address of the page.

## 7. Ranking

Nine signals, fixed weights, then penalties — and every result carries the
arithmetic, which the card can show:

    query coverage      0.22      content relevance   0.18
    title match         0.14      phrase match        0.12
    source usefulness   0.10      heading match       0.08
    content quality     0.08      freshness           0.05
    position prior      0.03

The last is near-zero deliberately: "first result equals best result" is the
assumption this module exists to avoid. Penalties apply for a page that could
not be read, a refusal, thin content and a result with no query terms anywhere.

Source usefulness is a fit, not a quality ranking: a troubleshooting query is
better served by a discussion than by a reference page, and the reverse is true
of "what is a mutex".

## 8. Grouping (Deep only)

Greedy single-pass clustering over TF-IDF vectors of title plus best passages.
A group knows how many distinct sources and how many *kinds* of source it has,
and the page states the count. It does not claim consensus: three pages quoting
each other is not three sources agreeing, and no arithmetic available here can
tell the difference.

## 9. Limits and cache

Everything is bounded, and the numbers are sized for the baseline machine
(i5-6300U, 12 GB, Intel HD 520) where the constraint is two cores rather than
memory:

| | Web | Deep |
| --- | --- | --- |
| results kept | 12 | 28 |
| pages read | 4 | 10 |
| concurrent pages | 2 | 3 |
| per domain | 2 results, 2 reads | 3 results, 2 reads |
| extracted per page | 10 000 chars | 16 000 chars |
| total budget | 60 s | 150 s |

The cache is bounded three ways — a 30-minute TTL, 240 entries, 2 MB on disk —
and stores metadata and extracted paragraphs, never raw HTML. Keys are hashes,
so the file does not read as a list of what someone looked up, and *Clear cache*
in Settings removes it.

## 10. Background jobs

A search is registered as an application-level background job on one channel,
so navigating away destroys the page and not the work. The rebuilt page asks
`Research.jobState()` what happened while it was gone. A second search is
refused while one is running rather than queued: both would share one browser
and two cores, and both would be slower than either alone.

## 11. Logging

`logs/lifecycle.log` gets one line per stage:

    SEARCH_START · SEARCH_MODE_SELECTED · SEARCH_QUERY_NORMALIZED
    SEARCH_PROVIDER_SELECTED · DEEP_SOURCE_STARTED · BROWSER_STARTED
    BROWSER_READY · RESULTS_COLLECTED · PAGE_FETCHED · CONTENT_EXTRACTED
    RESULT_SCORED · FINDINGS_GROUPED · SEARCH_COMPLETE · SEARCH_FAILED
    SEARCH_TIMEOUT · BROWSER_CLOSED

with mode, source, counts, durations, byte sizes, failure reasons and process
RSS. **The query is a ten-character hash, never the text** — this is the file a
user is most likely to send to somebody.

## 12. Measurements

Live runs on this checkout (Windows 11, Python 3.12, Chromium 1228):

| | Web | Deep |
| --- | --- | --- |
| total | 18.0 s | 44.2 s |
| browser startup | 1.0 s | 0.9 s |
| provider/source phase | 10 s | 25 s |
| pages read | 2 of 4 | 10 of 10 |
| extracted | 12.7 k chars | 95 k chars |
| results / findings | 8 / — | 18 / 8 |
| source diversity | 0.2 | 1.0 |
| host RSS before → peak | 32 → 58 MB | 32 → 67 MB |

Chromium's own memory is separate from the host process and is returned when
the browser closes. Extraction is 60–500 ms per page, ranking and grouping
under 100 ms for a full deep result set — the cost of a search is the network,
which is why the limits are about pages rather than about CPU.

## 13. Tests

- `tests/test_research_web.py` — normalisation, planning, URL safety, provider
  parsing and fallback, extraction, collection, ranking, cache, budget,
  cancellation, cleanup.
- `tests/test_research_deep.py` — each adapter alone, fallback, the whole deep
  pipeline, grouping, de-duplication, source preservation, one-source-failing
  (parametrised over all five), cancellation, logging.
- `tests/pages/test_search_page.py` — the real shell: modes, shared result
  area, source table, partial results, a search that survives navigation.
- `tests/test_research_smoke.py` — a real headless search. Skipped unless
  `STC_RESEARCH_SMOKE=1`.

None of them loads a model, and only the last one touches the network.
