# Autonomous Lead Enrichment Agent

An autonomous Python agent that crawls B2B company websites, reduces raw HTML by ~99% to keep LLM input small, and extracts strictly validated, evidence-backed company intelligence as structured JSON.

**Target domains:** `postman.com`, `supabase.com`, `vapi.ai`

**Stack:** Python 3.10+, Playwright, BeautifulSoup4, Pydantic v2, Groq (`openai/gpt-oss-120b`)

## How It Works

```text
Playwright crawl -> BeautifulSoup cleaning -> Groq extraction -> Verification -> output.json
```

1. **Crawl (`src/crawler.py`)** - Opens the homepage in headless Chromium and discovers same-domain subpages (`/about`, `/team`, `/company`, `/contact`, `/pricing`). Links are ranked by usefulness and low-value pages (blog, legal, jobs) are skipped. If the homepage exposes too few relevant links, common paths are probed directly. HTTP 4xx/5xx responses, timeouts and browser errors are logged and skipped, never fatal.
2. **Clean (`src/cleaner.py`)** - Extracts `mailto:` emails and LinkedIn URLs (with link text) *before* stripping `script`, `style`, `svg`, `nav`, `footer`, `header` and other noise. Each page gets an equal share of a fixed character budget, and extracted links live in a dedicated section so they are never truncated away. Typical reduction: ~99% (for example 2.7M raw characters down to 18K).
3. **Extract (`src/extractor.py`, `src/models.py`)** - Sends the cleaned text to Groq in JSON mode with the Pydantic `LeadProfile` schema embedded in the prompt, then validates the response with Pydantic. Only transient failures (network, rate limit, 5xx, malformed output) are retried with backoff; permanent errors fail fast.
4. **Verify (`src/verifier.py`)** - Keeps only facts grounded in the crawled text. Emails, people and LinkedIn URLs that do not appear in the source are dropped, and people who only appear as customer testimonial authors are removed. The final confidence score is `min(LLM score, evidence score)`, where the evidence score is based on which fields were actually verified.
5. **Orchestrate (`main.py`)** - Runs every domain in isolation (one failure never stops the others), writes `output.json`, and saves the exact LLM input per domain to `debug/` for auditing.

## Confidence Score

| Verified evidence | Points |
|---|---|
| Company overview and ICP produced | 0.4 |
| At least one verified email | +0.2 |
| At least one verified leader | +0.2 |
| At least one verified LinkedIn profile | +0.2 |

The reported `data_confidence_score` is capped by this evidence score, so it cannot exceed what the verified data supports.

## Results (sample run)

| Domain | Pages crawled | Emails | Leaders | Confidence |
|---|---|---|---|---|
| postman.com | 7 | 4 | 3 (with LinkedIn) | 0.95 |
| supabase.com | 5 | 5 | 1 | 0.8 |
| vapi.ai | 2 | 0 | 0 | 0.4 |

See [`output.json`](output.json) for the full output.

## Project Structure

```text
lead_enrichment_agent/
├── main.py             # Pipeline entry point
├── output.json         # Generated results
├── requirements.txt    # Pinned dependencies
├── .env.example        # Required environment variables
├── README.md
└── src/
    ├── __init__.py
    ├── crawler.py      # Playwright crawler and subpage discovery
    ├── cleaner.py      # HTML cleaning and link preservation
    ├── extractor.py    # Groq client, retries, prompt
    ├── models.py       # Pydantic schemas (LeadProfile, TeamMember)
    └── verifier.py     # Grounding checks and confidence scoring
```

## Setup

```bash
git clone https://github.com/lucky-sanchar/lead-enrichment-agent.git
cd lead_enrichment_agent

python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

python -m pip install -r requirements.txt
python -m playwright install chromium
```

Create a `.env` file (see `.env.example`):

```text
GROQ_API_KEY=your_groq_api_key_here
```

## Usage

```bash
# Run the three assignment targets (default)
python main.py

# Run on any list of domains
python main.py stripe.com notion.so

# Choose a custom output file
python main.py postman.com -o my_output.json
```

For each domain the agent crawls the site, extracts and verifies a lead profile, and writes all profiles to `output.json`.

## Output Schema

Each entry in `output.json` follows the `LeadProfile` model:

| Field | Description |
|---|---|
| `domain` | Company domain |
| `company_overview` | Two-sentence summary |
| `target_audience_icp` | Ideal customer profile |
| `contact_points` | Verified email addresses |
| `key_leadership` | List of `{name, role, linkedin_url}` |
| `data_confidence_score` | Float between 0.0 and 1.0 |

## Design Decisions

- **Evidence over assumptions:** an empty list is returned instead of guessing. Supabase and Vapi do not publish leadership pages, so their leadership lists are small or empty by design.
- **Defense in depth:** customer testimonials are excluded by a prompt rule *and* a deterministic verifier check.
- **Resilience:** per-domain isolation, per-page error handling, and retries only where retrying can help.
- **Auditability:** `debug/<domain>.txt` stores the exact text sent to the LLM.
- **Easy model swaps:** model names retire often, so the model lives in a single constant (`MODEL_NAME` in `src/extractor.py`).

## Known Limitations

- LLM output can vary slightly between runs, even at low temperature.
- The testimonial guard is a heuristic: a real executive who appears only inside a quotation could be dropped (a warning is printed whenever something is removed).
- Only on-site information is used. Leaders without a profile link on the site get `linkedin_url: null`, and no external sources (LinkedIn, Crunchbase) are queried.
- The crawler does not parse `robots.txt` and fetches at most 7 public pages per domain.
- Each run sends at most 18,000 characters to the LLM, so very large sites are sampled rather than fully read.
