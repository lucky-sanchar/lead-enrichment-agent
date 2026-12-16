"""Pydantic data models for structured lead enrichment output."""

from typing import Optional

from pydantic import BaseModel, Field


class TeamMember(BaseModel):
    """Represents a key leader or team member at the company."""

    name: str = Field(..., description="Full name of the team member.")
    role: str = Field(..., description="Job title or role (e.g., CEO, Co-Founder, CTO).")
    linkedin_url: Optional[str] = Field(
        default=None,
        description="LinkedIn profile URL if explicitly found on the site, otherwise null.",
    )
    linkedin_source: Optional[str] = Field(
        default=None, description="Set by the system. Always null."
    )


class LeadProfile(BaseModel):
    """Structured lead enrichment profile for a single company domain."""

    domain: str = Field(..., description="The company's website domain (e.g., supabase.com).")
    company_overview: str = Field(
        ...,
        description="A concise 2-sentence overview of what the company builds and does.",
    )
    target_audience_icp: str = Field(
        ...,
        description="The company's Ideal Customer Profile (ICP) or target audience.",
    )
    contact_points: list[str] = Field(
        default_factory=list,
        description="List of verified contact email addresses found on the website.",
    )
    key_leadership: list[TeamMember] = Field(
        default_factory=list,
        description="List of key leadership or team members explicitly mentioned on the site.",
    )
    data_confidence_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description=(
            "Confidence score between 0.0 and 1.0 reflecting how complete and "
            "explicitly supported the extracted data is from the provided website text."
        ),
    )