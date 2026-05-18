"""
Task 11 — Availability Matrix & Scheduling Engine
AgriShield | feature/ahmad-ai branch

Manages provider availability via a 3D boolean numpy array (N × 7 × 14).
Handles slot finding, booking confirmation, travel buffer injection,
slot restoration on cancellation, and the 30-minute no-show watchdog.

Shape: matrix[provider_index, day_index, hour_index]
  provider_index: position in app.state.providers list
  day_index:      0 = today … 6 = +6 days
  hour_index:     0 = 6AM  … 13 = 7PM

Dependencies (all Ahmad's own work):
  - Task 5:  geo_utils.haversine_km()
  - Task 2:  providers.json with availability_matrix field (7×14 bool)
  - Task 9:  match_provider() provides ranked provider list
  - database.py stub: bookings table

Consumed by:
  - Task 13: POST /api/book  → find_next_slot + lock_slot
  - Task 9:  next_available_slot field in match response
  - POST /api/webhooks/cancellation → restore_slot
"""

from __future__ import annotations

import asyncio
import logging
import threading
import uuid
from datetime import datetime, timedelta
from math import ceil
from typing import Optional

import numpy as np

from geo_utils import haversine_km
from database import get_connection
from scoring_utils import downgrade_reliability_score

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────────────

NUM_DAYS: int   = 7    # scheduling window (Mon–Sun relative)
NUM_HOURS: int  = 14   # slots per day: indices 0–13 → 6AM–7PM
HOUR_START: int = 6    # index 0 = 6 AM

AVG_SPEED_KMH: float      = 35.0   # conservative Pakistan rural average
ROAD_FACTOR_RURAL: float  = 1.3    # Punjab / Sindh unpaved roads
ROAD_FACTOR_URBAN: float  = 1.1    # Islamabad, Lahore, Karachi inner city
URBAN_CITIES: frozenset   = frozenset({
    "islamabad", "lahore", "karachi", "peshawar", "quetta", "rawalpindi"
})

NO_SHOW_TIMEOUT_SEC: int = 1800    # 30 minutes
MAX_BUFFER_SLOTS: int    = 3       # hard cap — no provider needs > 3 hr buffer

# ─────────────────────────────────────────────────────────────────────────────
# Module-level state (populated by initialize_matrix at startup)
# ─────────────────────────────────────────────────────────────────────────────

_matrix: Optional[np.ndarray]    = None   # shape: (N, 7, 14), dtype=bool
_provider_index_map: dict[str, int] = {}  # provider_id → row index
_providers_ref: list[dict]          = []  # reference to app.state.providers

# Thread lock: guards lock_slot() against double-booking race conditions
_slot_lock = threading.Lock()


# ─────────────────────────────────────────────────────────────────────────────
# Helpers — Time / Date Display
# ─────────────────────────────────────────────────────────────────────────────

def hour_index_to_display(hour_index: int) -> str:
    """
    Converts matrix hour index (0–13) to human-readable time string.
    Used in API responses and Flutter UI display.

    Examples:
        0  → "06:00 AM"
        5  → "11:00 AM"
        6  → "12:00 PM"
        7  → "01:00 PM"
        13 → "07:00 PM"

    Raises:
        ValueError: if hour_index is outside 0–13.
    """
    if not (0 <= hour_index <= 13):
        raise ValueError(f"hour_index must be 0–13, got {hour_index}")
    clock = hour_index + HOUR_START
    if clock < 12:
        return f"{clock:02d}:00 AM"
    elif clock == 12:
        return "12:00 PM"
    else:
        return f"{clock - 12:02d}:00 PM"


def day_index_to_date(day_index: int) -> str:
    """
    Converts matrix day index (0–6) to ISO date string (YYYY-MM-DD).
    day_index 0 = today, 1 = tomorrow, …, 6 = +6 days.

    Raises:
        ValueError: if day_index is outside 0–6.
    """
    if not (0 <= day_index <= 6):
        raise ValueError(f"day_index must be 0–6, got {day_index}")
    return (datetime.now().date() + timedelta(days=day_index)).isoformat()


# ─────────────────────────────────────────────────────────────────────────────
# Helpers — Travel Buffer
# ─────────────────────────────────────────────────────────────────────────────

