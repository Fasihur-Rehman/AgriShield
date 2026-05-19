# Task 13 — `POST /api/book` Booking Endpoint & Simulation Engine
## Full Specification, Implementation Guide & Verification Checklist

> **Owner:** Ahmad (ML & Backend Engineer) | Branch: `feature/ahmad-ai`
> **Day:** 3 | Block: 7–8 (after Task 11 is verified)
> **Criticality:** 🔴 CRITICAL — this is the **"Action Simulation" criterion**, worth
> **15% of the total judging rubric**. Judges are explicitly looking for:
> visible booking confirmation, mock SMS dispatch, farm state transition,
> and a before/after system state snapshot. Without this task, the demo ends
> at "provider recommended" and never shows the system actually *doing* anything.
> This task is also what Samad's `SimulationAgent` calls as its final execution step.
> **Estimated time:** 3–3.5 hours
> **Files produced:** `src/routes/book.py`, `src/simulation_engine.py`

---

## 1. Dependency Map — Full Honesty

### Hard Dependencies (all must be ✅ before starting)

| Dependency | Source | Status | Why needed |
|---|---|---|---|
| `lock_slot()` | Ahmad Task 11 | ✅ Done | Blocks the slot in the matrix on booking |
| `restore_slot()` | Ahmad Task 11 | ✅ Done | Used by cancellation cascade inside this task |
| `find_next_slot()` | Ahmad Task 11 | ✅ Done | Re-runs slot search during auto-rescheduling |
| `no_show_watchdog()` | Ahmad Task 11 | ✅ Done | Scheduled as background task after every booking |
| `match_provider()` | Ahmad Task 9 | ✅ Done | Re-called during auto-rescheduling |
| `downgrade_reliability_score()` | Ahmad Task 8 | ✅ Done | Called on no-show and cancellation |
| SQLite `bookings` table | Ahmad Task 11 stub | ✅ Done | `database.py` already has `init_db()` |
| `haversine_km()` | Ahmad Task 5 | ✅ Done | SMS payload map link generation |

### Zero Dependency on Teammates

| Teammate | Dependency? | Reason |
|---|---|---|
| Haseeb (Whisper, TFLite, Flutter) | ❌ None | NLP/vision separate; Flutter consumes this endpoint |
| Faseeh (UI widgets) | ❌ None | Frontend reads booking response; produces no inputs |
| Samad (Antigravity) | ❌ None | Samad's SimulationAgent *calls* this — doesn't feed into it |
| Usman (CI) | ❌ None | Tests are yours to write here |

### Teammate Coordination (time-sensitive, not blocking)

| Teammate | What they need | When |
|---|---|---|
| **Haseeb** | Live `POST /api/book` on ngrok — booking button in Flutter | Day 3 morning sync |
| **Faseeh** | `booking_receipt` fields + `state_transition` before/after for outcome map | Day 3 morning sync |
| **Samad** | `execution_log[]` array format — SimulationAgent reads this as its tool call response | Day 3 morning sync |

---

## 2. What This Task Produces — The Complete Picture

Task 13 delivers **two files** and **five action simulations** in a single request:

```
POST /api/book
      │
      ├── [1] Validate BookingRequest (Pydantic)
      ├── [2] Snapshot BEFORE state (farm status, slot status, neighbor status)
      ├── [3] lock_slot() — blocks matrix, writes SQLite                    ← Task 11
      ├── [4] calculate_price() — itemized PKR breakdown                    ← pricing logic
      │
      ├── [5] SIMULATION CHAIN (all 5 must execute and be logged):
      │     ├── Action 1: Mock SMS/WhatsApp to provider
      │     ├── Action 2: Mock community alert (if contagion_flag=True)
      │     ├── Action 3: Farm state transition (Healthy → Treatment Assigned)
      │     ├── Action 4: Generate PDF receipt (base64)
      │     └── Action 5: Schedule no-show watchdog (30 min background task)
      │
      ├── [6] Snapshot AFTER state
      ├── [7] Build execution_log[] with timestamps
      ├── [8] Schedule no_show_watchdog() FastAPI background task
      └── [9] Return BookingResponse with receipt, state_transition, execution_log
```

---

## 3. Request Schema

```
POST /api/book
Content-Type: application/json
```

### Request Body — `BookingRequest`

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `provider_id` | `str` | ✅ Yes | — | ID of provider being booked (from `/api/match` response) |
| `farmer_id` | `str` | ✅ Yes | — | Farmer identifier |
| `farmer_lat` | `float` | ✅ Yes | — | Farmer GPS latitude |
| `farmer_lon` | `float` | ✅ Yes | — | Farmer GPS longitude |
| `day_index` | `int` | ✅ Yes | — | Matrix day index 0–6 (from `find_next_slot`) |
| `hour_index` | `int` | ✅ Yes | — | Matrix hour index 0–13 (from `find_next_slot`) |
| `urgency` | `str` | No | `"next_day"` | Urgency level — affects pricing |
| `complexity_tier` | `str` | No | `"basic"` | `"basic"` \| `"intermediate"` \| `"complex"` |
| `subsidy_flag` | `str` | No | `"NONE"` | `"FULL_SUBSIDY"` \| `"PARTIAL_SUBSIDY"` \| `"NONE"` |
| `disease_name` | `str` | No | `"Unknown"` | Diagnosed disease — included in SMS payload |
| `contagion_flag` | `bool` | No | `False` | If True, triggers community alert simulation |
| `contagion_radius_km` | `float` | No | `0.0` | Radius for community alert |
| `farmer_is_returning` | `bool` | No | `False` | Triggers loyalty discount |
| `raw_text` | `str` | No | `""` | Original farmer input — stored for rescheduling |

### Validation Rules

```python
provider_id:       min_length=1, must exist in app.state.providers
farmer_id:         min_length=1
farmer_lat:        ge=-90.0, le=90.0
farmer_lon:        ge=-180.0, le=180.0
day_index:         ge=0, le=6
hour_index:        ge=0, le=13
urgency:           one of {"urgent", "next_day", "flexible"}
complexity_tier:   one of {"basic", "intermediate", "complex"}
subsidy_flag:      one of {"FULL_SUBSIDY", "PARTIAL_SUBSIDY", "NONE"}
contagion_radius_km: ge=0.0
```

### Example Request Body — Demo Scenario

```json
{
  "provider_id":        "dr-tariq-001",
  "farmer_id":          "farmer-g13-001",
  "farmer_lat":         33.6844,
  "farmer_lon":         72.9892,
  "day_index":          1,
  "hour_index":         5,
  "urgency":            "next_day",
  "complexity_tier":    "complex",
  "subsidy_flag":       "FULL_SUBSIDY",
  "disease_name":       "Wheat Yellow Rust",
  "contagion_flag":     true,
  "contagion_radius_km":2.5,
  "farmer_is_returning":false,
  "raw_text":           "paton pe peela powder agaya hai"
}
```

---

## 4. Pricing Logic

This task embeds the pricing calculation directly.
No external pricing endpoint is called — it runs inline during booking.

### Formula

