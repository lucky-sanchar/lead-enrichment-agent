"""Crawler utilities: fetch rendered HTML and discover relevant subpages."""

from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

# Keywords in priority order: pages most likely to hold leadership/contact data come first.
TARGET_KEYWORDS = ("about", "team", "leadership", "company", "contact", "pricing")

# Path segments that rarely contain useful lead data.
EXCLUDED_SEGMENTS = ("jobs", "blog", "legal", "privacy", "terms")

# Common paths probed directly when the homepage exposes too few relevant links.
FALLBACK_PATHS = ("/about", "/about-us", "/team", "/company", "/contact", "/contact-us")

BLOCK_MARKERS = ("just a moment", "attention required", "access denied", "verify you are human", "captcha")
MIN_SUBPAGES = 3
PAGE_LOAD_TIMEOUT_MS = 60_000
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


def _host(url: str) -> str:
    """Return the lowercase hostname without a leading 'www.'."""
    return urlparse(url).netloc.lower().removeprefix("www.")


def _normalize(url: str) -> str:
    """Normalize a URL for duplicate detection (no fragment, no trailing slash)."""
    return url.split("#", 1)[0].rstrip("/")


def _keyword_priority(segments: list[str]) -> int:
    """Return the best (lowest) keyword rank found in any path segment."""
    ranks = [
        rank
        for rank, keyword in enumerate(TARGET_KEYWORDS)
        if any(segment.startswith(keyword) for segment in segments)
    ]
    return min(ranks)


def discover_subpages(base_url: str, html: str) -> list[str]:
    """Return same-domain URLs worth crawling, ordered by likely usefulness."""
    soup = BeautifulSoup(html, "html.parser")
    base_host = _host(base_url)
    ranked: dict[str, int] = {}

    for anchor in soup.find_all("a", href=True):
        parsed = urlparse(urljoin(base_url, anchor["href"]))

        # Skip external links (e.g. social media, documentation hosted elsewhere).
        if _host(parsed.geturl()) != base_host:
            continue

        segments = [part for part in parsed.path.lower().split("/") if part]
        if not segments or not segments[0].startswith(TARGET_KEYWORDS):
            continue
        if any(segment.startswith(EXCLUDED_SEGMENTS) for segment in segments):
            continue

        # Drop query string and fragment to keep URLs clean and unique.
        clean_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        ranked[clean_url] = _keyword_priority(segments)

    return sorted(ranked, key=lambda url: (ranked[url], url))


def _fetch_page_safely(page, url: str) -> str | None:
    """Navigate to a URL and return its HTML, or None on HTTP errors, timeouts, or blocks."""
    try:
        response = page.goto(url, wait_until="domcontentloaded", timeout=PAGE_LOAD_TIMEOUT_MS)
        if response and response.status >= 400:
            print(f"  [WARN] HTTP {response.status} for {url} — skipping.")
            return None
        if any(marker in page.title().lower() for marker in BLOCK_MARKERS):
            print(f"  [WARN] Bot protection detected at {url} — skipping.")
            return None
        return page.content()
    except PlaywrightTimeoutError:
        print(f"  [WARN] Timed out loading {url} — skipping.")
        return None
    except PlaywrightError as exc:
        print(f"  [WARN] Browser error loading {url}: {exc} — skipping.")
        return None



def crawl_domain(base_url: str, max_subpages: int = 6) -> dict[str, str]:
    """Crawl a domain's homepage and up to `max_subpages` relevant subpages.

    Returns a mapping of {url: rendered_html}.
    """
    pages: dict[str, str] = {}

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(user_agent=USER_AGENT)
        page = context.new_page()

        # 1. Fetch homepage
        homepage_html = _fetch_page_safely(page, base_url)
        if not homepage_html:
            browser.close()
            return pages
        pages[base_url] = homepage_html
        seen = {_normalize(base_url), _normalize(page.url)}

        # 2. Discover relevant subpages; probe common paths if too few were found
        candidates = discover_subpages(base_url, homepage_html)
        if len(candidates) < MIN_SUBPAGES:
            print(f"  [INFO] Only {len(candidates)} relevant links found; probing common paths.")
            candidates += [urljoin(base_url, path) for path in FALLBACK_PATHS]

        # 3. Fetch candidates in priority order
        fetched_subpages = 0
        for candidate in candidates:
            if fetched_subpages >= max_subpages:
                break
            if _normalize(candidate) in seen:
                continue
            seen.add(_normalize(candidate))

            subpage_html = _fetch_page_safely(page, candidate)
            if not subpage_html:
                continue

            # A redirect may land on a page we already have; skip such duplicates.
            final_url = _normalize(page.url)
            if final_url in seen and final_url != _normalize(candidate):
                continue
            seen.add(final_url)

            pages[candidate] = subpage_html
            fetched_subpages += 1

        browser.close()

    return pages