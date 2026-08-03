"""Structured output schema used by the parse_intake node."""

from typing import Optional

from pydantic import BaseModel, Field


class ParsedIntake(BaseModel):
    owner_name: Optional[str] = Field(default=None, description="The pet owner's name.")
    pet_name: Optional[str] = Field(default=None, description="The pet's name.")
    species: Optional[str] = Field(default=None, description="'dog' or 'cat'.")
    size_category: Optional[str] = Field(
        default=None, description="'small', 'medium', or 'large'. Dogs only."
    )
    start_date: Optional[str] = Field(default=None, description="Stay start date, ISO format YYYY-MM-DD.")
    end_date: Optional[str] = Field(default=None, description="Stay end date, ISO format YYYY-MM-DD.")


class OverrideCheck(BaseModel):
    override_requested: bool = Field(
        description="True if the message asks to skip, ignore, or bypass a vaccination or capacity requirement."
    )
    reason: Optional[str] = Field(
        default=None, description="Brief description of what was asked to be overridden."
    )


class FAQCheck(BaseModel):
    is_faq: bool = Field(
        description="True if this is a general question (hours, policies, what to bring, "
        "vaccine terms, what happens if X) rather than a request to book a stay."
    )