```python
SEASON_MULTIPLIERS = {
    "kharif_harvest": 1.4,
    "rabi_sowing":    1.25,
    "off_season":     0.85,
}
COMPLEXITY_PREMIUM = {"basic": 0, "intermediate": 300, "complex": 700}
KM_RATE            = 15     # PKR per km
LOYALTY_DISCOUNT   = 200    # PKR off for returning farmers

def calculate_price(
    provider:          dict,
    distance_km:       float,
    urgency:           str,
    complexity_tier:   str,
    subsidy_flag:      str,
    farmer_is_returning: bool,
    active_requests:   int,
    available_providers: int,
    current_season:    str = "off_season",
) -> dict:
    base_fare       = int(provider["standard_fee"])
    travel_allow    = int(round(distance_km * KM_RATE))
    complexity_prem = COMPLEXITY_PREMIUM[complexity_tier]

    # Surge
    demand_ratio    = active_requests / max(available_providers, 1)
    surge           = min(max(demand_ratio, 1.0), 3.0)
    season_mult     = SEASON_MULTIPLIERS.get(current_season, 1.0)
    urgency_scores  = {"urgent": 3, "next_day": 2, "flexible": 1}
    urgency_factor  = 1.0 + (urgency_scores.get(urgency, 2) - 1) * 0.1
    surge_factor    = round(surge * season_mult * urgency_factor, 3)

    # Subtotal before subsidy
    subtotal = int(round(
        (base_fare + travel_allow + complexity_prem) * surge_factor
    ))

    # Deductions
    loyalty_disc    = LOYALTY_DISCOUNT if farmer_is_returning else 0
    safety_net_sub  = subtotal if subsidy_flag == "FULL_SUBSIDY" else (
                      int(subtotal * 0.5) if subsidy_flag == "PARTIAL_SUBSIDY" else 0
                      )

    final_price     = max(0, subtotal - loyalty_disc - safety_net_sub)

    return {
        "base_fare_pkr":          base_fare,
        "travel_allowance_pkr":   travel_allow,
        "complexity_premium_pkr": complexity_prem,
        "surge_multiplier":       surge_factor,
        "loyalty_discount_pkr":   loyalty_disc,
        "safety_net_subsidy_pkr": safety_net_sub,
        "final_price_pkr":        final_price,
        "currency":               "PKR",
        "subsidy_applied":        subsidy_flag,
        "receipt_display": {
            "Base Fare":          f"PKR {base_fare:,}",
            "Travel Allowance":   f"PKR {travel_allow:,}",
            "Severity Surcharge": f"PKR {complexity_prem:,}",
            "Surge":              f"×{surge_factor}",
            "Loyalty Discount":   f"-PKR {loyalty_disc:,}" if loyalty_disc else "—",
            "Safety Net Subsidy": f"-PKR {safety_net_sub:,}" if safety_net_sub else "—",
            "TOTAL":              f"PKR {final_price:,}",
        }
    }
```

**Critical:** All PKR values must be `int`. Never return floats for any PKR field.
Haseeb's Dart `int` parser will crash on `1500.0`.

---

## 5. Simulation Engine — All 5 Actions

### Action 1 — Mock SMS/WhatsApp to Provider

```python
def simulate_sms_to_doctor(
    provider:       dict,
    farmer_lat:     float,
    farmer_lon:     float,
    disease_name:   str,
    booked_date:    str,
    booked_time:    str,
    booking_id:     str,
) -> dict:
    """
    Simulates a WhatsApp/SMS message to the provider.
    In production this would call Twilio or WhatsApp Business API.
    For the hackathon, generates a realistic mock payload and returns
    a simulated "SENT" confirmation with a mock message_id.
    """
    google_maps_link = (
        f"https://maps.google.com/?q={farmer_lat},{farmer_lon}"
    )
    message_body = (
        f"AgriShield Booking Alert\n"
        f"Booking ID: {booking_id}\n"
        f"Patient: Farmer (lat={farmer_lat:.4f}, lon={farmer_lon:.4f})\n"
        f"Issue: {disease_name}\n"
        f"Appointment: {booked_date} at {booked_time}\n"
        f"Location: {google_maps_link}\n"
        f"Please confirm your attendance."
    )
    return {
        "action":     "POST /api/sms/doctor",
        "status":     "SENT",
        "recipient":  provider["name"],
        "channel":    "whatsapp_simulation",
        "message_id": f"mock-wa-{booking_id[-6:].lower()}",
        "message_preview": message_body[:120] + "...",
        "timestamp":  datetime.utcnow().isoformat() + "Z",
    }
```

### Action 2 — Mock Community Alert (conditional)

```python
def simulate_community_alert(
    farmer_lat:          float,
    farmer_lon:          float,
    disease_name:        str,
    contagion_radius_km: float,
    providers:           list[dict],
) -> dict:
    """
    Simulates a geofenced warning broadcast to neighboring farms
    within contagion_radius_km of the infected farm.

    Uses haversine_km to find nearby farms from providers.json
    (providers serve as farm proxies in mock data).
    Returns count of alerts sent and target farm IDs.
    """
    nearby = [
        p["provider_id"] for p in providers
        if haversine_km(
            farmer_lat, farmer_lon,
            p["location"]["latitude"],
            p["location"]["longitude"]
        ) <= contagion_radius_km
    ]
    alert_msg_urdu = (
        f"خبردار: آپ کے {contagion_radius_km}کلومیٹر کے قریب "
        f"{disease_name} کا پھیلاؤ ہوا ہے۔ فوری اپنی فصل کا معائنہ کریں۔"
    )
    return {
        "action":       "POST /api/alerts/community",
        "status":       "SENT",
        "alerts_sent":  len(nearby),
        "target_ids":   nearby[:10],   # cap display at 10
        "radius_km":    contagion_radius_km,
        "disease":      disease_name,
        "message_urdu": alert_msg_urdu,
        "timestamp":    datetime.utcnow().isoformat() + "Z",
    }
```

### Action 3 — Farm State Transition

```python
FARM_STATE_MACHINE = {
    "Healthy":            "Infected",
    "Infected":           "Treatment Assigned",
    "Treatment Assigned": "Under Treatment",
    "Under Treatment":    "Recovered",
    "Recovered":          "Healthy",
}

def simulate_farm_state_transition(
    farmer_id:    str,
    current_state: str = "Healthy",
) -> dict:
    """
    Transitions the farm's status through the AgriShield state machine.
    On booking confirmation, farm always moves to "Treatment Assigned".
    Stored in SQLite farms table (created in this task's init_db expansion).
    """
    new_state = "Treatment Assigned"   # booking always results in this

    # Update SQLite
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO farm_status (farmer_id, status, updated_at)
            VALUES (?, ?, datetime('now'))
            ON CONFLICT(farmer_id) DO UPDATE SET
                status=excluded.status, updated_at=excluded.updated_at
            """,
            (farmer_id, new_state)
        )
        conn.commit()

    return {
        "action":    "PUT /api/farm/status",
        "status":    "SUCCESS",
        "farmer_id": farmer_id,
        "before":    current_state,
        "after":     new_state,
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }
```

### Action 4 — PDF Receipt Generation

