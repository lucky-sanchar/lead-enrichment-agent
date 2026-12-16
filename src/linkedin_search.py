"""Look up founder LinkedIn profiles through Tavily web search."""

import json
import os
import re
import urllib.request

from src.models import LeadProfile, TeamMember

SEARCH_URL = "https://api.tavily.com/search"
MAX_FOUNDERS = 3


def _search(query: str, api_key: str) -> list[dict]:
    payload = {"query": query, "max_results": 8, "include_domains": ["linkedin.com"]}
    request = urllib.request.Request(
        SEARCH_URL,
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            results = json.load(response).get("results", [])
    except Exception as exc:
        print(f"  [WARN] LinkedIn search failed: {exc}")
        return []
    return [r for r in results if "linkedin.com/in/" in r.get("url", "")]


def _mentions(text: str, phrase: str) -> bool:
    return re.search(rf"\b{re.escape(phrase)}\b", text, re.IGNORECASE) is not None


def _find_profile(name: str, company: str, api_key: str) -> str | None:
    for result in _search(f"{name} {company} LinkedIn", api_key):
        title = result.get("title", "")
        if _mentions(title, name) and _mentions(f"{title} {result.get('content', '')}", company):
            return result["url"]
    return None


def _find_founders(company: str, api_key: str) -> list[TeamMember]:
    pattern = (
        rf"founder(\s*(&|and|,)\s*(ceo|cto))?\s*(at|of|@|,|-|–)?\s*{re.escape(company)}\b"
    )
    founders: dict[str, TeamMember] = {}
    for result in _search(f"{company} founder CEO LinkedIn", api_key):
        title = result.get("title", "")
        if not re.search(pattern, f"{title} {result.get('content', '')}", re.IGNORECASE):
            continue
        heading = re.search(r"^#\s+(.+)$", result.get("content", ""), re.MULTILINE)
        if title.startswith("http") and heading:
            name = heading.group(1).strip()
        else:
            name = re.split(r"\s+[-–|]\s+", title)[0].strip()
        if len(name.split()) < 2 or _mentions(name, company):
            continue
        founders.setdefault(
            name.lower(),
            TeamMember(
                name=name,
                role="Founder",
                linkedin_url=result["url"],
                linkedin_source="web_search",
            ),
        )
    return list(founders.values())[:MAX_FOUNDERS]


def enrich_linkedin(profile: LeadProfile, domain: str) -> LeadProfile:
    """Fill missing LinkedIn URLs and add founders that the website does not list."""
    api_key = os.getenv("TAVILY_API_KEY")
    company = domain.split(".")[0]
    team = []

    for member in profile.key_leadership:
        url, source = member.linkedin_url, "website" if member.linkedin_url else None
        if not url and api_key:
            url = _find_profile(member.name, company, api_key)
            source = "web_search" if url else None
        team.append(member.model_copy(update={"linkedin_url": url, "linkedin_source": source}))

    if api_key and not any("founder" in m.role.lower() for m in team):
        known = {m.name.lower() for m in team}
        team += [f for f in _find_founders(company, api_key) if f.name.lower() not in known]

    return profile.model_copy(update={"key_leadership": team})