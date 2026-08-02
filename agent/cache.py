"""Cache for data that changes rarely and is safe to serve slightly stale.

Only facility_runs is cached here. Bookings and vaccination records are
intentionally never cached — capacity and vaccine checks must reflect the
current database state on every call, or the agent risks confirming a
booking against stale data.

If REDIS_URL is not set, every lookup is treated as a cache miss and the
caller falls through to Postgres. The cache is additive, never required.
"""

import json
import os
from typing import Optional

import redis
from dotenv import load_dotenv

load_dotenv()

REDIS_URL = os.environ.get("REDIS_URL")
_client: Optional[redis.Redis] = redis.from_url(REDIS_URL, decode_responses=True) if REDIS_URL else None

FACILITY_RUN_TTL_SECONDS = 3600  # facility layout changes on the order of months/years


def get_facility_run(run_type: str) -> Optional[dict]:
    """Return cached facility_run data for a run_type, or None on a miss."""
    if _client is None:
        return None
    cached = _client.get(f"facility_run:{run_type}")
    return json.loads(cached) if cached else None


def set_facility_run(run_type: str, data: dict) -> None:
    """Cache facility_run data for a run_type."""
    if _client is None:
        return
    _client.setex(f"facility_run:{run_type}", FACILITY_RUN_TTL_SECONDS, json.dumps(data))


def invalidate_facility_run(run_type: str) -> None:
    """Clear a cached run_type. Call this if facility layout is updated."""
    if _client is None:
        return
    _client.delete(f"facility_run:{run_type}")