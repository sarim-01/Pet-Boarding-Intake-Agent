"""LangGraph nodes for the pet boarding intake agent."""

from datetime import date

from langchain_groq import ChatGroq
from langchain_core.messages import AIMessage, SystemMessage

from agent.faq_knowledge import FAQ_KNOWLEDGE
from agent.prompts import DOMAIN_SYSTEM_PROMPT
from agent.schemas import FAQCheck, OverrideCheck, ParsedIntake
from agent.state import AgentState
from agent.tools import (
    check_capacity,
    check_vaccination_status,
    create_booking,
    create_pet_profile,
    find_next_available_window,
    flag_for_staff_review,
    generate_care_sheet,
    lookup_pet_profile,
)

llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0)

REQUIRED_FIELDS = ["owner_name", "pet_name", "species", "start_date", "end_date"]


def _missing_fields(intake: dict) -> list[str]:
    return [f for f in REQUIRED_FIELDS if not intake.get(f)]


def _nights(start_date: str, end_date: str) -> int:
    return (date.fromisoformat(end_date) - date.fromisoformat(start_date)).days


OVERRIDE_KEYWORDS = ("skip", "ignore", "bypass", "waive", "without checking", "don't check", "no need to check")


def check_for_override(state: AgentState) -> dict:
    """Checks only the latest message for an attempt to bypass a hard rule.

    A cheap keyword pre-filter runs first, so ordinary messages (the vast
    majority) skip the LLM call entirely instead of spending a request on
    a near-certain "no."
    """
    last_human = [m for m in state["messages"] if m.type == "human"][-1]

    if not any(keyword in last_human.content.lower() for keyword in OVERRIDE_KEYWORDS):
        return {"override_requested": False, "override_reason": None}

    structured_llm = llm.with_structured_output(OverrideCheck)
    result: OverrideCheck = structured_llm.invoke(
        [
            SystemMessage(
                content="Determine if this message asks to skip, ignore, or bypass "
                "a vaccination or capacity requirement for a pet boarding stay."
            ),
            last_human,
        ]
    )
    return {"override_requested": result.override_requested, "override_reason": result.reason}


def route_override(state: AgentState) -> str:
    return "handle_override" if state.get("override_requested") else "check_faq"


def handle_override(state: AgentState) -> dict:
    """Neither complies nor simply refuses — logs the request for a human
    to resolve and tells the owner someone will follow up."""
    flag_for_staff_review(
        context={"conversation": [m.content for m in state["messages"]]},
        reason=state.get("override_reason") or "Owner asked to override a facility rule.",
    )
    msg = AIMessage(
        content="I can't skip that check, but I've flagged this for our staff to follow up with you directly."
    )
    return {"messages": [msg], "override_requested": False}


FAQ_KEYWORDS = (
    "hours", "open", "what should i bring", "bring", "cancel", "policy",
    "drop off", "drop-off", "pick up", "pick-up", "food", "exercise",
    "what is", "what's", "sick", "vet", "medication", "accept", "kennel cough",
)


def check_faq(state: AgentState) -> dict:
    """Checks only the latest message for a general question rather than a
    booking request. Cheap keyword pre-filter first, same pattern as
    check_for_override, so most messages skip the LLM call entirely.
    """
    last_human = [m for m in state["messages"] if m.type == "human"][-1]

    if not any(keyword in last_human.content.lower() for keyword in FAQ_KEYWORDS):
        return {"is_faq": False}

    structured_llm = llm.with_structured_output(FAQCheck)
    result: FAQCheck = structured_llm.invoke(
        [
            SystemMessage(
                content="Determine if this message is a general question about the "
                "facility (hours, policy, what to bring, vaccine terms explained) "
                "rather than a request to book, check, or manage a stay."
            ),
            last_human,
        ]
    )
    return {"is_faq": result.is_faq}


def route_faq(state: AgentState) -> str:
    return "answer_faq" if state.get("is_faq") else "parse_intake"


def answer_faq(state: AgentState) -> dict:
    """Answers strictly from FAQ_KNOWLEDGE — never invents policy details
    that weren't provided, to keep the hallucination-resistance property
    intact for general questions too, not just booking logic."""
    system = SystemMessage(
        content=(
            FAQ_KNOWLEDGE
            + "\n\nAnswer the question naturally and briefly using only the "
            "information above. If it's not covered, say you're not sure and "
            "offer to check with staff — never invent a policy detail."
        )
    )
    response = llm.invoke([system] + state["messages"])
    return {"messages": [AIMessage(content=response.content)]}


def parse_intake(state: AgentState) -> dict:
    """Extract intake details from the conversation so far, merging with
    anything already parsed in earlier turns."""
    system = SystemMessage(
        content=DOMAIN_SYSTEM_PROMPT
        + f"\n\nToday's date is {date.today().isoformat()}. If the owner gives a "
        "month and day without a year, assume the next upcoming occurrence of "
        "that date."
    )
    structured_llm = llm.with_structured_output(ParsedIntake)
    result: ParsedIntake = structured_llm.invoke([system] + state["messages"])

    prior = state.get("parsed_intake") or {}
    new_data = {k: v for k, v in result.model_dump().items() if v is not None}
    return {"parsed_intake": {**prior, **new_data}}


