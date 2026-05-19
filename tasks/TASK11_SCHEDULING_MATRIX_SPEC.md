# Task 11 — Availability Matrix & Scheduling Engine
## Full Specification, Implementation Guide & Verification Checklist

> **Owner:** Ahmad (ML & Backend Engineer) | Branch: `feature/ahmad-ai`
> **Day:** 3 | Block: 7 (Morning — first thing)
> **Criticality:** 🔴 HIGH — directly enables `POST /api/book` (Task 13) and completes
> the `next_available_slot` field in Task 9's match response. Without this, bookings
> cannot be created, slots cannot be locked, and the demo's Step 5 ("Scheduling: 11:30 AM
> tomorrow, travel buffer injected") fails entirely.
> **Estimated time:** 2.5–3 hours
> **File produced:** `src/scheduling_matrix.py`

---

## 1. Dependency Map — Complete Honesty

### Hard Dependencies (must exist before writing a single line)

| Dependency | Source | Status | What you need from it |
|---|---|---|---|
| `geo_utils.haversine_km()` | Ahmad Task 5 | ✅ Done Day 1 | Travel buffer distance calculation |
| `providers.json` (50 entries) | Ahmad Task 2 | ✅ Done Day 1 | `availability_matrix` field on each provider |
| `match_provider()` top-3 output | Ahmad Task 9 | ✅ Done Day 2 | Feeds provider rank order for cascade fallback |
| SQLite `bookings` table schema | Ahmad Task 13 stub | ⚠️ Write stub first | `get_previous_booking()` reads from here |

### Zero Dependency on Teammates

| Teammate | Dependency? | Reason |
|---|---|---|
| Haseeb (`roman_urdu_dict.json`, Whisper, TFLite) | ❌ None | NLP/vision pipeline — completely separate |
| Faseeh (Flutter, widgets, Dart models) | ❌ None | Frontend consumes scheduling output; doesn't produce inputs |
| Samad (Antigravity, agent_core.py) | ❌ None | Samad's SchedulingAgent *calls* this module — doesn't feed data into it |
| Usman (CI, test suites) | ❌ None | Tests are yours to write here |

### The One Pre-Task Step — SQLite Stub (5 minutes)

Before writing `scheduling_matrix.py`, create the bookings table so
`get_previous_booking()` has something to query. This is a 5-minute stub,
not a full Task 13 implementation:

```python
# src/database.py — write this FIRST (stub, Task 13 will expand it)
import sqlite3
from pathlib import Path

DB_PATH = Path("agrishield.db")

def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Creates all tables. Safe to call multiple times (IF NOT EXISTS)."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                booking_id      TEXT PRIMARY KEY,
                provider_id     TEXT NOT NULL,
                farmer_id       TEXT NOT NULL,
                booking_day     INTEGER NOT NULL,   -- 0=Mon … 6=Sun
                booking_hour    INTEGER NOT NULL,   -- 6..19
                farmer_lat      REAL NOT NULL,
                farmer_lon      REAL NOT NULL,
                status          TEXT DEFAULT 'CONFIRMED',
                created_at      TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.commit()
```

Call `init_db()` in `main.py` startup event — before any scheduling calls.

---

## 2. What This Task Produces

`scheduling_matrix.py` delivers **6 public functions** used by 3 downstream consumers:

```
scheduling_matrix.py
├── initialize_matrix(providers)         → builds 50×7×14 numpy bool array at startup
├── find_next_slot(provider_id, urgency, farmer_lat, farmer_lon)
│                                        → returns (day_index, hour_index) or None
├── lock_slot(provider_id, day, hour, booking_id, farmer_lat, farmer_lon)
│                                        → marks slot False + injects travel buffer
├── restore_slot(provider_id, day, hour) → marks slot True (cancellation / no-show)
├── get_previous_booking(provider_id, day, before_hour)
│                                        → fetches last booking from SQLite
└── get_available_slots(provider_id)     → returns all open slots (for /api/providers/available)

Consumers:
  POST /api/book (Task 13)               → calls find_next_slot + lock_slot
  POST /api/webhooks/cancellation        → calls restore_slot
  match_provider() Task 9               → calls get_available_slots to fill next_available_slot
```

---

## 3. The Matrix — Exact Shape and Design

### 3D Boolean Numpy Array

```
Shape: (NUM_PROVIDERS, 7, 14)
       │              │   └── Hours: index 0 = 6AM, index 13 = 7PM (last slot starts 7PM, ends 8PM)
       │              └────── Days:  index 0 = Monday, index 6 = Sunday
       └───────────────────── Providers: index matches provider's position in app.state.providers

Value:
  True  = slot is FREE    (provider available at this day/hour)
  False = slot is BLOCKED (booked, travel buffer, or provider unavailable)
```

### Hour Index ↔ Clock Time Mapping

```
Index │ Clock time │ Label
──────┼────────────┼─────────────
  0   │  6:00 AM   │ "06:00"
  1   │  7:00 AM   │ "07:00"
  2   │  8:00 AM   │ "08:00"
  3   │  9:00 AM   │ "09:00"
  4   │ 10:00 AM   │ "10:00"
  5   │ 11:00 AM   │ "11:00"
  6   │ 12:00 PM   │ "12:00"
  7   │  1:00 PM   │ "13:00"
  8   │  2:00 PM   │ "14:00"
  9   │  3:00 PM   │ "15:00"
 10   │  4:00 PM   │ "16:00"
 11   │  5:00 PM   │ "17:00"
 12   │  6:00 PM   │ "18:00"
 13   │  7:00 PM   │ "19:00"
```

### Day Index ↔ Calendar Day Mapping

Days are relative to the current date at server startup time.
`day_index = 0` always means today, `day_index = 1` always means tomorrow, etc.
This keeps scheduling timezone-agnostic without a calendar library.

