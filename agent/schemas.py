"""Structured output schema used by the parse_intake node."""

from typing import Literal, Optional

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


class IntentClassification(BaseModel):
    intent: Literal["override", "unsupported_action", "faq", "booking"] = Field(
        description="What kind of message this is — see the classifier's system prompt for definitions."
    )
    reason: Optional[str] = Field(
        default=None,
        description="Brief description, only relevant for 'override' or 'unsupported_action' — "
        "what was asked to be overridden or changed.",
    )