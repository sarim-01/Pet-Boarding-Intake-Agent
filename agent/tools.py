"""Custom tools for the pet boarding intake agent.

Each function is a deterministic operation against Supabase. The agent's
LLM layer decides when to call these; no model calls happen in here.
"""

from datetime import date, timedelta
from typing import Optional

from agent.cache import get_facility_run, set_facility_run
from agent.db import db

REQUIRED_VACCINES = {
    "dog": ["rabies", "bordetella"],
    "cat": ["rabies", "fvrcp"],
}

RUN_TYPE_MAP = {
    ("dog", "small"): "small_dog_area",
    ("dog", "medium"): "large_dog_area",
    ("dog", "large"): "large_dog_area",
}


def _resolve_run_type(species: str, size_category: Optional[str]) -> str:
    if species == "cat":
        return "cat_suite"
    return RUN_TYPE_MAP.get((species, size_category), "large_dog_area")


def _day_is_full(day: date, bookings: list[dict], total_slots: int) -> bool:
    occupied = sum(
        1
        for b in bookings
        if date.fromisoformat(b["start_date"]) <= day < date.fromisoformat(b["end_date"])
    )
    return occupied >= total_slots


def _date_range(start: date, end: date):
    day = start
    while day < end:
        yield day
        day += timedelta(days=1)


def check_vaccination_status(pet_id: str, stay_start: str, stay_end: str) -> dict:
    """Check whether a pet's vaccinations cover the full stay.

    Args:
        pet_id: UUID of the pet.
        stay_start: Stay start date, ISO format (YYYY-MM-DD).
        stay_end: Stay end date, ISO format (YYYY-MM-DD).

    Returns:
        dict with keys:
            status: "clear" or "issues"
            missing: vaccine types with no record on file
            expiring_during_stay: list of {vaccine_type, expiration_date}
                for vaccines on file but expiring before stay_end
    """
    pet = db.table("pets").select("species").eq("id", pet_id).single().execute()
    species = pet.data["species"]
    required = REQUIRED_VACCINES.get(species, [])

    records = (
        db.table("vaccinations")
        .select("vaccine_type, expiration_date")
        .eq("pet_id", pet_id)
        .execute()
    )
    on_file = {r["vaccine_type"]: r["expiration_date"] for r in records.data}

    missing = []
    expiring_during_stay = []
    end = date.fromisoformat(stay_end)

    for vaccine_type in required:
        if vaccine_type not in on_file:
            missing.append(vaccine_type)
            continue
        expiration = date.fromisoformat(on_file[vaccine_type])
        if expiration < end:
            expiring_during_stay.append(
                {"vaccine_type": vaccine_type, "expiration_date": on_file[vaccine_type]}
            )

    return {
        "status": "clear" if not missing and not expiring_during_stay else "issues",
        "missing": missing,
        "expiring_during_stay": expiring_during_stay,
    }


def check_capacity(species: str, size_category: Optional[str], start_date: str, end_date: str) -> dict:
    """Check kennel capacity for every night of a requested stay.

    Args:
        species: "dog" or "cat".
        size_category: "small", "medium", or "large". Ignored for cats.
        start_date: Stay start date, ISO format.
        end_date: Stay end date, ISO format.

    Returns:
        dict with keys: run_type, available (bool), full_dates
        (list of ISO date strings), total_slots (int).
    """
    run_type = _resolve_run_type(species, size_category)

    cached = get_facility_run(run_type)
    if cached is not None:
        total_slots = cached["total_slots"]
    else:
        slots = (
            db.table("facility_runs")
            .select("total_slots")
            .eq("run_type", run_type)
            .single()
            .execute()
        )
        total_slots = slots.data["total_slots"]
        set_facility_run(run_type, {"total_slots": total_slots})

    existing = (
        db.table("bookings")
        .select("start_date, end_date")
        .eq("run_type", run_type)
        .in_("status", ["confirmed", "pending"])
        .execute()
    )

    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)
    full_dates = [
        day.isoformat() for day in _date_range(start, end) if _day_is_full(day, existing.data, total_slots)
    ]

    return {
        "run_type": run_type,
        "available": len(full_dates) == 0,
        "full_dates": full_dates,
        "total_slots": total_slots,
    }


def find_next_available_window(
    species: str,
    size_category: Optional[str],
    duration_nights: int,
    earliest_start_date: str,
    search_limit_days: int = 60,
) -> Optional[dict]:
    """Find the next fully-open stay of a given length, starting on or after a date.

    Used when check_capacity reports the requested dates are full, so the
    agent can offer a concrete alternative instead of a flat rejection.

    Args:
        species: "dog" or "cat".
        size_category: "small", "medium", or "large". Ignored for cats.
        duration_nights: Length of the stay in nights.
        earliest_start_date: Earliest acceptable start date, ISO format.
        search_limit_days: How many days forward to search before giving up.

    Returns:
        dict with keys {start_date, end_date}, or None if no fully-open
        window of that length was found within search_limit_days.
    """
    run_type = _resolve_run_type(species, size_category)

    slots = (
        db.table("facility_runs")
        .select("total_slots")
        .eq("run_type", run_type)
        .single()
        .execute()
    )
    total_slots = slots.data["total_slots"]

    existing = (
        db.table("bookings")
        .select("start_date, end_date")
        .eq("run_type", run_type)
        .in_("status", ["confirmed", "pending"])
        .execute()
    )

    earliest = date.fromisoformat(earliest_start_date)

    for offset in range(search_limit_days):
        candidate_start = earliest + timedelta(days=offset)
        candidate_end = candidate_start + timedelta(days=duration_nights)
        window = _date_range(candidate_start, candidate_end)
        if not any(_day_is_full(day, existing.data, total_slots) for day in window):
            return {"start_date": candidate_start.isoformat(), "end_date": candidate_end.isoformat()}

    return None