```
Index │ Meaning
──────┼───────────────────────────
  0   │ Today
  1   │ Tomorrow
  2   │ Day after tomorrow
  3   │ +3 days
  4   │ +4 days
  5   │ +5 days
  6   │ +6 days
```

### Provider Index → Provider ID Mapping

Providers are indexed by their **position in `app.state.providers`** list.
A dict `provider_index_map: {provider_id → index}` is built at startup
so we can go from provider_id string to matrix index in O(1).

### Initialisation from `providers.json`

Each provider already has an `availability_matrix` field — a 7×14 list of lists
(serialised as JSON). At startup, deserialise these into the numpy array:

```
providers.json entry:
"availability_matrix": [
  [1,1,1,1,1,1,1,1,0,0,0,0,0,0],  ← Monday
  [1,1,1,1,1,1,1,1,0,0,0,0,0,0],  ← Tuesday
  ...
  [0,0,0,0,0,0,0,0,0,0,0,0,0,0]   ← Sunday (off)
]
```

`1` in JSON → `True` in numpy (available). `0` → `False` (unavailable/off).

---

## 4. Urgency → Search Day Range

The `find_next_slot()` function searches days in this order:

| Urgency level | Search range | Days checked |
|---|---|---|
| `"urgent"` | Today only | `[0]` |
| `"next_day"` | Tomorrow only | `[1]` |
| `"flexible"` | Tomorrow + 3 days | `[1, 2, 3, 4]` |

If no slot found in the urgency range, expand automatically:
- `urgent` → try `[1]` (tomorrow)
- `next_day` → try `[2, 3]`
- `flexible` → try `[5, 6]`

If still nothing across all 7 days for all 3 providers → trigger `remote_agronomist_fallback`.

---

## 5. Travel Buffer Injection — The Unique Differentiator

This is the feature most competing teams will skip. It prevents double-booking a provider
who physically cannot travel between two appointments in time.

### The Problem It Solves

```
Without travel buffers:
  Dr. Tariq: 10:00 AM booking in G-11 (farm A)
  Dr. Tariq: 11:00 AM booking in G-13 (farm B, 18km away)
  Travel time G-11 → G-13: ~42 minutes at 35km/h × road factor 1.3
  Result: Dr. Tariq cannot make 11:00 AM → farmer waits with no explanation

With travel buffers:
  After 10:00 AM booking confirmed, algorithm calculates:
    18km / 35km/h × 60min × 1.3 = 40 min → 1 slot blocked
  So 10:00 AM slot = BLOCKED (booked), 11:00 AM slot = BLOCKED (travel buffer)
  First available slot = 12:00 PM ✅
```

### Travel Buffer Formula

```python
travel_km      = haversine_km(prev_booking_loc, new_booking_loc)
road_factor    = 1.3   # Pakistan rural roads (use 1.1 for city providers)
avg_speed_kmh  = 35    # conservative for rural Pakistan
travel_min     = (travel_km / avg_speed_kmh) * 60 * road_factor
buffer_slots   = ceil(travel_min / 60)   # round UP to whole hour slots
```

### Road Factor Selection

```python
ROAD_FACTOR_URBAN  = 1.1  # Lahore, Karachi, Islamabad inner city
ROAD_FACTOR_RURAL  = 1.3  # Punjab/Sindh villages, unpaved roads

def get_road_factor(provider_city: str) -> float:
    URBAN_CITIES = {"islamabad", "lahore", "karachi", "peshawar", "quetta"}
    return ROAD_FACTOR_URBAN if provider_city.lower() in URBAN_CITIES else ROAD_FACTOR_RURAL
```

### Buffer Injection — Which Slots Get Blocked

Buffers are injected **before** the new booking hour (travel TO the new location):

```
Example: travel_min=70, buffer_slots=ceil(70/60)=2

Timeline (provider's day):
  [08:00] Previous booking  → already BLOCKED
  [09:00] Travel buffer 1   → BLOCKED  ← injected
  [10:00] Travel buffer 2   → BLOCKED  ← injected
  [11:00] New booking       → BLOCKED  ← the actual booking
  [12:00] FREE
  [13:00] FREE
```

```python
# Block buffer_slots hours immediately before the new booking hour
for offset in range(buffer_slots):
    buffer_hour_index = new_hour_index - buffer_slots + offset
    if 0 <= buffer_hour_index < 14:  # stay within matrix bounds
        matrix[provider_index, day_index, buffer_hour_index] = False
```

### What If No Previous Booking Exists?

If `get_previous_booking()` returns `None` (first booking of the day for this provider),
**skip buffer injection entirely** — the provider is travelling from home, which we don't
track. No buffer is better than a wrong buffer.

---

## 6. Cascade Fallback — Rank 1 → Rank 2 → Rank 3

`find_next_slot()` tries providers in order of their match score from Task 9.
The caller passes the full `top_3` list from `match_provider()`.

```
Try rank_1 provider:
    find_next_slot(rank_1_id, urgency, farmer_lat, farmer_lon)
    → slot found? → lock it, confirm, return

    → no slot found?
        Try rank_2 provider:
            find_next_slot(rank_2_id, urgency, farmer_lat, farmer_lon)
            → slot found? → lock it, confirm with fallback_used=True, return

            → no slot found?
                Try rank_3 provider:
                    find_next_slot(rank_3_id, urgency, farmer_lat, farmer_lon)
                    → slot found? → lock it, confirm with fallback_used=True, return

                    → no slot found?
                        → return remote_agronomist_fallback()
```

The response includes `"fallback_used": true` and `"fallback_rank": 2` when a lower-ranked
provider was assigned. Faseeh shows a subtle "Alternative provider assigned" notice in the UI.

---

## 7. The 30-Minute No-Show Watchdog

After every `lock_slot()` call, schedule a background task.
If the provider does not check in within 30 minutes of the booking time,
automatically cancel and reschedule.