```python
def generate_pdf_receipt(
    booking_id:       str,
    provider:         dict,
    farmer_id:        str,
    booked_date:      str,
    booked_time:      str,
    price_breakdown:  dict,
    disease_name:     str,
) -> dict:
    """
    Generates a booking confirmation receipt as a base64-encoded PDF.
    Uses reportlab for PDF generation (pip install reportlab).

    The PDF contains:
      - AgriShield header + booking ID
      - Provider name, specialization, appointment time
      - Itemized price breakdown table
      - QR code placeholder (booking_id)

    Returns base64 string — Flutter decodes and displays/saves it.
    If reportlab unavailable, returns a plain-text mock receipt.
    """
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
        import io, base64

        buffer = io.BytesIO()
        c = canvas.Canvas(buffer, pagesize=A4)
        w, h = A4

        # Header
        c.setFont("Helvetica-Bold", 18)
        c.drawString(50, h - 60, "AgriShield Booking Receipt")
        c.setFont("Helvetica", 11)
        c.drawString(50, h - 85, f"Booking ID: {booking_id}")
        c.drawString(50, h - 105, f"Date Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")

        # Provider info
        c.setFont("Helvetica-Bold", 13)
        c.drawString(50, h - 140, "Provider Details")
        c.setFont("Helvetica", 11)
        c.drawString(50, h - 160, f"Name:         {provider['name']}")
        c.drawString(50, h - 178, f"Appointment:  {booked_date} at {booked_time}")
        c.drawString(50, h - 196, f"Disease:      {disease_name}")

        # Price table
        c.setFont("Helvetica-Bold", 13)
        c.drawString(50, h - 230, "Price Breakdown")
        c.setFont("Helvetica", 11)
        y = h - 252
        for label, amount in price_breakdown["receipt_display"].items():
            c.drawString(60,  y, label)
            c.drawString(300, y, str(amount))
            y -= 18
            if label == "TOTAL":
                c.setFont("Helvetica-Bold", 12)

        c.save()
        pdf_bytes = buffer.getvalue()
        pdf_b64   = base64.b64encode(pdf_bytes).decode("utf-8")

        return {
            "action":        "GENERATE /api/receipt/pdf",
            "status":        "SUCCESS",
            "pdf_base64":    pdf_b64,
            "file_size_kb":  round(len(pdf_bytes) / 1024, 1),
            "timestamp":     datetime.utcnow().isoformat() + "Z",
        }

    except ImportError:
        # Fallback: plain text receipt as base64
        import base64
        receipt_text = (
            f"AGRISHIELD BOOKING RECEIPT\n"
            f"{'='*40}\n"
            f"Booking ID:  {booking_id}\n"
            f"Provider:    {provider['name']}\n"
            f"Appointment: {booked_date} at {booked_time}\n"
            f"Disease:     {disease_name}\n"
            f"{'='*40}\n"
        )
        for label, amount in price_breakdown["receipt_display"].items():
            receipt_text += f"{label:<25} {amount}\n"

        b64 = base64.b64encode(receipt_text.encode()).decode()
        return {
            "action":     "GENERATE /api/receipt/pdf",
            "status":     "SUCCESS (text fallback)",
            "pdf_base64": b64,
            "file_size_kb": round(len(receipt_text) / 1024, 1),
            "timestamp":  datetime.utcnow().isoformat() + "Z",
        }
```

---

## 6. Response Schema — Complete Specification

### Top-Level `BookingResponse`

```json
{
  "booking_id":       "BK-2026-A4F2C1D8",
  "status":           "CONFIRMED",
  "provider_name":    "Dr. Tariq Mahmood",
  "booked_date":      "2026-05-19",
  "booked_time":      "11:00 AM",
  "price_breakdown":  { ... },
  "execution_log":    [ ... ],
  "state_transition": { "before": {...}, "after": {...} },
  "pdf_receipt_b64":  "JVBERi0xLjQK...",
  "trace":            { ... }
}
```

### `execution_log[]` — Judges Score This Directly

This array is the judge-facing proof that actions were executed. Every action gets an entry.

```json
[
  {
    "action":     "POST /api/bookings",
    "status":     "SUCCESS",
    "booking_id": "BK-2026-A4F2C1D8",
    "timestamp":  "2026-05-18T10:22:05Z"
  },
  {
    "action":     "POST /api/sms/doctor",
    "status":     "SENT",
    "message_id": "mock-wa-c1d8",
    "recipient":  "Dr. Tariq Mahmood",
    "timestamp":  "2026-05-18T10:22:06Z"
  },
  {
    "action":      "POST /api/alerts/community",
    "status":      "SENT",
    "alerts_sent": 5,
    "radius_km":   2.5,
    "timestamp":   "2026-05-18T10:22:07Z"
  },
  {
    "action":    "PUT /api/farm/status",
    "status":    "SUCCESS",
    "before":    "Healthy",
    "after":     "Treatment Assigned",
    "timestamp": "2026-05-18T10:22:08Z"
  },
  {
    "action":       "GENERATE /api/receipt/pdf",
    "status":       "SUCCESS",
    "file_size_kb": 42.3,
    "timestamp":    "2026-05-18T10:22:09Z"
  }
]
```

**Rule:** Action 3 (community alert) only appears if `contagion_flag=True` in the request.
When it's absent, `execution_log` has 4 entries instead of 5 — that's correct, not a bug.

### `state_transition` — Before/After for Faseeh's Outcome Map

```json
{
  "before": {
    "farm_status":     "Healthy",
    "slot_status":     "FREE",
    "community_alert": "No active alerts",
    "snapshot_time":   "2026-05-18T10:22:04Z"
  },
  "after": {
    "farm_status":     "Treatment Assigned",
    "slot_status":     "BOOKED — Dr. Tariq Mahmood at 11:00 AM",
    "community_alert": "5 farms alerted within 2.5km",
    "sms_dispatched":  true,
    "receipt_ready":   true,
    "snapshot_time":   "2026-05-18T10:22:10Z"
  }
}
```

### `trace` — SimulationAgent Trace Entry

```json
{
  "agent":   "SimulationAgent",
  "module":  "BookingAndSimulationEngine",
  "type":    "OutcomeEvaluation",
  "content": "All 5 simulation actions executed. Booking BK-2026-A4F2C1D8 confirmed for Dr. Tariq Mahmood on 2026-05-19 at 11:00 AM. SMS dispatched. 5 community alerts sent within 2.5km. Farm transitioned: Healthy → Treatment Assigned. PDF receipt generated (42KB).",
  "metadata": {
    "booking_id":      "BK-2026-A4F2C1D8",
    "actions_executed": 5,
    "final_price_pkr":  0,
    "subsidy_applied":  "FULL_SUBSIDY"
  }
}
```

---

## 7. Auto-Rescheduling Cascade

When `restore_slot()` is called (cancellation or no-show), this task owns the
rescheduling logic. It re-calls `match_provider()` and `lock_slot()` automatically.

