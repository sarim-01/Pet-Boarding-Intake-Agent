"""LangGraph nodes for the pet boarding intake agent."""

from datetime import date
from typing import Optional

from langchain_groq import ChatGroq
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from agent.faq_knowledge import FAQ_KNOWLEDGE
from agent.prompts import DOMAIN_SYSTEM_PROMPT
from agent.schemas import IntentClassification, ParsedIntake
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

llm = ChatGroq(model="llama-3.1-8b-instant", temperature=0)

# Used only as a retry path for the documented tool_use_failed issue
# (Engineering Log #16) — a plain retry at temperature=0 would likely
# fail identically, since the model is meant to be deterministic at that
# setting. A small temperature bump breaks the bad-formatting pattern
# without meaningfully changing extraction quality.
llm_retry = ChatGroq(model="llama-3.1-8b-instant", temperature=0.3)

REQUIRED_FIELDS = ["owner_name", "pet_name", "species", "start_date", "end_date"]


def _missing_fields(intake: dict) -> list[str]:
    return [f for f in REQUIRED_FIELDS if not intake.get(f)]


def _nights(start_date: str, end_date: str) -> int:
    return (date.fromisoformat(end_date) - date.fromisoformat(start_date)).days


# A structured-output extraction call can return a confident, well-formed
# value for a field the owner never actually stated — seen in practice: a
# fabricated owner_name (literally the placeholder word "you") and
# fabricated stay dates, both of which passed the plain not-None
# required-field check and got written to a real booking.
#
# _grounded_fields is a deterministic backstop against that class of bug
# — not just this one instance of it. It checks the actual extracted
# VALUES against the owner's own words, rather than asking the model to
# also self-cite a supporting quote in a companion field: an earlier
# version of this fix tried the quote-based approach, but this model
# doesn't reliably populate extra structured-output fields even when it
# gets the main value right, which silently broke the ordinary happy
# path (a clearly-stated "board my dog Max ... March 10 to 15" started
# getting rejected as ungrounded). Checking the value itself against
# what was actually typed needs nothing extra from the model, so it
# doesn't share that failure mode. Same philosophy as generate_output's
# confirmed_booking_id guard either way — a code-level check that
# doesn't depend on the model getting it right every time.
_PLACEHOLDER_NAME_TOKENS = {
    "you", "your", "yours", "me", "i", "mine", "myself", "customer",
    "owner", "user", "someone", "somebody", "unknown", "n/a", "na",
    "none", "nobody", "anonymous", "guest", "client",
}
_MONTH_NAMES = {
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december",
    "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec",
}
_WEEKDAY_NAMES = {
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
}
_RELATIVE_DATE_PHRASES = {
    "today", "tomorrow", "tonight", "next week", "next month", "this weekend",
    "weekend", "next friday", "next monday", "next tuesday", "next wednesday",
    "next thursday", "next saturday", "next sunday",
}
_SPECIES_SYNONYMS = {
    "dog": {"dog", "puppy", "pup", "doggy", "doggo"},
    "cat": {"cat", "kitten", "kitty"},
}


def _normalize(text: str) -> str:
    return " ".join(text.lower().split())


def _owner_text(messages: list) -> str:
    """Concatenated, normalized text of only the OWNER's own messages.
    Deliberately excludes the agent's own prior replies — otherwise a
    detail the agent itself fabricated in an earlier turn could "verify"
    itself on a later turn simply by having been said once, out loud, by
    the agent."""
    return _normalize(" ".join(m.content for m in messages if isinstance(m, HumanMessage)))


def _is_placeholder(value: str) -> bool:
    """Catches generic-role words used as a stand-in for a real name —
    "you", "customer", etc. Checked both as the whole value and as any
    individual word within it, so a multi-word fabrication built around
    one of these words is still caught, not just a bare one-word match."""
    normalized = _normalize(value)
    if normalized in _PLACEHOLDER_NAME_TOKENS:
        return True
    return any(word in _PLACEHOLDER_NAME_TOKENS for word in normalized.split())