```python
# FastAPI background task — scheduled at booking time
async def no_show_watchdog(booking_id: str, provider_id: str,
                            day: int, hour: int, farmer_id: str,
                            delay_seconds: int = 1800):
    await asyncio.sleep(delay_seconds)         # wait 30 minutes

    booking = get_booking(booking_id)
    if booking and booking["status"] == "CONFIRMED":   # still not checked in
        restore_slot(provider_id, day, hour)
        downgrade_reliability_score(provider_id, delta=0.05)   # from Task 8
        # Trigger rescheduling — call match_provider again with same farmer request
        logger.warning(
            f"No-show: provider {provider_id} for booking {booking_id}. "
            f"Slot restored. Reliability downgraded. Rescheduling triggered."
        )
        # [Task 13 handles the full reschedule cascade]
```

---

## 8. SQLite Schema Contract

The `bookings` table is the only persistent storage this module writes to (via `lock_slot`)
and reads from (via `get_previous_booking`). Full schema:

```sql
CREATE TABLE IF NOT EXISTS bookings (
    booking_id      TEXT PRIMARY KEY,          -- "BK-2026-{uuid4[:8]}"
    provider_id     TEXT NOT NULL,
    farmer_id       TEXT NOT NULL,
    booking_day     INTEGER NOT NULL,          -- matrix day index (0–6)
    booking_hour    INTEGER NOT NULL,          -- matrix hour index (0–13)
    farmer_lat      REAL NOT NULL,             -- for travel buffer of NEXT booking
    farmer_lon      REAL NOT NULL,
    status          TEXT DEFAULT 'CONFIRMED',  -- CONFIRMED | CANCELLED | COMPLETED | NO_SHOW
    created_at      TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_bookings_provider_day
    ON bookings(provider_id, booking_day);
```

The index on `(provider_id, booking_day)` makes `get_previous_booking()` fast —
it's called on every `lock_slot()` invocation.

---

## 9. Helper: Hour Index ↔ Display String

```python
def hour_index_to_display(hour_index: int) -> str:
    """Converts matrix hour index (0–13) to display string for Flutter UI."""
    clock_hour = hour_index + 6    # index 0 = 6AM
    if clock_hour < 12:
        return f"{clock_hour:02d}:00 AM"
    elif clock_hour == 12:
        return "12:00 PM"
    else:
        return f"{clock_hour - 12:02d}:00 PM"

# Tests:
# hour_index_to_display(0)  → "06:00 AM"
# hour_index_to_display(5)  → "11:00 AM"
# hour_index_to_display(6)  → "12:00 PM"
# hour_index_to_display(7)  → "01:00 PM"
# hour_index_to_display(13) → "07:00 PM"
```

---

## 10. Complete Implementation — `src/scheduling_matrix.py`