def _get_road_factor(provider: dict) -> float:
    """Returns ROAD_FACTOR_URBAN for major cities, ROAD_FACTOR_RURAL otherwise."""
    city = provider.get("city", "").lower()
    return ROAD_FACTOR_URBAN if city in URBAN_CITIES else ROAD_FACTOR_RURAL


def _compute_buffer_slots(
    from_lat: float, from_lon: float,
    to_lat:   float, to_lon:   float,
    road_factor: float,
) -> int:
    """
    Computes the number of 1-hour slots to block as travel buffer
    between two geographic coordinates.

    Returns:
        int: 0 to MAX_BUFFER_SLOTS (3). Returns 0 for very short trips.

    Formula:
        travel_min = (haversine_km / AVG_SPEED_KMH) × 60 × road_factor
        slots      = ceil(travel_min / 60), capped at MAX_BUFFER_SLOTS
    """
    km = haversine_km(from_lat, from_lon, to_lat, to_lon)
    travel_min = (km / AVG_SPEED_KMH) * 60.0 * road_factor
    slots = ceil(travel_min / 60.0)
    return min(slots, MAX_BUFFER_SLOTS)


# ─────────────────────────────────────────────────────────────────────────────
# Public: Initialize Matrix (call once at startup)
# ─────────────────────────────────────────────────────────────────────────────

def initialize_matrix(providers: list[dict]) -> np.ndarray:
    """
    Builds the 3D boolean availability matrix from providers.json data.
    MUST be called in main.py startup event AFTER providers are loaded.

    Args:
        providers: app.state.providers — list of provider dicts.
                   Each must have 'availability_matrix' (7×14 list of bool/int).

    Returns:
        np.ndarray of shape (len(providers), 7, 14), dtype=bool.

    Side effects:
        Sets module-level _matrix, _provider_index_map, _providers_ref.
        These are used by all other public functions in this module.
    """
    global _matrix, _provider_index_map, _providers_ref

    n = len(providers)
    _matrix = np.zeros((n, NUM_DAYS, NUM_HOURS), dtype=bool)
    _provider_index_map = {}
    _providers_ref = providers

    for idx, provider in enumerate(providers):
        pid = provider["provider_id"]
        _provider_index_map[pid] = idx

        raw = provider.get("availability_matrix")
        if raw is None:
            # Default: available 8AM–5PM (indices 2–11), Mon–Sat (days 0–5)
            _matrix[idx, :6, 2:12] = True
            logger.warning(
                "Provider %s missing availability_matrix. "
                "Defaulting to 8AM-5PM Mon-Sat.", pid
            )
            continue

        arr = np.array(raw, dtype=bool)
        if arr.shape != (NUM_DAYS, NUM_HOURS):
            logger.error(
                "Provider %s availability_matrix has wrong shape %s. "
                "Expected (%d, %d). Using all-False.",
                pid, arr.shape, NUM_DAYS, NUM_HOURS
            )
            continue
        _matrix[idx] = arr

    logger.info(
        "Availability matrix initialised: shape=%s, %d providers indexed.",
        _matrix.shape, n
    )
    return _matrix


# ─────────────────────────────────────────────────────────────────────────────
# Public: Find Next Available Slot
# ─────────────────────────────────────────────────────────────────────────────

