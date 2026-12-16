"""Post-extraction verification: keep only facts grounded in the crawled source text."""

import re

from src.models import LeadProfile

# Evidence-based completeness score (components sum to 1.0).
BASE_SCORE = 0.4  # company overview and ICP were produced
CONTACT_BONUS = 0.2  # at least one verified email
LEADERSHIP_BONUS = 0.2  # at least one verified leader
LINKEDIN_BONUS = 0.2  # at least one verified LinkedIn profile

# A name that always appears shortly after a quotation mark is a testimonial author.
QUOTE_CHARS = ('"', "\u201c", "\u201d")
TESTIMONIAL_WINDOW_CHARS = 120


def _normalize_url(url: str) -> str:
    return url.strip().lower().rstrip("/")


def _is_testimonial_author(name: str, source_text: str) -> bool:
    """Return True if every mention of the name directly follows a quotation mark."""
    mentions = [m.start() for m in re.finditer(re.escape(name.strip()), source_text, re.IGNORECASE)]
    if not mentions:
        return False

    for start in mentions:
        preceding = source_text[max(0, start - TESTIMONIAL_WINDOW_CHARS):start]
        if not any(char in preceding for char in QUOTE_CHARS):
            return False
    return True


def verify_profile(profile: LeadProfile, source_text: str, domain: str) -> LeadProfile:
    """Drop any email, person or LinkedIn URL that is not grounded in the source text.

    The final confidence score is capped by an evidence-based completeness score, so it
    can never exceed what the verified data actually supports.
    """
    source_lower = source_text.lower()

    verified_emails = []
    for email in dict.fromkeys(e.strip() for e in profile.contact_points):
        if email.lower() in source_lower:
            verified_emails.append(email)
        else:
            print(f"  [WARN] Dropped unverified email: {email}")

    verified_team = []
    for member in profile.key_leadership:
        if member.name.strip().lower() not in source_lower:
            print(f"  [WARN] Dropped unverified person: {member.name}")
            continue

        if _is_testimonial_author(member.name, source_text):
            print(f"  [WARN] Dropped likely customer testimonial author: {member.name}")
            continue

        linkedin = member.linkedin_url
        if linkedin and _normalize_url(linkedin) not in source_lower:
            print(f"  [WARN] Dropped unverified LinkedIn URL for {member.name}: {linkedin}")
            linkedin = None

        verified_team.append(member.model_copy(update={"linkedin_url": linkedin}))

    evidence_score = BASE_SCORE
    if verified_emails:
        evidence_score += CONTACT_BONUS
    if verified_team:
        evidence_score += LEADERSHIP_BONUS
    if any(member.linkedin_url for member in verified_team):
        evidence_score += LINKEDIN_BONUS

    final_score = round(min(profile.data_confidence_score, evidence_score), 2)

    return profile.model_copy(
        update={
            "domain": domain,
            "contact_points": verified_emails,
            "key_leadership": verified_team,
            "data_confidence_score": final_score,
        }
    )