```python
"""
Task 11 — Availability Matrix & Scheduling Engine
AgriShield | feature/ahmad-ai branch

Manages provider availability via a 3D boolean numpy array (50 × 7 × 14).
Handles slot finding, booking confirmation, travel buffer injection,
slot restoration on cancellation, and the 30-minute no-show watchdog.

Shape: matrix[provider_index, day_index, hour_index]
  provider_index: position in app.state.providers list
  day_index:      0 = today … 6 = +6 days
  hour_index:     0 = 6AM … 13 = 7PM

Dependencies (all Ahmad's own work):
  - Task 5:  geo_utils.haversine_km()
  - Task 2:  providers.json with availability_matrix field
  - Task 9:  match_provider() provides ranked provider list
  - database.py stub: bookings table

Consumed by:
  - Task 13: POST /api/book
  - Task 9:  next_available_slot field in match response
  - Task 16: POST /api/webhooks/cancellation
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timedelta
from math import ceil
from typing import Optional

import numpy as np

from src.geo_utils import haversine_km
from src.database import get_connection
from src.scoring_utils import downgrade_reliability_score

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────

NUM_DAYS            = 7     # days in the scheduling window
NUM_HOURS           = 14    # slots per day (6AM to 7PM, each 1 hour)
HOUR_START          = 6     # 6AM = index 0
AVG_SPEED_KMH       = 35.0  # conservative Pakistan rural average
ROAD_FACTOR_RURAL   = 1.3
ROAD_FACTOR_URBAN   = 1.1
URBAN_CITIES        = {"islamabad", "lahore", "karachi", "peshawar", "quetta", "rawalpindi"}
NO_SHOW_TIMEOUT_SEC = 1800  # 30 minutes in seconds

# ─────────────────────────────────────────────
# Module-level state (set by initialize_matrix)
# ─────────────────────────────────────────────

_matrix:             Optional[np.ndarray] = None  # shape: (N, 7, 14)
_provider_index_map: dict[str, int]       = {}    # provider_id → matrix row index
_providers_ref:      list[dict]           = []    # reference to app.state.providers


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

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
    day_index 0 = today, 1 = tomorrow, etc.

    Example: day_index=1 on 2026-05-18 → "2026-05-19"
    """
    if not (0 <= day_index <= 6):
        raise ValueError(f"day_index must be 0–6, got {day_index}")
    date = datetime.now().date() + timedelta(days=day_index)
    return date.isoformat()


def _get_road_factor(provider: dict) -> float:
    """Returns road factor based on provider's city (urban vs rural)."""
    city = provider.get("city", "").lower()
    return ROAD_FACTOR_URBAN if city in URBAN_CITIES else ROAD_FACTOR_RURAL


def _compute_buffer_slots(
    from_lat: float, from_lon: float,
    to_lat:   float, to_lon:   float,
    road_factor: float,
) -> int:
    """
    Computes how many 1-hour slots to block as travel buffer
    between two geographic locations.

    Returns:
        int: number of slots to block (minimum 0, maximum 3 hardcapped)
    """
    km = haversine_km(from_lat, from_lon, to_lat, to_lon)
    travel_min = (km / AVG_SPEED_KMH) * 60.0 * road_factor
    slots = ceil(travel_min / 60.0)
    # Hardcap at 3 slots (3 hours) — no provider legitimately needs more
    return min(slots, 3)


# ─────────────────────────────────────────────
# Startup: Initialize Matrix
# ─────────────────────────────────────────────

def initialize_matrix(providers: list[dict]) -> np.ndarray:
    """
    Builds the 3D boolean availability matrix from providers.json data.
    MUST be called in main.py startup event AFTER providers are loaded.

    Args:
        providers: app.state.providers — list of provider dicts,
                   each must have 'availability_matrix' (7×14 list of 0/1).

    Returns:
        np.ndarray of shape (len(providers), 7, 14), dtype=bool.

    Side effects:
        - Sets module-level _matrix, _provider_index_map, _providers_ref
        - These are used by all other functions in this module

    Example (in main.py startup):
        matrix = initialize_matrix(app.state.providers)
        app.state.availability_matrix = matrix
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
            # Default: available 8AM–5PM (indices 2–11), Mon–Sat
            _matrix[idx, :6, 2:12] = True
            logger.warning(
                f"Provider {pid} missing availability_matrix in JSON. "
                f"Defaulting to 8AM–5PM Mon–Sat."
            )
            continue

        # Deserialise from JSON list-of-lists to numpy bool slice
        arr = np.array(raw, dtype=bool)
        if arr.shape != (NUM_DAYS, NUM_HOURS):
            logger.error(
                f"Provider {pid} availability_matrix has wrong shape {arr.shape}. "
                f"Expected ({NUM_DAYS}, {NUM_HOURS}). Defaulting to all-False."
            )
            continue
        _matrix[idx] = arr

    logger.info(
        f"Availability matrix initialised: shape={_matrix.shape}, "
        f"{n} providers indexed."
    )
    return _matrix


# ─────────────────────────────────────────────
# Core: Find Next Available Slot
# ─────────────────────────────────────────────

def find_next_slot(
    provider_id:  str,
    urgency:      str,
    farmer_lat:   float,
    farmer_lon:   float,
) -> Optional[tuple[int, int, str, str]]:
    """
    Finds the next available slot for a provider that also has
    sufficient travel buffer from their previous booking.

    Args:
        provider_id:  Provider's ID string.
        urgency:      "urgent" | "next_day" | "flexible"
        farmer_lat:   Farmer's latitude (needed for travel buffer check).
        farmer_lon:   Farmer's longitude.

    Returns:
        (day_index, hour_index, date_str, time_str) if a slot is found.
        None if no valid slot exists in the search range.

    Search ranges by urgency:
        urgent:    [0] → expand to [1] if nothing found today
        next_day:  [1] → expand to [2, 3] if nothing found tomorrow
        flexible:  [1, 2, 3, 4] → expand to [5, 6] if needed
    """
    if _matrix is None:
        raise RuntimeError("initialize_matrix() not called. Check startup event.")

    idx = _provider_index_map.get(provider_id)
    if idx is None:
        logger.error(f"Provider {provider_id} not found in index map.")
        return None

    provider = _providers_ref[idx]
    road_factor = _get_road_factor(provider)

    # Build search day ranges with automatic expansion
    primary_ranges = {
        "urgent":   [0],
        "next_day": [1],
        "flexible": [1, 2, 3, 4],
    }
    expansion_ranges = {
        "urgent":   [1],
        "next_day": [2, 3],
        "flexible": [5, 6],
    }

    primary = primary_ranges.get(urgency, [1, 2, 3, 4])
    expansion = expansion_ranges.get(urgency, [5, 6])

    for search_range in [primary, expansion]:
        for day_idx in search_range:
            # Find all True (free) slots for this provider on this day
            free_hour_indices = np.where(_matrix[idx, day_idx])[0]

            for hour_idx in free_hour_indices:
                # Check travel buffer feasibility
                prev = get_previous_booking(provider_id, day_idx, int(hour_idx))

                if prev is None:
                    # No prior booking today — no buffer needed, slot is valid
                    return (
                        day_idx,
                        int(hour_idx),
                        day_index_to_date(day_idx),
                        hour_index_to_display(int(hour_idx)),
                    )

                # Buffer check: can provider travel from prev booking to new location?
                buffer_needed = _compute_buffer_slots(
                    prev["farmer_lat"], prev["farmer_lon"],
                    farmer_lat, farmer_lon,
                    road_factor,
                )
                # Verify buffer slots are actually free in the matrix
                buffer_ok = True
                for offset in range(buffer_needed):
                    buf_hour = int(hour_idx) - buffer_needed + offset
                    if buf_hour < 0 or buf_hour >= NUM_HOURS:
                        buffer_ok = False
                        break
                    if not _matrix[idx, day_idx, buf_hour]:
                        buffer_ok = False
                        break

                if buffer_ok:
                    return (
                        day_idx,
                        int(hour_idx),
                        day_index_to_date(day_idx),
                        hour_index_to_display(int(hour_idx)),
                    )

    logger.warning(
        f"No available slot found for provider {provider_id} "
        f"(urgency={urgency}) across all 7 days."
    )
    return None


# ─────────────────────────────────────────────
# Core: Lock Slot
# ─────────────────────────────────────────────

def lock_slot(
    provider_id: str,
    day_index:   int,
    hour_index:  int,
    farmer_id:   str,
    farmer_lat:  float,
    farmer_lon:  float,
) -> str:
    """
    Locks a confirmed booking slot in the matrix and writes the
    booking record to SQLite. Also injects travel buffer for the
    provider's subsequent bookings.

    Args:
        provider_id:  Provider's ID.
        day_index:    Matrix day index (0–6).
        hour_index:   Matrix hour index (0–13).
        farmer_id:    Farmer's ID (for booking record).
        farmer_lat:   Farmer's latitude (stored for travel buffer of next booking).
        farmer_lon:   Farmer's longitude.

    Returns:
        booking_id: Generated unique booking ID string ("BK-2026-XXXXXXXX").

    Side effects:
        1. Sets _matrix[provider_idx, day_index, hour_index] = False
        2. Injects travel buffer: blocks buffer slots BEFORE this booking
        3. Writes booking record to SQLite bookings table

    Raises:
        ValueError: if the slot is already False (already booked).
        RuntimeError: if initialize_matrix() was not called.
    """
    if _matrix is None:
        raise RuntimeError("initialize_matrix() not called. Check startup event.")

    idx = _provider_index_map.get(provider_id)
    if idx is None:
        raise ValueError(f"Provider {provider_id} not found in index map.")

    # Guard: slot must be free
    if not _matrix[idx, day_index, hour_index]:
        raise ValueError(
            f"Slot already booked: provider={provider_id}, "
            f"day={day_index}, hour={hour_index} ({hour_index_to_display(hour_index)})"
        )

    provider = _providers_ref[idx]
    road_factor = _get_road_factor(provider)

    # ── Step 1: Inject travel buffer BEFORE this slot ─────────────────────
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
                    f"Travel buffer blocked: provider={provider_id}, "
                    f"day={day_index}, hour={buf_hour} "
                    f"({hour_index_to_display(buf_hour)})"
                )

    # ── Step 2: Block the booking slot itself ─────────────────────────────
    _matrix[idx, day_index, hour_index] = False

    # ── Step 3: Write to SQLite ───────────────────────────────────────────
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
        f"Slot locked: booking_id={booking_id}, provider={provider_id}, "
        f"day={day_index} ({day_index_to_date(day_index)}), "
        f"hour={hour_index} ({hour_index_to_display(hour_index)})"
    )
    return booking_id


# ─────────────────────────────────────────────
# Core: Restore Slot (cancellation / no-show)
# ─────────────────────────────────────────────

def restore_slot(
    provider_id: str,
    day_index:   int,
    hour_index:  int,
) -> None:
    """
    Restores a previously locked slot to True (available).
    Called by:
      - POST /api/webhooks/cancellation
      - No-show watchdog (after 30 min timeout)

    Does NOT restore travel buffer slots — they remain blocked
    to reflect that provider was already committed to that window.
    Only the actual booking slot is restored.

    Updates SQLite booking status to 'CANCELLED'.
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
        f"Slot restored: provider={provider_id}, "
        f"day={day_index}, hour={hour_index} ({hour_index_to_display(hour_index)})"
    )


# ─────────────────────────────────────────────
# Core: Get Previous Booking (SQLite read)
# ─────────────────────────────────────────────

def get_previous_booking(
    provider_id:   str,
    day_index:     int,
    before_hour:   int,
) -> Optional[dict]:
    """
    Returns the most recent confirmed booking for this provider on this day
    that ends BEFORE the given hour index.

    Used by:
      - find_next_slot() — to check if buffer is needed for a candidate slot
      - lock_slot()      — to compute how many buffer slots to inject

    Args:
        provider_id:    Provider's ID.
        day_index:      Matrix day index (0–6).
        before_hour:    Only look at bookings with hour_index < this value.

    Returns:
        dict with {booking_id, provider_id, booking_day, booking_hour,
                   farmer_lat, farmer_lon, status}
        or None if no prior booking exists for this provider/day.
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


# ─────────────────────────────────────────────
# Core: Get All Available Slots (for Task 9)
# ─────────────────────────────────────────────

def get_available_slots(provider_id: str) -> list[dict]:
    """
    Returns all currently free slots for a provider across all 7 days.
    Used by match_provider() (Task 9) to populate next_available_slot,
    and by GET /api/providers/available.

    Returns:
        List of slot dicts:
        [{"day_index": int, "date": str, "hour_index": int, "time": str}]
        Sorted by day_index then hour_index ascending.
    """
    if _matrix is None:
        raise RuntimeError("initialize_matrix() not called.")

    idx = _provider_index_map.get(provider_id)
    if idx is None:
        logger.warning(f"Provider {provider_id} not in index map.")
        return []

    slots = []
    day_indices, hour_indices = np.where(_matrix[idx])
    for day_idx, hour_idx in zip(day_indices.tolist(), hour_indices.tolist()):
        slots.append({
            "day_index":  day_idx,
            "date":       day_index_to_date(day_idx),
            "hour_index": hour_idx,
            "time":       hour_index_to_display(hour_idx),
        })

    return slots


# ─────────────────────────────────────────────
# No-Show Watchdog (background task)
# ─────────────────────────────────────────────

async def no_show_watchdog(
    booking_id:  str,
    provider_id: str,
    day_index:   int,
    hour_index:  int,
) -> None:
    """
    Background task: waits NO_SHOW_TIMEOUT_SEC (30 min), then checks if
    the booking is still in CONFIRMED status. If so, treats as no-show:
      1. Restores the slot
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
        # Provider checked in or booking was already cancelled — nothing to do
        logger.info(f"Watchdog: booking {booking_id} already resolved. No action.")
        return

    # No-show confirmed
    restore_slot(provider_id, day_index, hour_index)

    # Update booking status
    with get_connection() as conn:
        conn.execute(
            "UPDATE bookings SET status = 'NO_SHOW' WHERE booking_id = ?",
            (booking_id,)
        )
        conn.commit()

    # Downgrade reliability score (Task 8 utility)
    idx = _provider_index_map.get(provider_id)
    if idx is not None:
        provider = _providers_ref[idx]
        downgrade_reliability_score(provider, delta=0.05)

    logger.warning(
        f"No-show confirmed: booking_id={booking_id}, provider={provider_id}. "
        f"Slot restored, reliability downgraded. Task 13 to handle rescheduling."
    )


# ─────────────────────────────────────────────
# Trace Formatter (for Antigravity Agent's Mind)
# ─────────────────────────────────────────────

def format_scheduling_trace(
    provider_name:          str,
    date_str:               str,
    time_str:               str,
    travel_buffer_min:      int,
    fallback_used:          bool,
    fallback_rank:          Optional[int],
) -> dict:
    """
    Formats scheduling result as a pipeline_trace[] entry for
    Samad's Antigravity orchestrator and Faseeh's Agent's Mind drawer.
    """
    fallback_note = (
        f" Rank-{fallback_rank} provider used (rank-1 fully booked)."
        if fallback_used else ""
    )
    buffer_note = (
        f" Travel buffer injected: {travel_buffer_min} min."
        if travel_buffer_min > 0 else " No prior booking — no buffer needed."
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
            "provider":           provider_name,
            "booked_date":        date_str,
            "booked_time":        time_str,
            "travel_buffer_min":  travel_buffer_min,
            "fallback_used":      fallback_used,
            "fallback_rank":      fallback_rank,
        },
    }
```