def find_next_slot(
    provider_id: str,
    urgency:     str,
    farmer_lat:  float,
    farmer_lon:  float,
) -> Optional[tuple[int, int, str, str]]:
    """
    Finds the next available slot for a provider with sufficient travel buffer
    from their previous booking.

    Args:
        provider_id: Provider's ID string.
        urgency:     "urgent" | "next_day" | "flexible"
        farmer_lat:  Farmer's latitude (for buffer check).
        farmer_lon:  Farmer's longitude.

    Returns:
        (day_index, hour_index, date_str, time_str) if found.
        None if no valid slot exists across the full search range.

    Search ranges by urgency (with automatic expansion):
        urgent:   [0]       → expand to [1]    if nothing today
        next_day: [1]       → expand to [2, 3] if nothing tomorrow
        flexible: [1,2,3,4] → expand to [5, 6] if still nothing
    """
    if _matrix is None:
        raise RuntimeError("initialize_matrix() not called. Check startup event.")

    idx = _provider_index_map.get(provider_id)
    if idx is None:
        logger.error("Provider %s not found in index map.", provider_id)
        return None

    provider = _providers_ref[idx]
    road_factor = _get_road_factor(provider)

    primary_ranges: dict[str, list[int]] = {
        "urgent":   [0],
        "next_day": [1],
        "flexible": [1, 2, 3, 4],
    }
    expansion_ranges: dict[str, list[int]] = {
        "urgent":   [1],
        "next_day": [2, 3],
        "flexible": [5, 6],
    }

    primary   = primary_ranges.get(urgency, [1, 2, 3, 4])
    expansion = expansion_ranges.get(urgency, [5, 6])

    for search_range in [primary, expansion]:
        for day_idx in search_range:
            free_hours = np.where(_matrix[idx, day_idx])[0]

            for hour_idx in free_hours:
                hour_idx = int(hour_idx)
                prev = get_previous_booking(provider_id, day_idx, hour_idx)

                if prev is None:
                    # No prior booking today — no buffer needed, slot valid
                    return (
                        day_idx,
                        hour_idx,
                        day_index_to_date(day_idx),
                        hour_index_to_display(hour_idx),
                    )

                # Check that buffer slots before this hour are also free
                buffer_needed = _compute_buffer_slots(
                    prev["farmer_lat"], prev["farmer_lon"],
                    farmer_lat, farmer_lon,
                    road_factor,
                )
                buffer_ok = True
                for offset in range(buffer_needed):
                    buf_hour = hour_idx - buffer_needed + offset
                    if buf_hour < 0 or buf_hour >= NUM_HOURS:
                        buffer_ok = False
                        break
                    if not _matrix[idx, day_idx, buf_hour]:
                        buffer_ok = False
                        break

                if buffer_ok:
                    return (
                        day_idx,
                        hour_idx,
                        day_index_to_date(day_idx),
                        hour_index_to_display(hour_idx),
                    )

    logger.warning(
        "No available slot for provider %s (urgency=%s) across all 7 days.",
        provider_id, urgency
    )
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Public: Lock Slot (confirms booking)
# ─────────────────────────────────────────────────────────────────────────────

