"""Shared state definition for the intake agent's graph."""

from typing import Annotated, Optional, TypedDict

from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    parsed_intake: Optional[dict]
    pet_id: Optional[str]
    species: Optional[str]
    size_category: Optional[str]
    run_type: Optional[str]
    issues: Optional[dict]
    intent: Optional[str]
    override_reason: Optional[str]
    is_new_profile: Optional[bool]
    confirmed_booking_id: Optional[str]