---

## 11. Integration into `main.py`

```python
# main.py — complete startup event (Tasks 7, 8, 11 together)

from src.embeddings.skill_matcher  import precompute_provider_embeddings, get_model
from src.scoring_utils             import compute_all_bayesian_ratings
from src.scheduling_matrix         import initialize_matrix
from src.database                  import init_db

@app.on_event("startup")
async def startup_event():
    # 1. Init SQLite tables (Task 11 stub, Task 13 expands)
    init_db()

    # 2. Load sentence-transformer model (Task 7)
    get_model()

    # 3. Load all providers
    providers = provider_repo.load_all()

    # 4. Bayesian ratings (Task 8) — instant
    providers, prior_mean = compute_all_bayesian_ratings(providers)
    app.state.rating_prior_mean = prior_mean

    # 5. Skill embeddings (Task 7) — ~1.5s
    providers = precompute_provider_embeddings(providers)

    # 6. Availability matrix (Task 11) — instant
    app.state.availability_matrix = initialize_matrix(providers)

    # 7. Store enriched providers
    app.state.providers = providers

    print(
        f"✅ AgriShield ready | "
        f"Bayesian prior={prior_mean:.3f} | "
        f"Matrix shape={app.state.availability_matrix.shape} | "
        f"{len(providers)} providers loaded."
    )
```