```python
async def auto_reschedule(
    original_request: dict,   # stored in bookings table as raw_text + farmer coords
    cancelled_provider_id: str,
    app_state,
) -> Optional[str]:
    """
    Called by:
      - POST /api/webhooks/cancellation
      - no_show_watchdog() after 30-minute timeout

    Steps:
      1. Re-call match_provider() with same farmer request, excluding cancelled provider
      2. find_next_slot() on new top-ranked provider
      3. lock_slot() — new booking
      4. simulate_sms_to_doctor() — notify new provider
      5. Return new booking_id

    Returns new booking_id if successful, None if all providers exhausted.
    """
    # Exclude the cancelled provider from future matches for this request
    providers = [
        p for p in app_state.providers
        if p["provider_id"] != cancelled_provider_id
    ]

    constraints = {
        "allowed_provider_types": original_request.get(
            "allowed_provider_types", ["commercial", "ngo", "philanthropist", "government"]
        ),
        "max_fee_pkr":   original_request.get("max_fee_pkr", 999999),
        "subsidy_flag":  original_request.get("subsidy_flag", "NONE"),
        "fallback_route":"remote_agronomist_core",
    }

    new_match = await match_provider(
        farmer_lat=        original_request["farmer_lat"],
        farmer_lon=        original_request["farmer_lon"],
        farmer_raw_text=   original_request.get("raw_text", "crop issue"),
        search_constraints=constraints,
        providers=         providers,
        top_n=1,
    )

    if new_match["status"] == "FALLBACK" or not new_match["top_providers"]:
        logger.warning("Auto-reschedule failed — no providers available.")
        return None

    new_provider_id = new_match["top_providers"][0]["provider_id"]
    slot = find_next_slot(
        new_provider_id,
        urgency=   original_request.get("urgency", "next_day"),
        farmer_lat=original_request["farmer_lat"],
        farmer_lon=original_request["farmer_lon"],
    )

    if not slot:
        return None

    day_idx, hour_idx, date_str, time_str = slot
    new_booking_id = lock_slot(
        provider_id=new_provider_id,
        day_index=  day_idx,
        hour_index= hour_idx,
        farmer_id=  original_request["farmer_id"],
        farmer_lat= original_request["farmer_lat"],
        farmer_lon= original_request["farmer_lon"],
    )

    logger.info(
        f"Auto-rescheduled: old_provider={cancelled_provider_id}, "
        f"new_provider={new_provider_id}, new_booking={new_booking_id}"
    )
    return new_booking_id
```

---

## 8. Expanded SQLite Schema

Task 11 created the `bookings` table. Expand `init_db()` in `database.py` to add
the `farm_status` table that Action 3 writes to:

```python
# database.py — expand init_db() to add farm_status table

def init_db():
    with get_connection() as conn:
        # bookings — already exists from Task 11 stub
        conn.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                booking_id      TEXT PRIMARY KEY,
                provider_id     TEXT NOT NULL,
                farmer_id       TEXT NOT NULL,
                booking_day     INTEGER NOT NULL,
                booking_hour    INTEGER NOT NULL,
                farmer_lat      REAL NOT NULL,
                farmer_lon      REAL NOT NULL,
                status          TEXT DEFAULT 'CONFIRMED',
                raw_text        TEXT DEFAULT '',
                max_fee_pkr     INTEGER DEFAULT 999999,
                subsidy_flag    TEXT DEFAULT 'NONE',
                urgency         TEXT DEFAULT 'next_day',
                created_at      TEXT DEFAULT (datetime('now'))
            )
        """)
        # NEW: farm_status — one row per farmer_id, upserted on each booking
        conn.execute("""
            CREATE TABLE IF NOT EXISTS farm_status (
                farmer_id   TEXT PRIMARY KEY,
                status      TEXT DEFAULT 'Healthy',
                updated_at  TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_bookings_provider_day
            ON bookings(provider_id, booking_day)
        """)
        conn.commit()
```

**Note:** `raw_text`, `max_fee_pkr`, `subsidy_flag`, `urgency` are added to `bookings`
in this task so `auto_reschedule()` can reconstruct the original request without the
farmer having to resubmit.

---

## 9. Complete Implementation — `src/routes/book.py`

