"""Entry point for the Autonomous Lead Enrichment Agent."""

import json
from pathlib import Path
from urllib.parse import urlparse

from src.cleaner import combine_cleaned_pages
from src.crawler import crawl_domain
from src.extractor import extract_lead_profile
from src.verifier import verify_profile

TARGET_URLS = [
    "https://postman.com",
    "https://supabase.com",
    "https://vapi.ai",
]

OUTPUT_FILE = Path("output.json")
DEBUG_DIR = Path("debug")


def main() -> None:
    results: list[dict] = []
    DEBUG_DIR.mkdir(exist_ok=True)

    for url in TARGET_URLS:
        domain = urlparse(url).netloc
        print(f"\nProcessing {domain} ...")

        try:
            pages = crawl_domain(url)
            if not pages:
                print(f"  [ERROR] No pages could be fetched for {domain}. Skipping.")
                continue

            print(f"  Fetched {len(pages)} pages:")
            for page_url in pages:
                print(f"    - {page_url}")

            cleaned_text = combine_cleaned_pages(pages)
            (DEBUG_DIR / f"{domain}.txt").write_text(cleaned_text, encoding="utf-8")

            profile = extract_lead_profile(domain, cleaned_text)
            profile = verify_profile(profile, cleaned_text, domain)

            results.append(profile.model_dump())
            print(f"  [OK] Enriched {domain} (confidence: {profile.data_confidence_score})")
        except Exception as exc:
            print(f"  [ERROR] Failed to process {domain}: {exc}")

    OUTPUT_FILE.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved {len(results)} lead profiles to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()