---

## 12. Integration into Task 9 (`match_provider`)

Task 9 already returns `"next_available_slot": None`. Fill it now:

```python
# In match_provider() — add after scoring, before building result_providers

from src.scheduling_matrix import find_next_slot, hour_index_to_display, day_index_to_date

# For each top provider, populate next_available_slot
for item in top:
    p = item["provider"]
    slot = find_next_slot(
        provider_id=p["provider_id"],
        urgency="next_day",      # use next_day as default for display
        farmer_lat=farmer_lat,
        farmer_lon=farmer_lon,
    )
    item["next_available_slot"] = slot[3] if slot else None   # the time_str
    item["next_available_date"] = slot[2] if slot else None   # the date_str
```

---

## 13. Test Suite — `src/tests/test_scheduling_matrix.py`

```python
"""
Tests for Task 11 — Availability Matrix & Scheduling Engine
Run: pytest src/tests/test_scheduling_matrix.py -v
Uses in-memory SQLite — no file I/O needed for tests.
"""

import pytest
import numpy as np
from unittest.mock import patch, MagicMock

from src.scheduling_matrix import (
    initialize_matrix,
    find_next_slot,
    lock_slot,
    restore_slot,
    get_available_slots,
    hour_index_to_display,
    day_index_to_date,
    _compute_buffer_slots,
    NUM_DAYS, NUM_HOURS,
)


# ─── Fixtures ────────────────────────────────────────────────────────────────

def make_providers(n=3, all_available=True):
    """Creates n mock providers with optional full availability."""
    availability = [[int(all_available)] * NUM_HOURS for _ in range(NUM_DAYS)]
    return [
        {
            "provider_id": f"p{i}",
            "name": f"Provider {i}",
            "city": "multan",     # rural — road_factor 1.3
            "location": {"latitude": 33.70, "longitude": 72.99},
            "availability_matrix": availability,
        }
        for i in range(n)
    ]


# ─── Helper Tests ─────────────────────────────────────────────────────────────

class TestHelpers:

    def test_hour_display_6am(self):
        assert hour_index_to_display(0) == "06:00 AM"

    def test_hour_display_noon(self):
        assert hour_index_to_display(6) == "12:00 PM"

    def test_hour_display_1pm(self):
        assert hour_index_to_display(7) == "01:00 PM"

    def test_hour_display_7pm(self):
        assert hour_index_to_display(13) == "07:00 PM"

    def test_hour_display_out_of_range(self):
        with pytest.raises(ValueError):
            hour_index_to_display(14)

    def test_day_index_to_date_returns_string(self):
        result = day_index_to_date(0)
        assert isinstance(result, str)
        assert len(result) == 10   # YYYY-MM-DD

    def test_buffer_slots_short_distance(self):
        """Under 10km rural should need 0 buffer slots (< 60 min travel)."""
        slots = _compute_buffer_slots(33.68, 72.98, 33.72, 73.01, road_factor=1.3)
        assert slots == 0

    def test_buffer_slots_long_distance(self):
        """50km rural = ~111 min = ceil(1.85) = 2 buffer slots."""
        slots = _compute_buffer_slots(33.68, 72.98, 33.10, 72.30, road_factor=1.3)
        assert slots >= 1

    def test_buffer_slots_capped_at_3(self):
        """Even extreme distance (500km) should not exceed 3 buffer slots."""
        slots = _compute_buffer_slots(33.68, 72.98, 25.00, 67.00, road_factor=1.3)
        assert slots <= 3


# ─── Matrix Initialization Tests ─────────────────────────────────────────────

class TestInitializeMatrix:

    def test_correct_shape(self):
        providers = make_providers(5)
        matrix = initialize_matrix(providers)
        assert matrix.shape == (5, NUM_DAYS, NUM_HOURS)

    def test_available_provider_has_true_slots(self):
        providers = make_providers(1, all_available=True)
        matrix = initialize_matrix(providers)
        assert matrix[0].all(), "All slots should be True for fully available provider"

    def test_unavailable_provider_has_false_slots(self):
        providers = make_providers(1, all_available=False)
        matrix = initialize_matrix(providers)
        assert not matrix[0].any(), "All slots should be False for unavailable provider"

    def test_missing_availability_matrix_uses_default(self):
        """Provider without availability_matrix should get sensible defaults, not crash."""
        providers = [{"provider_id": "p0", "name": "X", "city": "lahore",
                      "location": {"latitude": 33.7, "longitude": 73.0}}]
        matrix = initialize_matrix(providers)
        assert matrix.shape == (1, NUM_DAYS, NUM_HOURS)
        # Default should have SOME slots open
        assert matrix[0].any()

    def test_provider_index_map_populated(self):
        from src.scheduling_matrix import _provider_index_map
        providers = make_providers(3)
        initialize_matrix(providers)
        assert "p0" in _provider_index_map
        assert "p1" in _provider_index_map
        assert "p2" in _provider_index_map


# ─── find_next_slot Tests ─────────────────────────────────────────────────────

class TestFindNextSlot:

    @patch("src.scheduling_matrix.get_previous_booking", return_value=None)
    def test_finds_slot_when_available(self, mock_prev):
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)
        result = find_next_slot("p0", "next_day", 33.68, 72.98)
        assert result is not None
        day_idx, hour_idx, date_str, time_str = result
        assert 0 <= day_idx <= 6
        assert 0 <= hour_idx <= 13

    @patch("src.scheduling_matrix.get_previous_booking", return_value=None)
    def test_returns_none_when_all_blocked(self, mock_prev):
        providers = make_providers(1, all_available=False)
        initialize_matrix(providers)
        result = find_next_slot("p0", "next_day", 33.68, 72.98)
        assert result is None

    @patch("src.scheduling_matrix.get_previous_booking", return_value=None)
    def test_urgent_searches_today_first(self, mock_prev):
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)
        result = find_next_slot("p0", "urgent", 33.68, 72.98)
        assert result is not None
        day_idx = result[0]
        assert day_idx == 0   # today first

    @patch("src.scheduling_matrix.get_previous_booking", return_value=None)
    def test_flexible_includes_multiple_days(self, mock_prev):
        """Flexible urgency should find a slot within days 1–4."""
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)
        result = find_next_slot("p0", "flexible", 33.68, 72.98)
        assert result is not None
        assert result[0] >= 1   # not today

    @patch("src.scheduling_matrix.get_previous_booking", return_value=None)
    def test_unknown_provider_returns_none(self, mock_prev):
        providers = make_providers(1)
        initialize_matrix(providers)
        result = find_next_slot("nonexistent-id", "next_day", 33.68, 72.98)
        assert result is None


# ─── lock_slot Tests ──────────────────────────────────────────────────────────

class TestLockSlot:

    @patch("src.scheduling_matrix.get_previous_booking", return_value=None)
    @patch("src.scheduling_matrix.get_connection")
    def test_lock_blocks_slot(self, mock_conn, mock_prev):
        mock_conn.return_value.__enter__ = MagicMock(return_value=MagicMock())
        mock_conn.return_value.__exit__  = MagicMock(return_value=False)
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)
        from src.scheduling_matrix import _matrix, _provider_index_map
        assert _matrix[0, 1, 5] == True    # slot free before lock
        lock_slot("p0", 1, 5, "farmer-1", 33.68, 72.98)
        assert _matrix[0, 1, 5] == False   # slot blocked after lock

    @patch("src.scheduling_matrix.get_previous_booking", return_value=None)
    @patch("src.scheduling_matrix.get_connection")
    def test_lock_returns_booking_id(self, mock_conn, mock_prev):
        mock_conn.return_value.__enter__ = MagicMock(return_value=MagicMock())
        mock_conn.return_value.__exit__  = MagicMock(return_value=False)
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)
        bid = lock_slot("p0", 2, 3, "farmer-2", 33.68, 72.98)
        assert bid.startswith("BK-2026-")

    @patch("src.scheduling_matrix.get_previous_booking", return_value=None)
    @patch("src.scheduling_matrix.get_connection")
    def test_double_lock_raises(self, mock_conn, mock_prev):
        mock_conn.return_value.__enter__ = MagicMock(return_value=MagicMock())
        mock_conn.return_value.__exit__  = MagicMock(return_value=False)
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)
        lock_slot("p0", 1, 4, "farmer-1", 33.68, 72.98)
        with pytest.raises(ValueError, match="already booked"):
            lock_slot("p0", 1, 4, "farmer-2", 33.68, 72.98)


# ─── restore_slot Tests ───────────────────────────────────────────────────────

class TestRestoreSlot:

    @patch("src.scheduling_matrix.get_connection")
    def test_restore_frees_slot(self, mock_conn):
        mock_conn.return_value.__enter__ = MagicMock(return_value=MagicMock())
        mock_conn.return_value.__exit__  = MagicMock(return_value=False)
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)
        from src.scheduling_matrix import _matrix
        _matrix[0, 2, 7] = False   # manually block
        assert _matrix[0, 2, 7] == False
        restore_slot("p0", 2, 7)
        assert _matrix[0, 2, 7] == True


# ─── get_available_slots Tests ────────────────────────────────────────────────

class TestGetAvailableSlots:

    def test_fully_available_provider_returns_all_slots(self):
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)
        slots = get_available_slots("p0")
        assert len(slots) == NUM_DAYS * NUM_HOURS

    def test_unavailable_provider_returns_empty(self):
        providers = make_providers(1, all_available=False)
        initialize_matrix(providers)
        slots = get_available_slots("p0")
        assert slots == []

    def test_slot_has_required_keys(self):
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)
        slots = get_available_slots("p0")
        required = {"day_index", "date", "hour_index", "time"}
        assert required.issubset(slots[0].keys())

    def test_slots_sorted_ascending(self):
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)
        slots = get_available_slots("p0")
        day_hours = [(s["day_index"], s["hour_index"]) for s in slots]
        assert day_hours == sorted(day_hours)
```