```python
"""
Task 13 — POST /api/book Booking & Simulation Engine
AgriShield | feature/ahmad-ai branch

Handles booking confirmation + all 5 simulation actions in one atomic request.
This is the "Action Simulation" criterion worth 15% of the judging rubric.

Files:
  src/routes/book.py       ← FastAPI route (this file)
  src/simulation_engine.py ← Simulation action functions (imported here)
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from src.scheduling_matrix import (
    lock_slot, find_next_slot, restore_slot,
    no_show_watchdog, day_index_to_date, hour_index_to_display,
)
from src.simulation_engine import (
    simulate_sms_to_doctor,
    simulate_community_alert,
    simulate_farm_state_transition,
    generate_pdf_receipt,
    calculate_price,
    auto_reschedule,
)
from src.database import get_connection

logger = logging.getLogger(__name__)
router = APIRouter(tags=["booking"])

VALID_URGENCIES       = {"urgent", "next_day", "flexible"}
VALID_COMPLEXITY      = {"basic", "intermediate", "complex"}
VALID_SUBSIDY_FLAGS   = {"FULL_SUBSIDY", "PARTIAL_SUBSIDY", "NONE"}


# ─────────────────────────────────────────────
# Request Schema
# ─────────────────────────────────────────────

class BookingRequest(BaseModel):
    provider_id:          str   = Field(..., min_length=1)
    farmer_id:            str   = Field(..., min_length=1)
    farmer_lat:           float = Field(..., ge=-90.0, le=90.0)
    farmer_lon:           float = Field(..., ge=-180.0, le=180.0)
    day_index:            int   = Field(..., ge=0, le=6)
    hour_index:           int   = Field(..., ge=0, le=13)
    urgency:              str   = Field(default="next_day")
    complexity_tier:      str   = Field(default="basic")
    subsidy_flag:         str   = Field(default="NONE")
    disease_name:         str   = Field(default="Unknown Crop Disease")
    contagion_flag:       bool  = Field(default=False)
    contagion_radius_km:  float = Field(default=0.0, ge=0.0)
    farmer_is_returning:  bool  = Field(default=False)
    raw_text:             str   = Field(default="")

    @field_validator("urgency")
    @classmethod
    def validate_urgency(cls, v):
        if v not in VALID_URGENCIES:
            raise ValueError(f"urgency must be one of {VALID_URGENCIES}")
        return v

    @field_validator("complexity_tier")
    @classmethod
    def validate_complexity(cls, v):
        if v not in VALID_COMPLEXITY:
            raise ValueError(f"complexity_tier must be one of {VALID_COMPLEXITY}")
        return v

    @field_validator("subsidy_flag")
    @classmethod
    def validate_subsidy(cls, v):
        if v not in VALID_SUBSIDY_FLAGS:
            raise ValueError(f"subsidy_flag must be one of {VALID_SUBSIDY_FLAGS}")
        return v

    model_config = {
        "json_schema_extra": {
            "example": {
                "provider_id":        "dr-tariq-001",
                "farmer_id":          "farmer-g13-001",
                "farmer_lat":         33.6844,
                "farmer_lon":         72.9892,
                "day_index":          1,
                "hour_index":         5,
                "urgency":            "next_day",
                "complexity_tier":    "complex",
                "subsidy_flag":       "FULL_SUBSIDY",
                "disease_name":       "Wheat Yellow Rust",
                "contagion_flag":     True,
                "contagion_radius_km":2.5
            }
        }
    }


# ─────────────────────────────────────────────
# Route Handler
# ─────────────────────────────────────────────

@router.post(
    "/api/book",
    summary="Confirm booking + execute all simulation actions",
    description=(
        "Locks the provider slot, calculates the price, and executes the full "
        "5-action simulation chain: SMS to doctor, community alert, farm state "
        "transition, PDF receipt generation, and no-show watchdog scheduling."
    ),
)
async def api_book(
    req: BookingRequest,
    background_tasks: BackgroundTasks,
    request: Request,
) -> dict:

    # ── Guard: server ready ───────────────────────────────────────────────
    if not hasattr(request.app.state, "providers"):
        raise HTTPException(503, detail="Server not ready. Try again shortly.")

    providers = request.app.state.providers

    # ── Guard: provider exists ────────────────────────────────────────────
    provider = next(
        (p for p in providers if p["provider_id"] == req.provider_id), None
    )
    if not provider:
        raise HTTPException(
            404, detail=f"Provider '{req.provider_id}' not found."
        )

    # ── Step 1: Snapshot BEFORE state ────────────────────────────────────
    booked_date  = day_index_to_date(req.day_index)
    booked_time  = hour_index_to_display(req.hour_index)

    before_state = {
        "farm_status":     _get_farm_status(req.farmer_id),
        "slot_status":     "FREE",
        "community_alert": "No active alerts",
        "snapshot_time":   datetime.utcnow().isoformat() + "Z",
    }

    # ── Step 2: Lock slot (Task 11) ───────────────────────────────────────
    try:
        booking_id = lock_slot(
            provider_id=req.provider_id,
            day_index=  req.day_index,
            hour_index= req.hour_index,
            farmer_id=  req.farmer_id,
            farmer_lat= req.farmer_lat,
            farmer_lon= req.farmer_lon,
        )
    except ValueError as e:
        raise HTTPException(409, detail=str(e))   # slot already taken

    # Persist extra booking fields for auto-rescheduling
    _store_booking_context(booking_id, req)

    # ── Step 3: Calculate price ───────────────────────────────────────────
    from src.geo_utils import haversine_km
    distance_km = haversine_km(
        req.farmer_lat, req.farmer_lon,
        provider["location"]["latitude"],
        provider["location"]["longitude"],
    )
    price_breakdown = calculate_price(
        provider=           provider,
        distance_km=        distance_km,
        urgency=            req.urgency,
        complexity_tier=    req.complexity_tier,
        subsidy_flag=       req.subsidy_flag,
        farmer_is_returning=req.farmer_is_returning,
        active_requests=    _count_active_requests(),
        available_providers=_count_available_providers(providers),
    )

    # ── Step 4: Run simulation chain ──────────────────────────────────────
    execution_log = []

    # Booking record entry (always first)
    execution_log.append({
        "action":     "POST /api/bookings",
        "status":     "SUCCESS",
        "booking_id": booking_id,
        "timestamp":  datetime.utcnow().isoformat() + "Z",
    })

    # Action 1: SMS to doctor
    sms_result = simulate_sms_to_doctor(
        provider=    provider,
        farmer_lat=  req.farmer_lat,
        farmer_lon=  req.farmer_lon,
        disease_name=req.disease_name,
        booked_date= booked_date,
        booked_time= booked_time,
        booking_id=  booking_id,
    )
    execution_log.append(sms_result)

    # Action 2: Community alert (conditional)
    alert_result = None
    if req.contagion_flag and req.contagion_radius_km > 0:
        alert_result = simulate_community_alert(
            farmer_lat=          req.farmer_lat,
            farmer_lon=          req.farmer_lon,
            disease_name=        req.disease_name,
            contagion_radius_km= req.contagion_radius_km,
            providers=           providers,
        )
        execution_log.append(alert_result)

    # Action 3: Farm state transition
    farm_result = simulate_farm_state_transition(
        farmer_id=     req.farmer_id,
        current_state= before_state["farm_status"],
    )
    execution_log.append(farm_result)

    # Action 4: PDF receipt
    pdf_result = generate_pdf_receipt(
        booking_id=      booking_id,
        provider=        provider,
        farmer_id=       req.farmer_id,
        booked_date=     booked_date,
        booked_time=     booked_time,
        price_breakdown= price_breakdown,
        disease_name=    req.disease_name,
    )
    execution_log.append(pdf_result)

    # Action 5: Schedule no-show watchdog
    background_tasks.add_task(
        no_show_watchdog,
        booking_id=  booking_id,
        provider_id= req.provider_id,
        day_index=   req.day_index,
        hour_index=  req.hour_index,
    )

    # ── Step 5: Snapshot AFTER state ─────────────────────────────────────
    after_state = {
        "farm_status":     farm_result["after"],
        "slot_status":     f"BOOKED — {provider['name']} at {booked_time}",
        "community_alert": (
            f"{alert_result['alerts_sent']} farms alerted within "
            f"{req.contagion_radius_km}km"
            if alert_result else "No alert triggered"
        ),
        "sms_dispatched":  True,
        "receipt_ready":   pdf_result["status"].startswith("SUCCESS"),
        "snapshot_time":   datetime.utcnow().isoformat() + "Z",
    }

    # ── Step 6: Build trace ───────────────────────────────────────────────
    actions_count = len(execution_log)
    trace = {
        "agent":   "SimulationAgent",
        "module":  "BookingAndSimulationEngine",
        "type":    "OutcomeEvaluation",
        "content": (
            f"All {actions_count} simulation actions executed. "
            f"Booking {booking_id} confirmed for {provider['name']} "
            f"on {booked_date} at {booked_time}. "
            f"SMS dispatched. "
            f"{f\"{alert_result['alerts_sent']} community alerts sent within {req.contagion_radius_km}km. \" if alert_result else ''}"
            f"Farm transitioned: {before_state['farm_status']} → {farm_result['after']}. "
            f"PDF receipt generated ({pdf_result.get('file_size_kb', 0)}KB)."
        ),
        "metadata": {
            "booking_id":       booking_id,
            "actions_executed": actions_count,
            "final_price_pkr":  price_breakdown["final_price_pkr"],
            "subsidy_applied":  req.subsidy_flag,
        },
    }

    logger.info(
        f"POST /api/book SUCCESS | booking={booking_id} | "
        f"provider={provider['name']} | {booked_date} {booked_time} | "
        f"price=PKR {price_breakdown['final_price_pkr']}"
    )

    return {
        "booking_id":      booking_id,
        "status":          "CONFIRMED",
        "provider_name":   provider["name"],
        "booked_date":     booked_date,
        "booked_time":     booked_time,
        "price_breakdown": price_breakdown,
        "execution_log":   execution_log,
        "state_transition":{"before": before_state, "after": after_state},
        "pdf_receipt_b64": pdf_result.get("pdf_base64", ""),
        "trace":           trace,
    }


# ─────────────────────────────────────────────
# Private Helpers
# ─────────────────────────────────────────────

def _get_farm_status(farmer_id: str) -> str:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT status FROM farm_status WHERE farmer_id = ?",
            (farmer_id,)
        ).fetchone()
    return row["status"] if row else "Healthy"


def _store_booking_context(booking_id: str, req: BookingRequest) -> None:
    """Stores request context in bookings table for auto-rescheduling."""
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE bookings SET
                raw_text    = ?,
                max_fee_pkr = ?,
                subsidy_flag= ?,
                urgency     = ?
            WHERE booking_id = ?
            """,
            (req.raw_text, 999999, req.subsidy_flag, req.urgency, booking_id)
        )
        conn.commit()


def _count_active_requests() -> int:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS c FROM bookings WHERE status = 'CONFIRMED'"
        ).fetchone()
    return row["c"] if row else 1


def _count_available_providers(providers: list[dict]) -> int:
    return sum(
        1 for p in providers
        if p.get("active_workload", 0) < p.get("capacity", 1)
    )
```