def lock_slot(
    provider_id: str,
    day_index:   int,
    hour_index:  int,
    farmer_id:   str,
    farmer_lat:  float,
    farmer_lon:  float,
) -> str:
    """
    Locks a confirmed booking slot in the matrix and persists to SQLite.
    Also injects travel buffer slots before this booking if a prior
    booking exists on the same day.

    Thread-safe: protected by _slot_lock to prevent double-booking.

    Args:
        provider_id: Provider's ID.
        day_index:   Matrix day index (0–6).
        hour_index:  Matrix hour index (0–13).
        farmer_id:   Farmer's ID (stored in booking record).
        farmer_lat:  Farmer's latitude (stored for next booking's buffer).
        farmer_lon:  Farmer's longitude.

    Returns:
        booking_id: Generated unique ID string ("BK-2026-XXXXXXXX").

    Raises:
        ValueError: if provider not found or slot already booked.
        RuntimeError: if initialize_matrix() was not called.
    """
    if _matrix is None:
        raise RuntimeError("initialize_matrix() not called. Check startup event.")

    with _slot_lock:
        idx = _provider_index_map.get(provider_id)
        if idx is None:
            raise ValueError(f"Provider {provider_id} not found in index map.")

        if not _matrix[idx, day_index, hour_index]:
            raise ValueError(
                f"Slot already booked: provider={provider_id}, "
                f"day={day_index}, hour={hour_index} "
                f"({hour_index_to_display(hour_index)})"
            )

        provider = _providers_ref[idx]
        road_factor = _get_road_factor(provider)

        # ── Step 1: Travel buffer injection BEFORE this slot ────────────────
        prev = get_previous_booking(provider_id, day_index, hour_index)
        if prev is not None:
            buffer_slots = _compute_buffer_slots(
                prev["farmer_lat"], prev["farmer_lon"],
                farmer_lat, farmer_lon,
                road_factor,
            )
            for offset in range(buffer_slots):
                buf_hour = hour_index - buffer_slots + offset
                if 0 <= buf_hour < NUM_HOURS:
                    _matrix[idx, day_index, buf_hour] = False
                    logger.debug(
                        "Travel buffer blocked: provider=%s day=%d hour=%d (%s)",
                        provider_id, day_index, buf_hour,
                        hour_index_to_display(buf_hour)
                    )

        # ── Step 2: Block the booking slot itself ────────────────────────────
        _matrix[idx, day_index, hour_index] = False

        # ── Step 3: Write to SQLite ──────────────────────────────────────────
        booking_id = f"BK-2026-{uuid.uuid4().hex[:8].upper()}"
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO bookings
                    (booking_id, provider_id, farmer_id, booking_day, booking_hour,
                     farmer_lat, farmer_lon, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'CONFIRMED')
                """,
                (booking_id, provider_id, farmer_id, day_index, hour_index,
                 farmer_lat, farmer_lon),
            )
            conn.commit()

    logger.info(
        "Slot locked: booking_id=%s provider=%s day=%d (%s) hour=%d (%s)",
        booking_id, provider_id, day_index, day_index_to_date(day_index),
        hour_index, hour_index_to_display(hour_index)
    )
    return booking_id


# ─────────────────────────────────────────────────────────────────────────────
# Public: Restore Slot (cancellation / no-show)
# ─────────────────────────────────────────────────────────────────────────────

def restore_slot(
    provider_id: str,
    day_index:   int,
    hour_index:  int,
) -> None:
    """
    Restores a previously locked slot to True (available).
    Called by:
      - POST /api/webhooks/cancellation
      - no_show_watchdog() after 30 min timeout

    NOTE: Travel buffer slots are NOT restored — the provider was already
    committed to that window. Only the actual booking slot is freed.

    Updates SQLite booking status to 'CANCELLED'.

    Raises:
        ValueError: if provider not found in index map.
        RuntimeError: if initialize_matrix() was not called.
    """
    if _matrix is None:
        raise RuntimeError("initialize_matrix() not called.")

    idx = _provider_index_map.get(provider_id)
    if idx is None:
        raise ValueError(f"Provider {provider_id} not in index map.")

    _matrix[idx, day_index, hour_index] = True

    with get_connection() as conn:
        conn.execute(
            """
            UPDATE bookings SET status = 'CANCELLED'
            WHERE provider_id = ? AND booking_day = ? AND booking_hour = ?
              AND status = 'CONFIRMED'
            """,
            (provider_id, day_index, hour_index),
        )
        conn.commit()

    logger.info(
        "Slot restored: provider=%s day=%d hour=%d (%s)",
        provider_id, day_index, hour_index, hour_index_to_display(hour_index)
    )


# ─────────────────────────────────────────────────────────────────────────────
# Public: Get Previous Booking (SQLite read)
# ─────────────────────────────────────────────────────────────────────────────

def get_previous_booking(
    provider_id: str,
    day_index:   int,
    before_hour: int,
) -> Optional[dict]:
    """
    Returns the most recent CONFIRMED booking for this provider on this day
    that ends BEFORE the given hour index.

    Used by:
      - find_next_slot() — to check if buffer is needed for a candidate slot
      - lock_slot()      — to compute how many buffer slots to inject

    Args:
        provider_id:  Provider's ID.
        day_index:    Matrix day index (0–6).
        before_hour:  Only bookings with hour_index < this value are returned.

    Returns:
        dict with booking fields, or None if no prior booking exists.
    """
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM bookings
            WHERE provider_id = ?
              AND booking_day  = ?
              AND booking_hour < ?
              AND status       = 'CONFIRMED'
            ORDER BY booking_hour DESC
            LIMIT 1
            """,
            (provider_id, day_index, before_hour),
        ).fetchone()

    return dict(row) if row else None


# ─────────────────────────────────────────────────────────────────────────────
# Public: Get All Available Slots (for Task 9 and /api/providers/available)
# ─────────────────────────────────────────────────────────────────────────────