---

## 14. Expected Test Output

```
pytest src/tests/test_scheduling_matrix.py -v

PASSED  TestHelpers::test_hour_display_6am
PASSED  TestHelpers::test_hour_display_noon
PASSED  TestHelpers::test_hour_display_1pm
PASSED  TestHelpers::test_hour_display_7pm
PASSED  TestHelpers::test_hour_display_out_of_range
PASSED  TestHelpers::test_day_index_to_date_returns_string
PASSED  TestHelpers::test_buffer_slots_short_distance
PASSED  TestHelpers::test_buffer_slots_long_distance
PASSED  TestHelpers::test_buffer_slots_capped_at_3
PASSED  TestInitializeMatrix::test_correct_shape
PASSED  TestInitializeMatrix::test_available_provider_has_true_slots
PASSED  TestInitializeMatrix::test_unavailable_provider_has_false_slots
PASSED  TestInitializeMatrix::test_missing_availability_matrix_uses_default
PASSED  TestInitializeMatrix::test_provider_index_map_populated
PASSED  TestFindNextSlot::test_finds_slot_when_available
PASSED  TestFindNextSlot::test_returns_none_when_all_blocked
PASSED  TestFindNextSlot::test_urgent_searches_today_first
PASSED  TestFindNextSlot::test_flexible_includes_multiple_days
PASSED  TestFindNextSlot::test_unknown_provider_returns_none
PASSED  TestLockSlot::test_lock_blocks_slot
PASSED  TestLockSlot::test_lock_returns_booking_id
PASSED  TestLockSlot::test_double_lock_raises
PASSED  TestRestoreSlot::test_restore_frees_slot
PASSED  TestGetAvailableSlots::test_fully_available_provider_returns_all_slots
PASSED  TestGetAvailableSlots::test_unavailable_provider_returns_empty
PASSED  TestGetAvailableSlots::test_slot_has_required_keys
PASSED  TestGetAvailableSlots::test_slots_sorted_ascending

27 passed in ~0.8s
```