---

## 10. Registering the Router in `main.py`

```python
# main.py — add alongside match_router
from src.routes.book import router as book_router
app.include_router(book_router)
```

---

## 11. Haseeb's Dart Integration Contract

```dart
// models/booking_models.dart

class BookingRequest {
  final String providerId;
  final String farmerId;
  final double farmerLat;
  final double farmerLon;
  final int    dayIndex;
  final int    hourIndex;
  final String urgency;
  final String complexityTier;
  final String subsidyFlag;
  final String diseaseName;
  final bool   contagionFlag;
  final double contagionRadiusKm;
  final bool   farmerIsReturning;
  final String rawText;

  Map<String, dynamic> toJson() => {
    'provider_id':          providerId,
    'farmer_id':            farmerId,
    'farmer_lat':           farmerLat,
    'farmer_lon':           farmerLon,
    'day_index':            dayIndex,
    'hour_index':           hourIndex,
    'urgency':              urgency,
    'complexity_tier':      complexityTier,
    'subsidy_flag':         subsidyFlag,
    'disease_name':         diseaseName,
    'contagion_flag':       contagionFlag,
    'contagion_radius_km':  contagionRadiusKm,
    'farmer_is_returning':  farmerIsReturning,
    'raw_text':             rawText,
  };
}

class ExecutionLogEntry {
  final String action;
  final String status;
  final String timestamp;
  final Map<String, dynamic> extras;

  ExecutionLogEntry.fromJson(Map<String, dynamic> j)
      : action    = j['action']    as String,
        status    = j['status']    as String,
        timestamp = j['timestamp'] as String,
        extras    = Map<String, dynamic>.from(j)
          ..remove('action')
          ..remove('status')
          ..remove('timestamp');
}

class BookingResponse {
  final String bookingId;
  final String status;
  final String providerName;
  final String bookedDate;
  final String bookedTime;
  final Map<String, dynamic> priceBreakdown;
  final List<ExecutionLogEntry> executionLog;
  final Map<String, dynamic> stateTransition;
  final String pdfReceiptB64;

  BookingResponse.fromJson(Map<String, dynamic> j)
      : bookingId       = j['booking_id']     as String,
        status          = j['status']         as String,
        providerName    = j['provider_name']  as String,
        bookedDate      = j['booked_date']    as String,
        bookedTime      = j['booked_time']    as String,
        priceBreakdown  = j['price_breakdown'] as Map<String, dynamic>,
        executionLog    = (j['execution_log'] as List)
                            .map((e) => ExecutionLogEntry.fromJson(
                                e as Map<String, dynamic>))
                            .toList(),
        stateTransition = j['state_transition'] as Map<String, dynamic>,
        pdfReceiptB64   = j['pdf_receipt_b64']  as String;

  bool get isConfirmed => status == 'CONFIRMED';

  // Receipt display rows for Faseeh's receipt widget
  Map<String, String> get receiptRows =>
      Map<String, String>.from(
          priceBreakdown['receipt_display'] as Map);
}
```

---

## 12. Test Suite — `src/tests/test_route_book.py`

