"""LLM-powered structured lead extraction using Groq and Pydantic."""

import json
import os
import time

import groq
from dotenv import load_dotenv
from groq import Groq
from pydantic import ValidationError

from src.models import LeadProfile

load_dotenv()

MODEL_NAME = "openai/gpt-oss-120b"
MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 5

# Transient failures worth retrying: network issues, rate limits, server errors
# and malformed model output. Anything else (bad API key, unknown model) fails fast.
RETRYABLE_ERRORS = (
    groq.APIConnectionError,
    groq.RateLimitError,
    groq.InternalServerError,
    ValidationError,
)


def extract_lead_profile(domain: str, cleaned_text: str) -> tuple[LeadProfile, dict]:
    """Extract a structured LeadProfile from cleaned website text using Groq."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key or api_key == "your_key_here":
        raise ValueError("GROQ_API_KEY is missing or not set in the .env file.")

    client = Groq(api_key=api_key)
    schema_json = json.dumps(LeadProfile.model_json_schema(), indent=2)

    system_prompt = (
        "You are an expert B2B lead research analyst. "
        "Extract company intelligence strictly from the provided website text and "
        "return ONLY a valid JSON object matching the exact schema below.\n\n"
        f"JSON Schema:\n{schema_json}\n\n"
        "Rules:\n"
        "- Rely ONLY on the provided text. Do not invent emails, people, or LinkedIn URLs.\n"
        "- Keep company_overview to exactly 2 concise sentences.\n"
        "- For key_leadership, include people who clearly hold a role AT the target company: "
        "founders, executives, and named officers (for example a General Counsel named as the "
        "company's compliance or grievance contact). Strictly EXCLUDE customer testimonials: "
        "a name and job title that appears right after a quotation is a customer of the "
        "company, not its leadership. Also exclude anyone whose employer is a different company.\n"
        "- Set a person's linkedin_url ONLY if that exact URL appears in the "
        "[EXTRACTED LINKS] section and clearly belongs to that person; otherwise use null.\n"
        "- If no emails or verified company leadership names are present, return an empty list [].\n"
        "- Set data_confidence_score between 0.0 and 1.0 based on how complete and "
        "explicitly supported the extracted data is."
    )

    user_prompt = f"Domain: {domain}\n\nWebsite Text:\n{cleaned_text}"

    last_error: Exception | None = None
    input_tokens = output_tokens = 0
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            completion = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.1,
            )
            input_tokens += completion.usage.prompt_tokens
            output_tokens += completion.usage.completion_tokens
            raw_json = completion.choices[0].message.content
            usage = {"input_tokens": input_tokens, "output_tokens": output_tokens}
            return LeadProfile.model_validate_json(raw_json), usage
        except RETRYABLE_ERRORS as exc:
            last_error = exc
            if attempt < MAX_RETRIES:
                wait_time = RETRY_DELAY_SECONDS * attempt
                print(
                    f"  [WARN] Transient error for {domain} "
                    f"(attempt {attempt}/{MAX_RETRIES}): {exc}. Retrying in {wait_time}s..."
                )
                time.sleep(wait_time)
        except Exception as exc:
            # Permanent failure (e.g. invalid API key or unknown model): retrying will not help.
            raise RuntimeError(f"Non-retryable error while processing {domain}: {exc}") from exc

    raise RuntimeError(
        f"Failed to extract lead profile for {domain} after {MAX_RETRIES} attempts."
    ) from last_error