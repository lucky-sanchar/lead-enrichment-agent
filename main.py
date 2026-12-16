"""Entry point for the Autonomous Lead Enrichment Agent."""

import argparse
import json
from pathlib import Path
from urllib.parse import urlparse

from src.cleaner import combine_cleaned_pages
from src.crawler import crawl_domain
from src.extractor import extract_lead_profile
from src.verifier import verify_profile
from src.linkedin_search import enrich_linkedin

DEFAULT_DOMAINS = ["postman.com", "supabase.com", "vapi.ai"]
DEFAULT_OUTPUT_FILE = Path("output.json")
DEBUG_DIR = Path("debug")
INPUT_PRICE_PER_M = 0.15  # USD per 1M tokens (Groq, gpt-oss-120b)
OUTPUT_PRICE_PER_M = 0.60

def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Autonomous Lead Enrichment Agent")
    parser.add_argument(
        "domains",
        nargs="*",
        default=DEFAULT_DOMAINS,
        help="Company domains to enrich (default: postman.com supabase.com vapi.ai).",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_FILE,
        help="Path of the JSON file to write (default: output.json).",
    )
    return parser.parse_args()


def normalize_domain(raw: str) -> tuple[str, str]:
    """Turn input like 'postman.com' or 'https://www.postman.com/' into (domain, base_url)."""
    value = raw.strip()
    if "://" not in value:
        value = f"https://{value}"
    domain = urlparse(value).netloc.lower().removeprefix("www.")
    return domain, f"https://{domain}"


def process_domain(domain: str, base_url: str) -> dict | None:
    """Run the full pipeline for one domain; return the profile as a dict, or None on failure."""
    try:
        pages = crawl_domain(base_url)
        if not pages:
            print(f"  [ERROR] No pages could be fetched for {domain}. Skipping.")
            return None

        print(f"  Fetched {len(pages)} pages:")
        for page_url in pages:
            print(f"    - {page_url}")

        cleaned_text = combine_cleaned_pages(pages)
        (DEBUG_DIR / f"{domain}.txt").write_text(cleaned_text, encoding="utf-8")

        profile, usage = extract_lead_profile(domain, cleaned_text)

        raw_chars = sum(len(html) for html in pages.values())
        cost = (
                       usage["input_tokens"] * INPUT_PRICE_PER_M
                       + usage["output_tokens"] * OUTPUT_PRICE_PER_M
               ) / 1_000_000
        print(f"  [SIZE] raw HTML: {raw_chars:,} chars -> LLM input: {len(cleaned_text):,} chars")
        print(
            f"  [COST] input: {usage['input_tokens']} tokens, "
            f"output: {usage['output_tokens']} tokens, est. ${cost:.5f}"
        )
        profile = verify_profile(profile, cleaned_text, domain)
        profile = enrich_linkedin(profile, domain)

        print(f"  [OK] Enriched {domain} (confidence: {profile.data_confidence_score})")
        return profile.model_dump()
    except Exception as exc:
        print(f"  [ERROR] Failed to process {domain}: {exc}")
        return None


def main() -> None:
    args = parse_args()
    DEBUG_DIR.mkdir(exist_ok=True)

    targets: dict[str, str] = {}
    for raw in args.domains:
        domain, base_url = normalize_domain(raw)
        if "." not in domain:
            print(f"[WARN] Ignoring invalid domain: {raw!r}")
            continue
        targets[domain] = base_url

    results: list[dict] = []
    for domain, base_url in targets.items():
        print(f"\nProcessing {domain} ...")
        profile = process_domain(domain, base_url)
        if profile:
            results.append(profile)

    args.output.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved {len(results)} lead profiles to {args.output}")


if __name__ == "__main__":
    main()