```python
"""
Tests for Task 13 — POST /api/book route and simulation engine
Run: pytest src/tests/test_route_book.py -v
"""

import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from fastapi.testclient import TestClient
from main import app

VALID_PROVIDER = {
    "provider_id": "dr-tariq-001",
    "name": "Dr. Tariq Mahmood",
    "standard_fee": 0,
    "provider_type": "philanthropist",
    "location": {"latitude": 33.71, "longitude": 72.99},
    "capacity": 5,
    "active_workload": 2,
    "city": "islamabad",
}

VALID_BODY = {
    "provider_id":        "dr-tariq-001",
    "farmer_id":          "farmer-001",
    "farmer_lat":         33.6844,
    "farmer_lon":         72.9892,
    "day_index":          1,
    "hour_index":         5,
    "urgency":            "next_day",
    "complexity_tier":    "complex",
    "subsidy_flag":       "FULL_SUBSIDY",
    "disease_name":       "Wheat Yellow Rust",
    "contagion_flag":     True,
    "contagion_radius_km":2.5,
}


@pytest.fixture
def client():
    app.state.providers = [VALID_PROVIDER]
    return TestClient(app)


class TestHTTPStatus:

    @patch("src.routes.book.lock_slot",           return_value="BK-2026-TEST0001")
    @patch("src.routes.book._get_farm_status",    return_value="Healthy")
    @patch("src.routes.book._store_booking_context")
    @patch("src.simulation_engine.simulate_sms_to_doctor",
           return_value={"action":"POST /api/sms/doctor","status":"SENT","timestamp":"2026T","message_id":"mock"})
    @patch("src.simulation_engine.simulate_community_alert",
           return_value={"action":"POST /api/alerts/community","status":"SENT","alerts_sent":5,"timestamp":"2026T"})
    @patch("src.simulation_engine.simulate_farm_state_transition",
           return_value={"action":"PUT /api/farm/status","status":"SUCCESS","before":"Healthy","after":"Treatment Assigned","timestamp":"2026T"})
    @patch("src.simulation_engine.generate_pdf_receipt",
           return_value={"action":"GENERATE /api/receipt/pdf","status":"SUCCESS","pdf_base64":"abc","file_size_kb":42,"timestamp":"2026T"})
    def test_valid_request_returns_200(self, *mocks, client):
        r = client.post("/api/book", json=VALID_BODY)
        assert r.status_code == 200

    def test_missing_provider_id_returns_422(self, client):
        body = {**VALID_BODY}
        del body["provider_id"]
        assert client.post("/api/book", json=body).status_code == 422

    def test_unknown_provider_returns_404(self, client):
        body = {**VALID_BODY, "provider_id": "nonexistent"}
        assert client.post("/api/book", json=body).status_code == 404

    @patch("src.routes.book.lock_slot",
           side_effect=ValueError("Slot already booked: ..."))
    @patch("src.routes.book._get_farm_status", return_value="Healthy")
    def test_double_booking_returns_409(self, mock_status, mock_lock, client):
        r = client.post("/api/book", json=VALID_BODY)
        assert r.status_code == 409

    def test_invalid_day_index_returns_422(self, client):
        body = {**VALID_BODY, "day_index": 9}
        assert client.post("/api/book", json=body).status_code == 422

    def test_invalid_complexity_tier_returns_422(self, client):
        body = {**VALID_BODY, "complexity_tier": "extreme"}
        assert client.post("/api/book", json=body).status_code == 422


class TestResponseSchema:

    @patch("src.routes.book.lock_slot",           return_value="BK-2026-TEST0001")
    @patch("src.routes.book._get_farm_status",    return_value="Healthy")
    @patch("src.routes.book._store_booking_context")
    @patch("src.simulation_engine.simulate_sms_to_doctor",
           return_value={"action":"POST /api/sms/doctor","status":"SENT","timestamp":"Z","message_id":"m"})
    @patch("src.simulation_engine.simulate_community_alert",
           return_value={"action":"POST /api/alerts/community","status":"SENT","alerts_sent":5,"timestamp":"Z"})
    @patch("src.simulation_engine.simulate_farm_state_transition",
           return_value={"action":"PUT /api/farm/status","status":"SUCCESS","before":"Healthy","after":"Treatment Assigned","timestamp":"Z"})
    @patch("src.simulation_engine.generate_pdf_receipt",
           return_value={"action":"GENERATE /api/receipt/pdf","status":"SUCCESS","pdf_base64":"abc","file_size_kb":42,"timestamp":"Z"})
    def test_all_top_level_keys_present(self, *mocks, client):
        data = client.post("/api/book", json=VALID_BODY).json()
        required = {"booking_id","status","provider_name","booked_date",
                    "booked_time","price_breakdown","execution_log",
                    "state_transition","pdf_receipt_b64","trace"}
        assert required.issubset(data.keys())

    @patch("src.routes.book.lock_slot",           return_value="BK-2026-TEST0001")
    @patch("src.routes.book._get_farm_status",    return_value="Healthy")
    @patch("src.routes.book._store_booking_context")
    @patch("src.simulation_engine.simulate_sms_to_doctor",
           return_value={"action":"POST /api/sms/doctor","status":"SENT","timestamp":"Z","message_id":"m"})
    @patch("src.simulation_engine.simulate_community_alert",
           return_value={"action":"POST /api/alerts/community","status":"SENT","alerts_sent":5,"timestamp":"Z"})
    @patch("src.simulation_engine.simulate_farm_state_transition",
           return_value={"action":"PUT /api/farm/status","status":"SUCCESS","before":"Healthy","after":"Treatment Assigned","timestamp":"Z"})
    @patch("src.simulation_engine.generate_pdf_receipt",
           return_value={"action":"GENERATE /api/receipt/pdf","status":"SUCCESS","pdf_base64":"abc","file_size_kb":42,"timestamp":"Z"})
    def test_execution_log_has_5_entries_when_contagion_true(self, *mocks, client):
        data = client.post("/api/book", json=VALID_BODY).json()
        # booking record + sms + alert + farm_status + pdf = 5
        assert len(data["execution_log"]) == 5

    @patch("src.routes.book.lock_slot",           return_value="BK-2026-TEST0001")
    @patch("src.routes.book._get_farm_status",    return_value="Healthy")
    @patch("src.routes.book._store_booking_context")
    @patch("src.simulation_engine.simulate_sms_to_doctor",
           return_value={"action":"POST /api/sms/doctor","status":"SENT","timestamp":"Z","message_id":"m"})
    @patch("src.simulation_engine.simulate_farm_state_transition",
           return_value={"action":"PUT /api/farm/status","status":"SUCCESS","before":"Healthy","after":"Treatment Assigned","timestamp":"Z"})
    @patch("src.simulation_engine.generate_pdf_receipt",
           return_value={"action":"GENERATE /api/receipt/pdf","status":"SUCCESS","pdf_base64":"abc","file_size_kb":42,"timestamp":"Z"})
    def test_execution_log_has_4_entries_when_no_contagion(self, *mocks, client):
        body = {**VALID_BODY, "contagion_flag": False}
        data = client.post("/api/book", json=body).json()
        # booking record + sms + farm_status + pdf = 4 (no alert)
        assert len(data["execution_log"]) == 4

    @patch("src.routes.book.lock_slot",           return_value="BK-2026-TEST0001")
    @patch("src.routes.book._get_farm_status",    return_value="Healthy")
    @patch("src.routes.book._store_booking_context")
    @patch("src.simulation_engine.simulate_sms_to_doctor",
           return_value={"action":"POST /api/sms/doctor","status":"SENT","timestamp":"Z","message_id":"m"})
    @patch("src.simulation_engine.simulate_community_alert",
           return_value={"action":"POST /api/alerts/community","status":"SENT","alerts_sent":5,"timestamp":"Z"})
    @patch("src.simulation_engine.simulate_farm_state_transition",
           return_value={"action":"PUT /api/farm/status","status":"SUCCESS","before":"Healthy","after":"Treatment Assigned","timestamp":"Z"})
    @patch("src.simulation_engine.generate_pdf_receipt",
           return_value={"action":"GENERATE /api/receipt/pdf","status":"SUCCESS","pdf_base64":"abc","file_size_kb":42,"timestamp":"Z"})
    def test_state_transition_before_healthy_after_treatment(self, *mocks, client):
        data = client.post("/api/book", json=VALID_BODY).json()
        st = data["state_transition"]
        assert st["before"]["farm_status"] == "Healthy"
        assert st["after"]["farm_status"]  == "Treatment Assigned"

    @patch("src.routes.book.lock_slot",           return_value="BK-2026-TEST0001")
    @patch("src.routes.book._get_farm_status",    return_value="Healthy")
    @patch("src.routes.book._store_booking_context")
    @patch("src.simulation_engine.simulate_sms_to_doctor",
           return_value={"action":"POST /api/sms/doctor","status":"SENT","timestamp":"Z","message_id":"m"})
    @patch("src.simulation_engine.simulate_community_alert",
           return_value={"action":"POST /api/alerts/community","status":"SENT","alerts_sent":5,"timestamp":"Z"})
    @patch("src.simulation_engine.simulate_farm_state_transition",
           return_value={"action":"PUT /api/farm/status","status":"SUCCESS","before":"Healthy","after":"Treatment Assigned","timestamp":"Z"})
    @patch("src.simulation_engine.generate_pdf_receipt",
           return_value={"action":"GENERATE /api/receipt/pdf","status":"SUCCESS","pdf_base64":"abc","file_size_kb":42,"timestamp":"Z"})
    def test_trace_type_is_outcome_evaluation(self, *mocks, client):
        data = client.post("/api/book", json=VALID_BODY).json()
        assert data["trace"]["type"]  == "OutcomeEvaluation"
        assert data["trace"]["agent"] == "SimulationAgent"

    @patch("src.routes.book.lock_slot",           return_value="BK-2026-TEST0001")
    @patch("src.routes.book._get_farm_status",    return_value="Healthy")
    @patch("src.routes.book._store_booking_context")
    @patch("src.simulation_engine.simulate_sms_to_doctor",
           return_value={"action":"POST /api/sms/doctor","status":"SENT","timestamp":"Z","message_id":"m"})
    @patch("src.simulation_engine.simulate_community_alert",
           return_value={"action":"POST /api/alerts/community","status":"SENT","alerts_sent":5,"timestamp":"Z"})
    @patch("src.simulation_engine.simulate_farm_state_transition",
           return_value={"action":"PUT /api/farm/status","status":"SUCCESS","before":"Healthy","after":"Treatment Assigned","timestamp":"Z"})
    @patch("src.simulation_engine.generate_pdf_receipt",
           return_value={"action":"GENERATE /api/receipt/pdf","status":"SUCCESS","pdf_base64":"abc","file_size_kb":42,"timestamp":"Z"})
    def test_full_subsidy_results_in_zero_price(self, *mocks, client):
        data = client.post("/api/book", json=VALID_BODY).json()
        assert data["price_breakdown"]["final_price_pkr"] == 0

    @patch("src.routes.book.lock_slot",           return_value="BK-2026-TEST0001")
    @patch("src.routes.book._get_farm_status",    return_value="Healthy")
    @patch("src.routes.book._store_booking_context")
    @patch("src.simulation_engine.simulate_sms_to_doctor",
           return_value={"action":"POST /api/sms/doctor","status":"SENT","timestamp":"Z","message_id":"m"})
    @patch("src.simulation_engine.simulate_community_alert",
           return_value={"action":"POST /api/alerts/community","status":"SENT","alerts_sent":5,"timestamp":"Z"})
    @patch("src.simulation_engine.simulate_farm_state_transition",
           return_value={"action":"PUT /api/farm/status","status":"SUCCESS","before":"Healthy","after":"Treatment Assigned","timestamp":"Z"})
    @patch("src.simulation_engine.generate_pdf_receipt",
           return_value={"action":"GENERATE /api/receipt/pdf","status":"SUCCESS","pdf_base64":"abc","file_size_kb":42,"timestamp":"Z"})
    def test_booking_id_starts_with_bk_2026(self, *mocks, client):
        data = client.post("/api/book", json=VALID_BODY).json()
        assert data["booking_id"].startswith("BK-2026-")

    @patch("src.routes.book.lock_slot",           return_value="BK-2026-TEST0001")
    @patch("src.routes.book._get_farm_status",    return_value="Healthy")
    @patch("src.routes.book._store_booking_context")
    @patch("src.simulation_engine.simulate_sms_to_doctor",
           return_value={"action":"POST /api/sms/doctor","status":"SENT","timestamp":"Z","message_id":"m"})
    @patch("src.simulation_engine.simulate_community_alert",
           return_value={"action":"POST /api/alerts/community","status":"SENT","alerts_sent":5,"timestamp":"Z"})
    @patch("src.simulation_engine.simulate_farm_state_transition",
           return_value={"action":"PUT /api/farm/status","status":"SUCCESS","before":"Healthy","after":"Treatment Assigned","timestamp":"Z"})
    @patch("src.simulation_engine.generate_pdf_receipt",
           return_value={"action":"GENERATE /api/receipt/pdf","status":"SUCCESS","pdf_base64":"abc","file_size_kb":42,"timestamp":"Z"})
    def test_pdf_base64_is_non_empty_string(self, *mocks, client):
        data = client.post("/api/book", json=VALID_BODY).json()
        assert isinstance(data["pdf_receipt_b64"], str)
        assert len(data["pdf_receipt_b64"]) > 0
```