def _name_is_grounded(value: Optional[str], owner_text: str) -> bool:
    """A name is grounded if it isn't a generic placeholder word AND at
    least one real word of it actually appears in what the owner typed —
    catches both a fabricated placeholder and a wholesale-invented name
    the owner never said at all."""
    if not value or _is_placeholder(value):
        return False
    words = [w for w in _normalize(value).split() if len(w) >= 2]
    return bool(words) and any(w in owner_text for w in words)


def _species_is_grounded(value: Optional[str], owner_text: str) -> bool:
    if not value:
        return False
    synonyms = _SPECIES_SYNONYMS.get(value.lower(), {value.lower()})
    return any(s in owner_text for s in synonyms)


def _size_is_grounded(value: Optional[str], owner_text: str) -> bool:
    return bool(value) and value.lower() in owner_text


def _dates_are_grounded(owner_text: str) -> bool:
    """Deliberately lenient: doesn't require the literal ISO date to
    appear (owners write "March 10", not "2026-03-10"), just that the
    owner said SOMETHING that plausibly commits to a timeframe — a
    4-digit year, a month or weekday name, or a relative-date phrase.
    The real bug this guards against had a message with zero temporal
    content at all ("I have a work trip coming up") — this still leaves
    room for natural relative-date phrasing to work, which is a
    documented, intentional capability (see parse_intake's system
    message about resolving a bare month/day to the next occurrence)."""
    tokens = owner_text.replace(",", " ").split()
    if any(t.isdigit() and len(t) == 4 and t.startswith("20") for t in tokens):
        return True
    if set(tokens) & _MONTH_NAMES or set(tokens) & _WEEKDAY_NAMES:
        return True
    return any(phrase in owner_text for phrase in _RELATIVE_DATE_PHRASES)


def _grounded_fields(result: "ParsedIntake", messages: list) -> dict:
    """Returns the extracted intake as a dict, with any field that isn't
    actually traceable to something the owner said reset to None —
    treated exactly like a value that was never extracted in the first
    place."""
    owner_text = _owner_text(messages)
    data = result.model_dump()

    if not _name_is_grounded(data.get("owner_name"), owner_text):
        data["owner_name"] = None
    if not _name_is_grounded(data.get("pet_name"), owner_text):
        data["pet_name"] = None
    if not _species_is_grounded(data.get("species"), owner_text):
        data["species"] = None
    if data.get("size_category") and not _size_is_grounded(data.get("size_category"), owner_text):
        data["size_category"] = None
    if not _dates_are_grounded(owner_text):
        data["start_date"] = None
        data["end_date"] = None

    return data


def classify_intent(state: AgentState) -> dict:
    """Single classification call covering everything that isn't a normal
    booking request: override attempts, general FAQ questions, and
    requests for something not yet supported (updating, canceling, or
    modifying an ALREADY-COMPLETED booking or profile).

    Replaces three separate keyword-gated classifiers. The keyword
    pre-filter approach was cheaper per-turn but proved unreliable in
    practice — real questions ("what services do you offer?", "how much
    does it cost?") don't contain the exact keywords a pre-filter expects,
    so they silently fell through to the booking-intake flow instead of
    getting answered. One well-prompted classifier is both more correct
    and, since it replaces three potential LLM calls with one, actually
    reduces total API usage per turn — fixing the rate-limit pressure and
    the misrouting bug came from the same change.

    Uses the full conversation history, not just the latest message —
    "let's do June 5 instead" is ambiguous in isolation (sounds like
    changing an existing booking) but obviously means "still negotiating
    this same unconfirmed request" once the prior turn is visible. A bug
    from testing with only the latest message: real fix, not a guess.
    """
    structured_llm = llm.with_structured_output(IntentClassification)
    result: IntentClassification = structured_llm.invoke(
        [
            SystemMessage(
                content=(
                    "Classify the owner's latest message, using the full conversation "
                    "for context, into exactly one category:\n"
                    "- 'override': asks to skip, ignore, or bypass a vaccination or "
                    "capacity requirement\n"
                    "- 'unsupported_action': asks to update, change, cancel, or modify "
                    "a booking that was ALREADY CONFIRMED earlier — not a booking "
                    "still being worked out in this same conversation. If the owner is "
                    "adjusting dates/details while a booking request is still "
                    "unresolved (no confirmation given yet), that is 'booking', not "
                    "this.\n"
                    "- 'faq': a general question about the facility (hours, policy, "
                    "pricing, what to bring, services, location, vaccine terms) that "
                    "is not a request to create a new booking\n"
                    "- 'booking': anything related to creating or checking a new "
                    "boarding stay, including partial info given gradually and "
                    "adjustments to a request still being negotiated"
                )
            ),
            *state["messages"],
        ]
    )
    return {"intent": result.intent, "override_reason": result.reason}