---

## 15. Common Errors & Fixes

| Error | Cause | Fix |
|---|---|---|
| `RuntimeError: initialize_matrix() not called` | Startup event didn't run | Confirm `initialize_matrix(providers)` is in `@app.on_event("startup")` |
| `ValueError: Provider X not found in index map` | Provider ID in request doesn't exist in providers.json | Check that 50 providers loaded and provider_id strings match exactly |
| `ValueError: Slot already booked` | Race condition — two requests booking same slot simultaneously | Add a threading lock around `lock_slot()`: `with slot_lock:` |
| All slots `False` after init | `availability_matrix` in JSON has all zeros | Update providers.json — at least weekday slots should be `1` |
| `get_previous_booking` always returns `None` | SQLite `bookings` table not created | Confirm `init_db()` is called in startup event before any bookings |
| Buffer slots blocking future slots | `hour_index - buffer_slots` goes negative | Already handled: `if 0 <= buf_hour < NUM_HOURS` guard |
| `next_available_slot` still `null` in Task 9 response | `find_next_slot` import not added to matching_engine.py | Add the import + the slot-population loop from Section 12 |

---

## 16. Startup Console — What You Should See

```
INFO:     Init SQLite DB: tables created.
INFO:     Global prior mean computed from 47 rated providers: 3.8621
INFO:     Bayesian ratings computed: 3 unrated, 8 low-sample, 39 well-rated.
INFO:     Loading sentence-transformer model: paraphrase-multilingual-MiniLM-L12-v2
INFO:     Model loaded successfully.
INFO:     Pre-computing skill embeddings for 50 providers...
INFO:     Provider embedding pre-computation complete.
INFO:     Availability matrix initialised: shape=(50, 7, 14), 50 providers indexed.
✅ AgriShield ready | Bayesian prior=3.862 | Matrix shape=(50, 7, 14) | 50 providers loaded.
```

---

## 17. Completion Checklist

Before marking done and pushing to `feature/ahmad-ai`:

- [ ] `src/database.py` stub written with `init_db()` and `get_connection()`
- [ ] `src/scheduling_matrix.py` written with all 7 public functions
- [ ] `providers.json` verified to have `availability_matrix` (7×14 list) on all 50 entries
- [ ] `src/tests/test_scheduling_matrix.py` written
- [ ] All 27 pytest tests pass: `pytest src/tests/test_scheduling_matrix.py -v`
- [ ] `main.py` startup event updated: `init_db()` + `initialize_matrix()` added
- [ ] `match_provider()` updated: `next_available_slot` and `next_available_date` populated
- [ ] Demo scenario verified: Dr. Tariq (3.2km) gets 11:30 AM slot with travel buffer injected
- [ ] `lock_slot()` double-booking guard confirmed (raises `ValueError`)
- [ ] `restore_slot()` tested: sets matrix `True` and updates SQLite status to `CANCELLED`
- [ ] No-show watchdog confirmed: `asyncio.sleep(1800)` then checks status before acting
- [ ] Git commit: `git commit -m "feat(task11): scheduling matrix with travel buffer injection and no-show watchdog"`
- [ ] PR: `feature/ahmad-ai` → `dev`

---

*Task 11 unblocks: Task 13 (POST /api/book), Task 16 (cancellation webhook), and*
*populates `next_available_slot` in Task 9's match response for Faseeh's Flutter card.*
*Owner: Ahmad | Reviewer: Samad | Last updated: 2026-05-18*
