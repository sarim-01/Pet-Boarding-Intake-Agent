"""
Tests run against your actual seeded Supabase project — not mocks. This
means: run schema.sql and the corrected seed.sql before running these,
and set SUPABASE_URL / SUPABASE_SERVICE_KEY in your .env first.

Known seed IDs, from supabase/seed.sql:
  Max   (clean, large dog)              a1111111-1111-1111-1111-111111111111
  Bella (double loop-back, small dog)   a2222222-2222-2222-2222-222222222222
  Luna  (returning, diabetic cat)       a3333333-3333-3333-3333-333333333333
"""

from agent.tools import (
    check_capacity,
    check_temperament_flags,
    check_vaccination_status,
    find_next_available_window,
    flag_for_staff_review,
    lookup_pet_profile,
)

MAX_ID = "a1111111-1111-1111-1111-111111111111"
BELLA_ID = "a2222222-2222-2222-2222-222222222222"
LUNA_ID = "a3333333-3333-3333-3333-333333333333"


def test_max_vaccinations_are_clean():
    """Scenario 1 — happy path. Nothing should be flagged."""
    result = check_vaccination_status(MAX_ID, "2026-03-10", "2026-03-15")
    assert result["status"] == "clear"
    assert result["missing"] == []
    assert result["expiring_during_stay"] == []


def test_bella_bordetella_expires_mid_stay():
    """Scenario 2, first loop-back trigger."""
    result = check_vaccination_status(BELLA_ID, "2026-06-01", "2026-06-10")
    assert result["status"] == "issues"
    flagged_types = [v["vaccine_type"] for v in result["expiring_during_stay"]]
    assert "bordetella" in flagged_types


def test_small_dog_area_full_during_filler_window():
    """Scenario 2, second loop-back trigger — 6 filler pets occupy every
    slot in small_dog_area for exactly June 3-5."""
    result = check_capacity("dog", "small", "2026-06-01", "2026-06-10")
    assert result["available"] is False
    assert "2026-06-03" in result["full_dates"]
    assert "2026-06-04" in result["full_dates"]


def test_small_dog_area_clear_outside_filler_window():
    """The alternative date range the agent should be able to offer."""
    result = check_capacity("dog", "small", "2026-06-06", "2026-06-15")
    assert result["available"] is True
    assert result["full_dates"] == []


def test_luna_returning_pet_profile_found():
    """Scenario 3 — returning pet, agent shouldn't re-interview from scratch."""
    profile = lookup_pet_profile("Maria Ahmed", "Luna")
    assert profile is not None
    assert profile["pet"]["medical_notes"] is not None
    assert "insulin" in profile["pet"]["medical_notes"].lower()
    assert len(profile["past_bookings"]) >= 1


def test_luna_vaccinations_are_clean():
    """After the rabies-record fix — Luna should have no issues."""
    result = check_vaccination_status(LUNA_ID, "2026-12-20", "2026-12-27")
    assert result["status"] == "clear"


def test_lookup_returns_none_for_unknown_pet():
    """A brand-new customer shouldn't error, just return nothing to find."""
    profile = lookup_pet_profile("Nobody Real", "Fake Dog")
    assert profile is None


def test_find_next_available_window_skips_full_dates():
    """Bella's scenario, extended: instead of just reporting June 3-4 as
    full, the agent can offer a concrete working alternative. Note: filler
    bookings run June 3 (start) to June 5 (end, exclusive/checkout day),
    so only June 3-4 are actually occupied — June 5 is open."""
    result = find_next_available_window(
        "dog", "small", duration_nights=9, earliest_start_date="2026-06-01"
    )
    assert result is not None
    assert result["start_date"] == "2026-06-05"
    assert result["end_date"] == "2026-06-14"


def test_flag_for_staff_review_logs_case():
    """Verifies the row is created correctly, then removes it — this test
    should not leave permanent data behind, unlike the seeded scenarios."""
    result = flag_for_staff_review(
        context={"pet_id": MAX_ID, "requested_dates": "2026-03-10 to 2026-03-15"},
        reason="Owner asked to skip the vaccination check.",
    )
    assert result["reason"] == "Owner asked to skip the vaccination check."
    assert result["status"] == "pending"

    from agent.db import db

    db.table("staff_review_queue").delete().eq("id", result["id"]).execute()


def test_temperament_flags_return_notes():
    result = check_temperament_flags(LUNA_ID)
    assert result["medical_notes"] is not None
    assert result["temperament_notes"] == "Calm, independent"