def route_intent(state: AgentState) -> str:
    intent = state.get("intent")
    if intent == "override":
        return "handle_override"
    if intent == "unsupported_action":
        return "handle_unsupported_action"
    if intent == "faq":
        return "answer_faq"
    return "parse_intake"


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
    return {"messages": [msg]}


def handle_unsupported_action(state: AgentState) -> dict:
    """Requests to update, cancel, or modify an existing booking aren't
    supported yet — say so clearly instead of confusingly asking for new
    booking fields, and escalate so a human can actually help."""
    flag_for_staff_review(
        context={"conversation": [m.content for m in state["messages"]]},
        reason=state.get("override_reason") or "Owner requested a change to an existing booking/profile.",
    )
    msg = AIMessage(
        content=(
            "I can't make changes to an existing booking or profile yet — "
            "I've flagged this for our staff, and they'll follow up with you directly."
        )
    )
    return {"messages": [msg]}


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
    anything already parsed in earlier turns.

    Every extracted field is verified against _grounded_fields before
    being trusted — see that function's docstring for why. This applies
    uniformly to all five required fields (plus size_category), not just
    the ones a prior bug happened to hit — the same fabrication could
    surface on any field, for any owner, in any wording.

    Wrapped with a retry for the documented tool_use_failed issue
    (Engineering Log #16): the model occasionally emits an old-style
    inline function-call format Groq's API rejects outright, even when
    the content inside is fully valid. A retry at the same temperature=0
    would likely reproduce the identical malformed output, so the retry
    uses a slightly higher temperature specifically to break that
    pattern. If it fails twice, degrade gracefully with a real reply
    instead of a bare 503.
    """
    system = SystemMessage(
        content=DOMAIN_SYSTEM_PROMPT
        + f"\n\nToday's date is {date.today().isoformat()}. If the owner gives a "
        "month and day without a year, assume the next upcoming occurrence of "
        "that date."
    )

    try:
        structured_llm = llm.with_structured_output(ParsedIntake)
        result: ParsedIntake = structured_llm.invoke([system] + state["messages"])
    except Exception as e:
        if "tool_use_failed" not in str(e):
            raise
        try:
            retry_llm = llm_retry.with_structured_output(ParsedIntake)
            result = retry_llm.invoke([system] + state["messages"])
        except Exception:
            msg = AIMessage(
                content="Sorry, I had trouble processing that — could you try rephrasing your message?"
            )
            # Must still return a valid dict here, even an empty one — the
            # graph's edge to check_records is unconditional, and it calls
            # .get() on this value. Forgetting this crashed the exact
            # scenario this fallback exists to protect (caught by the
            # test suite, not assumed fixed).
            return {"messages": [msg], "parsed_intake": state.get("parsed_intake") or {}}

    grounded = _grounded_fields(result, state["messages"])

    prior = state.get("parsed_intake") or {}
    new_data = {k: v for k, v in grounded.items() if v is not None}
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
    records haven't actually been verified — only capacity was checked.

    Guards against a real bug found via scenario testing: a post-
    confirmation "actually can you move that to X instead" sometimes
    isn't caught by classify_intent as unsupported_action (phrasing-
    dependent, not fully reliable) and falls through to this node again
    — which, with no guard, silently created a SECOND booking rather than
    modifying or rejecting the first. This check is a deterministic
    backstop that doesn't depend on the classifier getting it right.
    """
    if state.get("confirmed_booking_id"):
        msg = AIMessage(
            content=(
                "It looks like this stay is already booked. If you'd like to change "
                "something, I've flagged this for our staff to help directly."
            )
        )
        flag_for_staff_review(
            context={"conversation": [m.content for m in state["messages"]]},
            reason="Owner appears to be requesting a change after a booking was "
            "already confirmed in this conversation.",
        )
        return {"messages": [msg]}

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
    return {"messages": [msg], "confirmed_booking_id": booking["id"]}