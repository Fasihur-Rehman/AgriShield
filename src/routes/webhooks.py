"""
Task 16 — Cancellation Webhook & Auto-rescheduling
AgriShield | feature/ahmad-ai branch
"""

from typing import Any
import logging
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from database import get_connection
from scheduling_matrix import restore_slot
from simulation_engine import auto_reschedule

logger = logging.getLogger(__name__)
router = APIRouter(tags=["webhooks"])

class CancellationRequest(BaseModel):
    booking_id: str = Field(..., description="ID of the booking to cancel")
    reason: str = Field(default="Provider unavailable", description="Reason for cancellation")

@router.post("/api/webhooks/cancellation", summary="Cancel booking and auto-reschedule")
async def cancel_booking(req: CancellationRequest, request: Request) -> dict[str, Any]:
    booking_id = req.booking_id
    
    # 1. Fetch booking
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM bookings WHERE booking_id = ?",
            (booking_id,)
        ).fetchone()

    if not row:
        raise HTTPException(404, detail=f"Booking {booking_id} not found.")

    if row["status"] != "CONFIRMED":
        raise HTTPException(400, detail=f"Booking {booking_id} is already {row['status']}.")

    provider_id = row["provider_id"]
    day_index = row["booking_day"]
    hour_index = row["booking_hour"]
    farmer_lat = row["farmer_lat"]
    farmer_lon = row["farmer_lon"]
    farmer_id = row["farmer_id"]
    raw_text = row["raw_text"]
    subsidy_flag = row["subsidy_flag"]
    urgency = row["urgency"]

    # 2. Restore the slot (this also sets DB status to CANCELLED)
    try:
        restore_slot(provider_id, day_index, hour_index)
    except ValueError as e:
        logger.error("Error restoring slot: %s", e)

    # 3. Penalize provider reliability score
    providers = getattr(request.app.state, "providers", [])
    provider = next((p for p in providers if p["provider_id"] == provider_id), None)
    if provider:
        old_score = provider.get("reliability_score", 1.0)
        provider["reliability_score"] = max(0.0, round(old_score - 0.05, 2))
        logger.info(
            "Provider %s penalized. Reliability: %s -> %s", 
            provider_id, old_score, provider["reliability_score"]
        )

    # 4. Auto-Reschedule
    original_request = {
        "farmer_lat": farmer_lat,
        "farmer_lon": farmer_lon,
        "raw_text": raw_text,
        "subsidy_flag": subsidy_flag,
        "urgency": urgency,
        "farmer_id": farmer_id,
        "disease_name": "Crop Disease"  # Fallback as it is not saved in DB
    }

    reschedule_result = await auto_reschedule(original_request, provider_id, request.app.state)
    
    if reschedule_result:
        new_booking_id, farmer_sms = reschedule_result
        return {
            "status": "RESCHEDULED",
            "message": f"Booking {booking_id} cancelled. Auto-rescheduled successfully.",
            "penalty_applied": -0.05,
            "new_provider_reliability": provider["reliability_score"] if provider else None,
            "new_booking_id": new_booking_id,
            "farmer_sms_notification": farmer_sms
        }
    else:
        return {
            "status": "CANCELLED_NO_RESCHEDULE",
            "message": f"Booking {booking_id} cancelled. Could not find an alternative provider.",
            "penalty_applied": -0.05,
            "new_provider_reliability": provider["reliability_score"] if provider else None,
            "new_booking_id": None,
            "farmer_sms_notification": None
        }