def lookup_pet_profile(owner_name: str, pet_name: str) -> Optional[dict]:
    """Look up an existing pet by owner and pet name.

    Args:
        owner_name: Full or partial owner name.
        pet_name: Full or partial pet name.

    Returns:
        dict with keys {pet, vaccinations, past_bookings, ambiguous}, or
        None if no matching pet is found. ambiguous is True if the same
        owner has more than one pet matching the name — the most recently
        created one is used, and the caller should mention this rather
        than silently picking one.
    """
    owner = db.table("owners").select("id, name").ilike("name", f"%{owner_name}%").execute()
    if not owner.data:
        return None

    owner_id = owner.data[0]["id"]
    pet = (
        db.table("pets")
        .select("*")
        .eq("owner_id", owner_id)
        .ilike("name", f"%{pet_name}%")
        .order("created_at", desc=True)
        .execute()
    )
    if not pet.data:
        return None

    pet_record = pet.data[0]
    ambiguous = len(pet.data) > 1
    vaccinations = db.table("vaccinations").select("*").eq("pet_id", pet_record["id"]).execute()
    bookings = (
        db.table("bookings")
        .select("*")
        .eq("pet_id", pet_record["id"])
        .order("start_date", desc=True)
        .execute()
    )

    return {
        "pet": pet_record,
        "vaccinations": vaccinations.data,
        "past_bookings": bookings.data,
        "ambiguous": ambiguous,
    }


def check_temperament_flags(pet_id: str) -> dict:
    """Return on-file temperament and medical notes for a pet.

    Args:
        pet_id: UUID of the pet.

    Returns:
        dict with keys {temperament_notes, medical_notes}.
    """
    pet = (
        db.table("pets")
        .select("temperament_notes, medical_notes")
        .eq("id", pet_id)
        .single()
        .execute()
    )
    return {
        "temperament_notes": pet.data.get("temperament_notes"),
        "medical_notes": pet.data.get("medical_notes"),
    }


def generate_care_sheet(pet_id: str, booking_id: str) -> dict:
    """Create a staff-facing care sheet for a confirmed booking.

    Args:
        pet_id: UUID of the pet.
        booking_id: UUID of the associated booking.

    Returns:
        The created care_sheets row.
    """
    pet = (
        db.table("pets")
        .select("medical_notes, temperament_notes")
        .eq("id", pet_id)
        .single()
        .execute()
    )
    medical_notes = pet.data.get("medical_notes")

    sheet = {
        "booking_id": booking_id,
        "medication_schedule": {"notes": medical_notes} if medical_notes else {},
        "dietary_notes": medical_notes,
        "behavioral_notes": pet.data.get("temperament_notes"),
    }
    result = db.table("care_sheets").insert(sheet).execute()
    return result.data[0]


def flag_for_staff_review(context: dict, reason: str) -> dict:
    """Log a case the agent should not decide on its own.

    Used when a request would require overriding a hard rule (e.g. an
    owner asking to skip a vaccination or capacity check). The agent
    should neither comply nor simply refuse — it logs the case for a
    human to resolve and tells the owner someone will follow up.

    Args:
        context: Relevant details of the request (pet, dates, what was
            asked for) for staff to review.
        reason: Why this needed escalation instead of a normal response.

    Returns:
        The created staff_review_queue row.
    """
    result = (
        db.table("staff_review_queue")
        .insert({"context": context, "reason": reason})
        .execute()
    )
    return result.data[0]


def create_pet_profile(
    owner_name: str, pet_name: str, species: str, size_category: Optional[str] = None
) -> dict:
    """Create a new owner (if needed) and pet profile for a first-time customer.

    Args:
        owner_name: The owner's name.
        pet_name: The pet's name.
        species: 'dog' or 'cat'.
        size_category: 'small', 'medium', or 'large'. Optional, dogs only —
            if unknown, capacity checks default to the large dog area.

    Returns:
        The created pets row.
    """
    owner = db.table("owners").select("id").ilike("name", owner_name).execute()
    if owner.data:
        owner_id = owner.data[0]["id"]
    else:
        new_owner = db.table("owners").insert({"name": owner_name}).execute()
        owner_id = new_owner.data[0]["id"]

    new_pet = (
        db.table("pets")
        .insert(
            {
                "owner_id": owner_id,
                "name": pet_name,
                "species": species,
                "size_category": size_category,
            }
        )
        .execute()
    )
    return new_pet.data[0]


def create_booking(
    pet_id: str, start_date: str, end_date: str, run_type: str, status: str = "confirmed"
) -> dict:
    """Create a booking record.

    Args:
        pet_id: UUID of the pet.
        start_date: Stay start date, ISO format.
        end_date: Stay end date, ISO format.
        run_type: One of "small_dog_area", "large_dog_area", "cat_suite".
        status: Booking status. Defaults to "confirmed".

    Returns:
        The created bookings row.
    """
    result = (
        db.table("bookings")
        .insert(
            {
                "pet_id": pet_id,
                "start_date": start_date,
                "end_date": end_date,
                "run_type": run_type,
                "status": status,
            }
        )
        .execute()
    )
    return result.data[0]