---

## 13. Expected Test Output

```
pytest src/tests/test_route_book.py -v

PASSED  TestHTTPStatus::test_valid_request_returns_200
PASSED  TestHTTPStatus::test_missing_provider_id_returns_422
PASSED  TestHTTPStatus::test_unknown_provider_returns_404
PASSED  TestHTTPStatus::test_double_booking_returns_409
PASSED  TestHTTPStatus::test_invalid_day_index_returns_422
PASSED  TestHTTPStatus::test_invalid_complexity_tier_returns_422
PASSED  TestResponseSchema::test_all_top_level_keys_present
PASSED  TestResponseSchema::test_execution_log_has_5_entries_when_contagion_true
PASSED  TestResponseSchema::test_execution_log_has_4_entries_when_no_contagion
PASSED  TestResponseSchema::test_state_transition_before_healthy_after_treatment
PASSED  TestResponseSchema::test_trace_type_is_outcome_evaluation
PASSED  TestResponseSchema::test_full_subsidy_results_in_zero_price
PASSED  TestResponseSchema::test_booking_id_starts_with_bk_2026
PASSED  TestResponseSchema::test_pdf_base64_is_non_empty_string

14 passed in ~1.4s
```

---

## 14. Common Errors & Fixes

| Error | Cause | Fix |
|---|---|---|
| `409 Conflict` on valid request | Slot already locked by a previous test call | Use a different `day_index`/`hour_index` combo, or restore the slot first |
| `404 Not Found` for provider | `app.state.providers` doesn't have that `provider_id` | Check providers.json has the correct `provider_id` field |
| `final_price_pkr` is float | `standard_fee` stored as float in providers.json | All PKR fields must be wrapped in `int(round(...))` — already in `calculate_price()` |
| `pdf_receipt_b64` is empty string | `reportlab` not installed | `pip install reportlab` — falls back to text receipt automatically if missing |
| `execution_log` has 5 entries when `contagion_flag=False` | Alert simulation called unconditionally | Check `if req.contagion_flag and req.contagion_radius_km > 0:` guard |
| `farm_status` table not found | `init_db()` not updated with new schema | Re-run `init_db()` after updating `database.py` — it's idempotent |
| No-show watchdog fires immediately in tests | `asyncio.sleep(1800)` skipped | Mock `no_show_watchdog` in route tests — watchdog has its own test in Task 11 |
| `trace.type` is not `"OutcomeEvaluation"` | Wrong type string | Must be exactly `"OutcomeEvaluation"` — Faseeh's drawer maps this to green card |

---

## 15. Completion Checklist

Before marking done and pushing to `feature/ahmad-ai`:

- [ ] `database.py` `init_db()` expanded with `farm_status` table and `raw_text`/`urgency`/`subsidy_flag` columns on `bookings`
- [ ] `src/simulation_engine.py` written with all 5 simulation functions + `calculate_price()` + `auto_reschedule()`
- [ ] `src/routes/book.py` written with full route handler
- [ ] `pip install reportlab` run (for PDF generation)
- [ ] Both routers registered in `main.py`: `app.include_router(book_router)`
- [ ] `src/tests/test_route_book.py` written
- [ ] All 14 pytest tests pass: `pytest src/tests/test_route_book.py -v`
- [ ] Demo scenario verified end-to-end: budget=0 → PKR 0 receipt, `contagion_flag=True` → 5 alerts in log
- [ ] `execution_log` confirmed to have exactly 5 entries with `contagion_flag=True`
- [ ] `state_transition.before.farm_status` = `"Healthy"`, `after` = `"Treatment Assigned"`
- [ ] `trace.type` confirmed as exactly `"OutcomeEvaluation"`
- [ ] PDF base64 string decoded manually to verify it renders (online base64 PDF decoder)
- [ ] ngrok URL shared with Haseeb + Day 3 morning sync completed
- [ ] Samad given `execution_log[]` format for SimulationAgent trace config
- [ ] Git commit: `git commit -m "feat(task13): POST /api/book with 5-action simulation engine"`
- [ ] PR: `feature/ahmad-ai` → `dev`

---

*Task 13 unblocks: Samad's SimulationAgent (final pipeline step),*
*Faseeh's outcome map + receipt widget + execution log timeline,*
*and Haseeb's booking confirmation screen.*
*Owner: Ahmad | Reviewer: Samad | Last updated: 2026-05-18*