def get_available_slots(provider_id: str) -> list[dict]:
    """
    Returns all currently free slots for a provider across all 7 days.
    Used by match_provider() (Task 9) to populate next_available_slot,
    and by GET /api/providers/available.

    Returns:
        List of slot dicts sorted by (day_index, hour_index):
        [{"day_index": int, "date": str, "hour_index": int, "time": str}]
    """
    if _matrix is None:
        raise RuntimeError("initialize_matrix() not called.")

    idx = _provider_index_map.get(provider_id)
    if idx is None:
        logger.warning("Provider %s not in index map.", provider_id)
        return []

    day_indices, hour_indices = np.where(_matrix[idx])
    slots = [
        {
            "day_index":  int(d),
            "date":       day_index_to_date(int(d)),
            "hour_index": int(h),
            "time":       hour_index_to_display(int(h)),
        }
        for d, h in zip(day_indices.tolist(), hour_indices.tolist())
    ]
    return slots  # already sorted by numpy iteration order (row-major)


# ─────────────────────────────────────────────────────────────────────────────
# Async: No-Show Watchdog (FastAPI BackgroundTask)
# ─────────────────────────────────────────────────────────────────────────────

async def no_show_watchdog(
    booking_id:  str,
    provider_id: str,
    day_index:   int,
    hour_index:  int,
) -> None:
    """
    Background task: waits NO_SHOW_TIMEOUT_SEC (30 min), then checks if
    the booking is still CONFIRMED. If so, treats it as a no-show:
      1. Restores the slot in the matrix
      2. Downgrades provider reliability score by 0.05
      3. Marks booking as NO_SHOW in SQLite
      4. Logs — Task 13 / SimulationAgent handles farmer notification

    Scheduled via FastAPI BackgroundTasks in POST /api/book (Task 13).
    """
    await asyncio.sleep(NO_SHOW_TIMEOUT_SEC)

    with get_connection() as conn:
        row = conn.execute(
            "SELECT status FROM bookings WHERE booking_id = ?",
            (booking_id,)
        ).fetchone()

    if row is None or row["status"] != "CONFIRMED":
        logger.info(
            "Watchdog: booking %s already resolved (status=%s). No action.",
            booking_id, row["status"] if row else "not found"
        )
        return

    # No-show confirmed — restore slot and downgrade
    restore_slot(provider_id, day_index, hour_index)

    with get_connection() as conn:
        conn.execute(
            "UPDATE bookings SET status = 'NO_SHOW' WHERE booking_id = ?",
            (booking_id,)
        )
        conn.commit()

    idx = _provider_index_map.get(provider_id)
    if idx is not None:
        downgrade_reliability_score(_providers_ref[idx], delta=0.05)

    logger.warning(
        "No-show confirmed: booking_id=%s provider=%s. "
        "Slot restored, reliability downgraded. Task 13 to handle rescheduling.",
        booking_id, provider_id
    )


# ─────────────────────────────────────────────────────────────────────────────
# Trace Formatter (for Antigravity Agent's Mind drawer)
# ─────────────────────────────────────────────────────────────────────────────

def format_scheduling_trace(
    provider_name:     str,
    date_str:          str,
    time_str:          str,
    travel_buffer_min: int,
    fallback_used:     bool,
    fallback_rank:     Optional[int],
) -> dict:
    """
    Formats the scheduling result as a pipeline_trace[] entry for
    Samad's Antigravity orchestrator and Faseeh's Agent's Mind drawer.

    Returns dict conforming to AgriShield pipeline_trace[] schema:
    {agent, module, type, content, metadata}
    """
    fallback_note = (
        f" Rank-{fallback_rank} provider used (rank-1 fully booked)."
        if fallback_used else ""
    )
    buffer_note = (
        f" Travel buffer injected: {travel_buffer_min} min."
        if travel_buffer_min > 0
        else " No prior booking — no buffer needed."
    )

    return {
        "agent":   "SchedulingAgent",
        "module":  "AvailabilityMatrix",
        "type":    "ActionExecution",
        "content": (
            f"Slot confirmed: {provider_name} on {date_str} at {time_str}."
            f"{buffer_note}{fallback_note}"
        ),
        "metadata": {
            "provider":          provider_name,
            "booked_date":       date_str,
            "booked_time":       time_str,
            "travel_buffer_min": travel_buffer_min,
            "fallback_used":     fallback_used,
            "fallback_rank":     fallback_rank,
        },
    }
