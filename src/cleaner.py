"""HTML cleaning and token-optimization utilities."""

import re

from bs4 import BeautifulSoup

# Tags that add noise/tokens without useful company information.
NOISE_TAGS = (
    "script",
    "style",
    "svg",
    "noscript",
    "iframe",
    "nav",
    "footer",
    "header",
    "aside",
)

# Single source of truth for how much text is sent to the LLM.
MAX_TOTAL_CHARS = 18_000
LINKS_BUDGET_CHARS = 3_000


def _extract_important_links(soup: BeautifulSoup) -> set[str]:
    """Collect mailto emails and LinkedIn URLs (with link text) before tags are stripped."""
    important: set[str] = set()

    for anchor in soup.find_all("a", href=True):
        href = anchor["href"].strip()
        lower_href = href.lower()
        label = re.sub(r"\s+", " ", anchor.get_text(" ", strip=True))[:60]

        if lower_href.startswith("mailto:"):
            email = href.split("?", 1)[0][len("mailto:"):].strip()
            if email:
                important.add(f"Email: {email}")
        elif "linkedin.com/" in lower_href:
            entry = f"LinkedIn: {href}"
            if label:
                entry += f" (link text: {label})"
            important.add(entry)

    return important


def _clean_page(html: str) -> tuple[str, set[str]]:
    """Return (compact visible text, important links) for a single page."""
    soup = BeautifulSoup(html, "html.parser")

    # Preserve valuable contact/team links before removing tags.
    links = _extract_important_links(soup)

    for tag in soup(NOISE_TAGS):
        tag.decompose()

    raw_text = soup.get_text(separator="\n")
    lines = (re.sub(r"\s+", " ", line).strip() for line in raw_text.splitlines())
    return "\n".join(line for line in lines if line), links


def _format_links_section(links: set[str], budget: int) -> str:
    """Format links into a single section that never exceeds the character budget."""
    # Personal LinkedIn profiles (/in/) are the most valuable, so they come first.
    ordered = sorted(links, key=lambda item: ("/in/" not in item.lower(), item))

    header = "[EXTRACTED LINKS]"
    lines = [header]
    used = len(header)

    for item in ordered:
        if used + len(item) + 1 > budget:
            break
        lines.append(item)
        used += len(item) + 1

    return "\n".join(lines) if len(lines) > 1 else ""


def combine_cleaned_pages(pages: dict[str, str], max_chars: int = MAX_TOTAL_CHARS) -> str:
    """Clean all crawled pages and merge them into one token-safe string.

    Every page receives an equal share of the budget, and extracted contact links are
    kept in a dedicated section so they are never truncated away.
    """
    page_texts: dict[str, str] = {}
    all_links: set[str] = set()

    for url, html in pages.items():
        text, links = _clean_page(html)
        all_links |= links
        if text:
            page_texts[url] = text

    links_section = _format_links_section(all_links, LINKS_BUDGET_CHARS)
    remaining = max_chars - len(links_section)
    per_page_budget = remaining // max(len(page_texts), 1)

    sections = [
        f"=== PAGE: {url} ===\n{text[:per_page_budget]}" for url, text in page_texts.items()
    ]
    if links_section:
        sections.append(links_section)

    return "\n\n".join(sections)