"""
Task 14 Sub-Task B — En-Route GPS Timer Endpoint
AgriShield | feature/ahmad-ai branch

GET /api/enroute/{booking_id}
Returns current simulated GPS position of provider en-route to farmer.
Faseeh's Flutter map widget polls this every 3 seconds.

Algorithm: linear lat/lon interpolation based on elapsed time since
booking confirmation, assuming 35km/h average speed.
"""

from __future__ import annotations

import logging
from datetime import datetime
from math import ceil
from typing import Optional

from fastapi import APIRouter, HTTPException, Request

from geo_utils import haversine_km
from database import get_connection

logger = logging.getLogger(__name__)
router = APIRouter(tags=["enroute"])

AVG_SPEED_KMH     = 35.0
POLL_INTERVAL_SEC = 3     # Faseeh polls every 3 seconds
ROAD_FACTOR       = 1.3   # conservative Pakistan roads


def _get_booking_with_provider(booking_id: str, providers: list[dict]) -> Optional[dict]:
    """
    Fetches booking from SQLite and enriches with provider location from providers list.
    Returns None if booking not found.
    """
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM bookings WHERE booking_id = ?",
            (booking_id,)
        ).fetchone()

    if not row:
        return None

    booking = dict(row)
    provider = next(
        (p for p in providers if p["provider_id"] == booking["provider_id"]),
        None
    )
    if not provider:
        return None

    booking["provider_lat"] = provider["location"]["latitude"]
    booking["provider_lon"] = provider["location"]["longitude"]
    booking["provider_name"] = provider["name"]
    return booking


def _compute_enroute_position(
    provider_lat: float,
    provider_lon: float,
    farmer_lat:   float,
    farmer_lon:   float,
    created_at:   str,
) -> dict:
    """
    Computes the provider's current simulated GPS position based on
    elapsed time since booking confirmation.

    Args:
        provider_lat/lon: Provider's starting location.
        farmer_lat/lon:   Farmer's destination location.
        created_at:       ISO timestamp of booking confirmation (from SQLite).

    Returns:
        {
          "current_lat":    float,
          "current_lon":    float,
          "eta_seconds":    int,
          "progress_pct":   float,   # 0.0 – 100.0
          "distance_km":    float,
          "status":         "EN_ROUTE" | "ARRIVED",
          "provider_name":  str,
        }
    """
    # Distance and total travel time
    distance_km   = haversine_km(provider_lat, provider_lon, farmer_lat, farmer_lon)
    travel_min    = (distance_km / AVG_SPEED_KMH) * 60.0 * ROAD_FACTOR
    total_sec     = travel_min * 60.0

    # Elapsed time since booking was created
    created_dt    = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    now_dt        = datetime.utcnow().replace(tzinfo=created_dt.tzinfo)
    elapsed_sec   = max(0.0, (now_dt - created_dt).total_seconds())

    # Progress along the route (clamped to [0, 1])
    progress      = min(elapsed_sec / max(total_sec, 1.0), 1.0)

    # Interpolated position
    current_lat   = provider_lat + progress * (farmer_lat - provider_lat)
    current_lon   = provider_lon + progress * (farmer_lon - provider_lon)

    # ETA
    eta_seconds   = max(0, int(total_sec - elapsed_sec))

    status = "ARRIVED" if progress >= 1.0 else "EN_ROUTE"

    return {
        "current_lat":  round(current_lat, 6),
        "current_lon":  round(current_lon, 6),
        "eta_seconds":  eta_seconds,
        "eta_display":  _format_eta(eta_seconds),
        "progress_pct": round(progress * 100.0, 1),
        "distance_km":  round(distance_km, 2),
        "status":       status,
    }


def _format_eta(seconds: int) -> str:
    """Converts ETA seconds to human-readable string for Flutter display."""
    if seconds <= 0:
        return "Arriving now"
    if seconds < 60:
        return f"{seconds}s away"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} min away"
    hours = minutes // 60
    mins  = minutes % 60
    return f"{hours}h {mins}m away"


@router.get(
    "/api/enroute/{booking_id}",
    summary="Get simulated en-route GPS position for a confirmed booking",
    description=(
        "Returns the provider's current simulated GPS coordinates en-route "
        "to the farmer's location. Uses linear interpolation based on elapsed "
        "time since booking confirmation. Faseeh's Flutter map polls this "
        "every 3 seconds to animate the provider pin."
    ),
)
async def api_enroute(booking_id: str, request: Request) -> dict:
    """
    GET /api/enroute/{booking_id}

    Response:
    {
      "booking_id":    str,
      "provider_name": str,
      "current_lat":   float,
      "current_lon":   float,
      "farmer_lat":    float,
      "farmer_lon":    float,
      "eta_seconds":   int,
      "eta_display":   str,     e.g. "12 min away"
      "progress_pct":  float,   e.g. 34.5  (0–100)
      "distance_km":   float,
      "status":        "EN_ROUTE" | "ARRIVED",
      "poll_interval_sec": 3
    }
    """
    if not hasattr(request.app.state, "providers"):
        raise HTTPException(503, detail="Server not ready.")

    booking = _get_booking_with_provider(booking_id, request.app.state.providers)
    if not booking:
        raise HTTPException(
            404,
            detail=f"Booking '{booking_id}' not found or provider not in registry."
        )

    if booking["status"] not in ("CONFIRMED", "COMPLETED"):
        raise HTTPException(
            400,
            detail=f"Booking status is '{booking['status']}' — no en-route data available."
        )

    position = _compute_enroute_position(
        provider_lat=booking["provider_lat"],
        provider_lon=booking["provider_lon"],
        farmer_lat=  booking["farmer_lat"],
        farmer_lon=  booking["farmer_lon"],
        created_at=  booking["created_at"],
    )

    logger.debug(
        f"GET /api/enroute/{booking_id} | "
        f"progress={position['progress_pct']}% | "
        f"eta={position['eta_display']} | "
        f"status={position['status']}"
    )

    return {
        "booking_id":        booking_id,
        "provider_name":     booking["provider_name"],
        "farmer_lat":        booking["farmer_lat"],
        "farmer_lon":        booking["farmer_lon"],
        **position,
        "poll_interval_sec": POLL_INTERVAL_SEC,
    }