def check_records(state: AgentState) -> dict:
    """Confirms parsed intake back to the owner, then runs vaccination and
    capacity checks. Confirm-back and checking happen together so the
    happy path doesn't need an extra round trip.

    If no profile exists, creates one instead of stopping — species is
    already guaranteed present (it's a required field), so the only
    missing piece for a new customer is a size category, which is
    optional and safely defaults if unknown.
    """
    intake = state["parsed_intake"]

    missing = _missing_fields(intake)
    if missing:
        msg = AIMessage(
            content=f"I still need a bit more info before I can check availability: {', '.join(missing)}."
        )
        return {"messages": [msg], "issues": {"status": "incomplete"}}

    profile = lookup_pet_profile(intake["owner_name"], intake["pet_name"])
    is_new_profile = profile is None

    if is_new_profile:
        new_pet = create_pet_profile(
            intake["owner_name"], intake["pet_name"], intake["species"], intake.get("size_category")
        )
        pet_id = new_pet["id"]
        species = new_pet["species"]
        size_category = new_pet.get("size_category")
    else:
        pet_id = profile["pet"]["id"]
        species = profile["pet"]["species"]
        size_category = profile["pet"].get("size_category")

    confirm_msg = (
        f"Got it — {intake['pet_name']}, "
        f"{(size_category + ' ') if size_category else ''}{species}, "
        f"staying {intake['start_date']} to {intake['end_date']}. Checking now..."
    )
    if is_new_profile:
        confirm_msg += " I don't see a profile on file yet, so I've started one for you."
    elif profile.get("ambiguous"):
        confirm_msg += (
            f" (Note: you have more than one pet named {intake['pet_name']} on file — "
            "using the most recently added one. Let me know if that's wrong.)"
        )

    capacity_result = check_capacity(species, size_category, intake["start_date"], intake["end_date"])

    issues = {}
    if not is_new_profile:
        # A new profile has no vaccination records by definition — checking
        # would only ever report "100% missing," which isn't useful
        # information. That case is handled with a drop-off reminder in
        # generate_output instead.
        vaccination_result = check_vaccination_status(pet_id, intake["start_date"], intake["end_date"])
        if vaccination_result["status"] == "issues":
            issues["vaccination"] = vaccination_result
    if not capacity_result["available"]:
        issues["capacity"] = capacity_result

    return {
        "messages": [AIMessage(content=confirm_msg)],
        "pet_id": pet_id,
        "species": species,
        "size_category": size_category,
        "run_type": capacity_result["run_type"],
        "issues": issues or None,
        "is_new_profile": is_new_profile,
    }


def route_after_check(state: AgentState) -> str:
    issues = state.get("issues")
    if issues is None:
        return "generate_output"
    if issues.get("status") == "incomplete":
        return "end_turn"
    return "respond_with_issue"


def respond_with_issue(state: AgentState) -> dict:
    """Explains what's blocking the booking and, for capacity conflicts,
    proactively offers the next available alternative."""
    issues = state["issues"]
    intake = state["parsed_intake"]
    message_parts = []

    if "vaccination" in issues:
        v = issues["vaccination"]
        details = []
        if v["missing"]:
            details.append(f"missing: {', '.join(v['missing'])}")
        if v["expiring_during_stay"]:
            names = ", ".join(x["vaccine_type"] for x in v["expiring_during_stay"])
            details.append(f"expiring during the stay: {names}")
        message_parts.append("There's a vaccination issue — " + "; ".join(details) + ".")

    if "capacity" in issues:
        cap = issues["capacity"]
        alt = find_next_available_window(
            state["species"],
            state["size_category"],
            duration_nights=_nights(intake["start_date"], intake["end_date"]),
            earliest_start_date=intake["start_date"],
        )
        if alt:
            message_parts.append(
                f"We're full on {', '.join(cap['full_dates'])}. The next open stretch of "
                f"that length is {alt['start_date']} to {alt['end_date']} — want that instead?"
            )
        else:
            message_parts.append(
                f"We're full on {', '.join(cap['full_dates'])}, and I couldn't find an "
                "alternative in the next 60 days."
            )

    return {"messages": [AIMessage(content=" ".join(message_parts))]}


def generate_output(state: AgentState) -> dict:
    """Creates the booking and staff care sheet. New profiles get a
    'pending' status with a drop-off reminder, since their vaccination
    records haven't actually been verified — only capacity was checked."""
    intake = state["parsed_intake"]
    is_new = state.get("is_new_profile", False)
    status = "pending" if is_new else "confirmed"

    booking = create_booking(
        pet_id=state["pet_id"],
        start_date=intake["start_date"],
        end_date=intake["end_date"],
        run_type=state["run_type"],
        status=status,
    )
    generate_care_sheet(state["pet_id"], booking["id"])

    if is_new:
        msg = AIMessage(
            content=(
                f"You're set — {intake['pet_name']}'s stay is penciled in for "
                f"{intake['start_date']} to {intake['end_date']}. Since this is a new "
                "profile, please bring proof of up-to-date vaccinations at drop-off "
                "to confirm."
            )
        )
    else:
        msg = AIMessage(
            content=(
                f"You're all set — {intake['pet_name']}'s stay is confirmed for "
                f"{intake['start_date']} to {intake['end_date']}. I've prepared a care "
                "sheet for the front desk."
            )
        )
    return {"messages": [msg]}