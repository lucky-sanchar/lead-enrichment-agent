# Autonomous Lead Enrichment Agent

A Python agent that crawls B2B company websites, cuts raw HTML by about 99%, and extracts validated company intelligence as structured JSON.

**Stack:** Python 3.10+, Playwright, BeautifulSoup4, Pydantic v2, Groq (`openai/gpt-oss-120b`), Tavily (optional)

## How It Works

1. **Crawl (`src/crawler.py`)**: opens the homepage in headless Chromium, ranks relevant subpages, and probes common paths if too few links are found. HTTP errors, bot-protection pages and timeouts are logged and skipped.
2. **Clean (`src/cleaner.py`)**: keeps emails and LinkedIn links, removes scripts, styles, navigation and footers, and limits the text to 18,000 characters.
3. **Extract (`src/extractor.py`)**: uses Groq in JSON mode and validates the response with Pydantic. Transient errors such as rate limits are retried.
4. **Verify (`src/verifier.py`)**: drops emails, people and LinkedIn URLs that are not in the crawled text, including testimonial authors.
5. **LinkedIn search (`src/linkedin_search.py`)**: if `TAVILY_API_KEY` is set, searches for missing profiles and founders. Each link is labelled `website` or `web_search`.

## Setup

```bash
git clone https://github.com/lucky-sanchar/lead-enrichment-agent.git
cd lead-enrichment-agent
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1
# macOS / Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
```

Create a `.env` file:

```text
GROQ_API_KEY=your_groq_api_key_here
TAVILY_API_KEY=your_tavily_api_key_here   # optional
```

## Usage

```bash
python main.py                        # three default targets
python main.py stripe.com notion.so   # any list of domains
python main.py postman.com -o my.json # custom output file
```

## Results (sample run)

| Domain | Pages | Emails | Leaders | Confidence |
|---|---|---|---|---|
| postman.com | 7 | 4 | 3 (LinkedIn from website) | 0.95 |
| supabase.com | 5 | 5 | 3 (2 founders via web search) | 0.8 |
| vapi.ai | 2 | 0 | 1 (founder via web search) | 0.4 |

The confidence score is capped by verified website evidence: 0.4 for the overview and ICP, plus 0.2 each for an email, a leader and a LinkedIn profile. Web search results do not raise it.

## Cost Tracking

Tokens and estimated cost are printed per domain, at $0.15 per 1M input and $0.60 per 1M output tokens.

| Domain | Input tokens | Output tokens | Est. cost (USD) |
|---|---|---|---|
| postman.com | 4478 | 641 | 0.00106 |
| supabase.com | 4109 | 757 | 0.00107 |
| vapi.ai | 3060 | 635 | 0.00084 |

## Known Limitations

- LLM output can vary between runs.
- The testimonial check is a heuristic and could drop a real executive who appears only in a quotation.
- Web search matches use simple text rules and should be checked before use. Names may be abbreviated.
- `robots.txt` is not parsed.
- Cost estimates cover Groq only, not Tavily credits.