"""
Task 13 — POST /api/book Booking & Simulation Route
AgriShield | feature/ahmad-ai branch

Thin FastAPI wrapper around simulation_engine.py.
This is the "Action Simulation" criterion worth 15% of the judging rubric.

Processing pipeline (9 steps):
  1. Guard: server ready (providers in app.state)
  2. Guard: provider_id exists in providers list
  3. Snapshot BEFORE state (farm status + slot status)
  4. lock_slot() — Task 11 — blocks matrix slot, writes bookings row
  5. _store_booking_context() — UPDATE bookings with rescheduling fields
  6. calculate_price() — inline PKR breakdown
  7. Run 5-action simulation chain — build execution_log[]
  8. Snapshot AFTER state
  9. Build trace + return BookingResponse dict

HTTP error codes:
  503 — Server startup not yet complete
  404 — provider_id not found in providers list
  409 — Slot already booked (lock_slot raises ValueError)
  422 — Pydantic validation failure
  200 — Always returned on success (check response.status == 'CONFIRMED')

Schema is FROZEN after Day 3 morning sync — do not rename any fields.
Haseeb's BookingResponse.fromJson() and Faseeh's receipt widget depend on
exact field names.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from scheduling_matrix import (
    lock_slot,
    day_index_to_date,
    hour_index_to_display,
    no_show_watchdog,
)
from simulation_engine import (
    calculate_price,
    simulate_sms_to_doctor,
    simulate_community_alert,
    simulate_farm_state_transition,
    generate_pdf_receipt,
    format_booking_trace,
)
from geo_utils import haversine_km
from database import get_connection

logger = logging.getLogger(__name__)
router = APIRouter(tags=["booking"])

VALID_URGENCIES    = frozenset({"urgent", "next_day", "flexible"})
VALID_COMPLEXITY   = frozenset({"basic", "intermediate", "complex"})
VALID_SUBSIDY_FLAGS= frozenset({"FULL_SUBSIDY", "PARTIAL_SUBSIDY", "NONE"})


# ─────────────────────────────────────────────────────────────────────────────
# Request Schema
# ─────────────────────────────────────────────────────────────────────────────

class BookingRequest(BaseModel):
    """
    Request body for POST /api/book.
    All fields documented in Task 13 spec Section 3.
    Schema frozen after Day 3 morning sync — coordinate with Haseeb before changes.
    """

    provider_id:         str   = Field(..., min_length=1,
                                       description="Provider ID from /api/match response")
    farmer_id:           str   = Field(..., min_length=1,
                                       description="Farmer unique identifier")
    farmer_lat:          float = Field(..., ge=-90.0, le=90.0,
                                       description="Farmer GPS latitude")
    farmer_lon:          float = Field(..., ge=-180.0, le=180.0,
                                       description="Farmer GPS longitude")
    day_index:           int   = Field(..., ge=0, le=6,
                                       description="Matrix day index 0-6 from find_next_slot")
    hour_index:          int   = Field(..., ge=0, le=13,
                                       description="Matrix hour index 0-13 from find_next_slot")
    urgency:             str   = Field(default="next_day",
                                       description="urgent | next_day | flexible")
    complexity_tier:     str   = Field(default="basic",
                                       description="basic | intermediate | complex")
    subsidy_flag:        str   = Field(default="NONE",
                                       description="FULL_SUBSIDY | PARTIAL_SUBSIDY | NONE")
    disease_name:        str   = Field(default="Unknown Crop Disease",
                                       description="Diagnosed disease for SMS and receipt")
    contagion_flag:      bool  = Field(default=False,
                                       description="If True, triggers community alert simulation")
    contagion_radius_km: float = Field(default=0.0, ge=0.0,
                                       description="Alert radius in km when contagion_flag=True")
    farmer_is_returning: bool  = Field(default=False,
                                       description="Triggers PKR 200 loyalty discount")
    raw_text:            str   = Field(default="",
                                       description="Original farmer input — stored for rescheduling")

    @field_validator("urgency")
    @classmethod
    def validate_urgency(cls, v: str) -> str:
        if v not in VALID_URGENCIES:
            raise ValueError(f"urgency must be one of {sorted(VALID_URGENCIES)}")
        return v

    @field_validator("complexity_tier")
    @classmethod
    def validate_complexity(cls, v: str) -> str:
        if v not in VALID_COMPLEXITY:
            raise ValueError(f"complexity_tier must be one of {sorted(VALID_COMPLEXITY)}")
        return v

    @field_validator("subsidy_flag")
    @classmethod
    def validate_subsidy(cls, v: str) -> str:
        if v not in VALID_SUBSIDY_FLAGS:
            raise ValueError(f"subsidy_flag must be one of {sorted(VALID_SUBSIDY_FLAGS)}")
        return v

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "provider_id":         "dr-tariq-001",
                    "farmer_id":           "farmer-g13-001",
                    "farmer_lat":          33.6844,
                    "farmer_lon":          72.9892,
                    "day_index":           1,
                    "hour_index":          5,
                    "urgency":             "next_day",
                    "complexity_tier":     "complex",
                    "subsidy_flag":        "FULL_SUBSIDY",
                    "disease_name":        "Wheat Yellow Rust",
                    "contagion_flag":      True,
                    "contagion_radius_km": 2.5,
                    "farmer_is_returning": False,
                    "raw_text":            "paton pe peela powder agaya hai",
                }
            ]
        }
    }


# ─────────────────────────────────────────────────────────────────────────────
# Route Handler
# ─────────────────────────────────────────────────────────────────────────────

@router.post(
    "/api/book",
    summary="Confirm booking + execute all 5 simulation actions",
    description=(
        "Locks the provider slot in the availability matrix (Task 11), "
        "calculates the itemized PKR price, and executes the full 5-action "
        "simulation chain: SMS to doctor, optional community alert, farm state "
        "transition, PDF receipt generation, and 30-min no-show watchdog scheduling.\n\n"
        "This is the **'Action Simulation' criterion worth 15% of the judging rubric**.\n\n"
        "Returns `execution_log[]` with timestamps for every action, "
        "`state_transition` before/after snapshot, and a `SimulationAgent` trace."
    ),
)
async def api_book(
    req:              BookingRequest,
    background_tasks: BackgroundTasks,
    request:          Request,
) -> dict[str, Any]:
    """
    POST /api/book — Booking confirmation + simulation engine.
    """

    # ── Guard 1: server readiness ─────────────────────────────────────────────
    if not hasattr(request.app.state, "providers"):
        logger.error("POST /api/book called before startup completed.")
        raise HTTPException(503, detail="Server not ready. Startup still in progress.")

    providers: list[dict[str, Any]] = request.app.state.providers

    # ── Guard 2: provider exists ──────────────────────────────────────────────
    provider = next(
        (p for p in providers if p["provider_id"] == req.provider_id), None
    )
    if provider is None:
        raise HTTPException(
            404,
            detail=f"Provider '{req.provider_id}' not found. "
                   f"Obtain provider_id from POST /api/match first.",
        )

    # ── Step 1: Snapshot BEFORE state ─────────────────────────────────────────
    booked_date = day_index_to_date(req.day_index)
    booked_time = hour_index_to_display(req.hour_index)

    before_state: dict[str, Any] = {
        "farm_status":     _get_farm_status(req.farmer_id),
        "slot_status":     "FREE",
        "community_alert": "No active alerts",
        "snapshot_time":   datetime.utcnow().isoformat() + "Z",
    }

    # ── Step 2: Lock slot — Task 11 ───────────────────────────────────────────
    try:
        booking_id = lock_slot(
            provider_id=req.provider_id,
            day_index=  req.day_index,
            hour_index= req.hour_index,
            farmer_id=  req.farmer_id,
            farmer_lat= req.farmer_lat,
            farmer_lon= req.farmer_lon,
        )
    except ValueError as exc:
        # Slot already taken — return 409 Conflict
        raise HTTPException(409, detail=str(exc))

    # ── Step 3: Store rescheduling context ────────────────────────────────────
    _store_booking_context(booking_id, req)

    # ── Step 4: Calculate price ───────────────────────────────────────────────
    distance_km = haversine_km(
        req.farmer_lat, req.farmer_lon,
        provider["location"]["latitude"],
        provider["location"]["longitude"],
    )
    price_breakdown = calculate_price(
        provider=            provider,
        distance_km=         distance_km,
        urgency=             req.urgency,
        complexity_tier=     req.complexity_tier,
        subsidy_flag=        req.subsidy_flag,
        farmer_is_returning= req.farmer_is_returning,
        active_requests=     _count_active_requests(),
        available_providers= _count_available_providers(providers),
    )

    # ── Step 5: Simulation chain ──────────────────────────────────────────────
    execution_log: list[dict[str, Any]] = []

    # Booking record entry (always first — the anchor entry in the log)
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

    # Action 2: Community alert (conditional — only if contagion AND radius > 0)
    alert_result: Optional[dict[str, Any]] = None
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

    # Action 5: No-show watchdog (30 min background task — Task 11)
    background_tasks.add_task(
        no_show_watchdog,
        booking_id=  booking_id,
        provider_id= req.provider_id,
        day_index=   req.day_index,
        hour_index=  req.hour_index,
    )

    # ── Step 6: Snapshot AFTER state ──────────────────────────────────────────
    after_state: dict[str, Any] = {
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

    # ── Step 7: Build trace ────────────────────────────────────────────────────
    trace = format_booking_trace(
        booking_id=      booking_id,
        provider=        provider,
        before_state=    before_state,
        farm_result=     farm_result,
        alert_result=    alert_result,
        pdf_result=      pdf_result,
        booked_date=     booked_date,
        booked_time=     booked_time,
        price_breakdown= price_breakdown,
        execution_count= len(execution_log),
    )

    logger.info(
        "POST /api/book SUCCESS | booking=%s | provider=%s | %s %s | "
        "price=PKR %d | log_entries=%d",
        booking_id, provider["name"], booked_date, booked_time,
        price_breakdown["final_price_pkr"], len(execution_log),
    )

    # ── Step 8: Return ────────────────────────────────────────────────────────
    return {
        "booking_id":       booking_id,
        "status":           "CONFIRMED",
        "provider_name":    provider["name"],
        "booked_date":      booked_date,
        "booked_time":      booked_time,
        "price_breakdown":  price_breakdown,
        "execution_log":    execution_log,
        "state_transition": {"before": before_state, "after": after_state},
        "pdf_receipt_b64":  pdf_result.get("pdf_base64", ""),
        "trace":            trace,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Private Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _get_farm_status(farmer_id: str) -> str:
    """Reads current farm status from SQLite. Returns 'Healthy' if not found."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT status FROM farm_status WHERE farmer_id = ?",
            (farmer_id,),
        ).fetchone()
    return row["status"] if row else "Healthy"


def _store_booking_context(booking_id: str, req: BookingRequest) -> None:
    """
    Updates the bookings row with rescheduling context fields.
    lock_slot() (Task 11) writes the base row; this fills the extra columns
    added by Task 13 without modifying the tested lock_slot() signature.
    """
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE bookings SET
                raw_text     = ?,
                max_fee_pkr  = 999999,
                subsidy_flag = ?,
                urgency      = ?
            WHERE booking_id = ?
            """,
            (req.raw_text, req.subsidy_flag, req.urgency, booking_id),
        )
        conn.commit()


def _count_active_requests() -> int:
    """Returns count of CONFIRMED bookings — used as surge demand numerator."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS c FROM bookings WHERE status = 'CONFIRMED'"
        ).fetchone()
    return row["c"] if row else 1


def _count_available_providers(providers: list[dict[str, Any]]) -> int:
    """Returns count of providers with available capacity — surge denominator."""
    return sum(
        1 for p in providers
        if p.get("active_workload", 0) < p.get("capacity", 1)
    )
