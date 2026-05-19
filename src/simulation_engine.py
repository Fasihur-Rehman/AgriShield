"""
Task 13 — Simulation Engine
AgriShield | feature/ahmad-ai branch

Pure Python functions for the 5-action simulation chain in POST /api/book.
No FastAPI dependencies — all functions are synchronous and testable independently.

Actions (15% judging rubric):
  1. simulate_sms_to_doctor()        — mock WhatsApp dispatch to provider
  2. simulate_community_alert()       — geofenced contagion warning broadcast
  3. simulate_farm_state_transition() — state machine + SQLite upsert
  4. generate_pdf_receipt()           — base64 PDF (reportlab) or text fallback
  5. no_show_watchdog()               — scheduled via BackgroundTasks (Task 11)

Supporting:
  calculate_price()      — itemized PKR breakdown with surge + subsidy
  auto_reschedule()      — async re-match + re-book on cancellation/no-show
  format_booking_trace() — Antigravity trace entry (SimulationAgent)
"""

from __future__ import annotations

import base64
import logging
import uuid
from datetime import datetime
from typing import Any, Optional

from geo_utils import haversine_km
from database import get_connection
from pricing_engine import detect_current_season

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────────────

SEASON_MULTIPLIERS: dict[str, float] = {
    "kharif_harvest": 1.4,
    "rabi_sowing":    1.25,
    "off_season":     0.85,
}
COMPLEXITY_PREMIUM: dict[str, int] = {
    "basic": 0, "intermediate": 300, "complex": 700,
}
KM_RATE:          int = 15
LOYALTY_DISCOUNT: int = 200


# ─────────────────────────────────────────────────────────────────────────────
# 1. Price Calculator
# ─────────────────────────────────────────────────────────────────────────────

def calculate_price(
    provider:            dict[str, Any],
    distance_km:         float,
    urgency:             str,
    complexity_tier:     str,
    subsidy_flag:        str,
    farmer_is_returning: bool,
    active_requests:     int,
    available_providers: int,
    current_season:      Optional[str] = None,
) -> dict[str, Any]:
    """
    Calculates final consultation price with surcharges and deductions.
    All PKR values returned as int — Dart parser crashes on floats.
    """
    if current_season is None:
        current_season = detect_current_season()

    base_fare        = int(provider.get("standard_fee", 0))
    travel_allowance = int(round(distance_km * KM_RATE))
    complexity_prem  = COMPLEXITY_PREMIUM.get(complexity_tier, 0)

    demand_ratio   = active_requests / max(available_providers, 1)
    surge_raw      = min(max(demand_ratio, 1.0), 3.0)
    season_mult    = SEASON_MULTIPLIERS.get(current_season, 1.0)
    urgency_score  = {"urgent": 3, "next_day": 2, "flexible": 1}.get(urgency, 2)
    urgency_factor = 1.0 + (urgency_score - 1) * 0.1
    surge_factor   = round(surge_raw * season_mult * urgency_factor, 3)

    subtotal     = int(round((base_fare + travel_allowance + complexity_prem) * surge_factor))
    loyalty_disc = LOYALTY_DISCOUNT if farmer_is_returning else 0
    safety_net   = (
        subtotal if subsidy_flag == "FULL_SUBSIDY"
        else int(subtotal * 0.5) if subsidy_flag == "PARTIAL_SUBSIDY"
        else 0
    )
    final_price = max(0, subtotal - loyalty_disc - safety_net)

    return {
        "base_fare_pkr":          base_fare,
        "travel_allowance_pkr":   travel_allowance,
        "complexity_premium_pkr": complexity_prem,
        "surge_multiplier":       surge_factor,
        "loyalty_discount_pkr":   loyalty_disc,
        "safety_net_subsidy_pkr": safety_net,
        "final_price_pkr":        final_price,
        "currency":               "PKR",
        "subsidy_applied":        subsidy_flag,
        "receipt_display": {
            "Base Fare":          f"PKR {base_fare:,}",
            "Travel Allowance":   f"PKR {travel_allowance:,}",
            "Severity Surcharge": f"PKR {complexity_prem:,}",
            "Surge":              f"x{surge_factor}",
            "Loyalty Discount":   f"-PKR {loyalty_disc:,}" if loyalty_disc else "---",
            "Safety Net Subsidy": f"-PKR {safety_net:,}" if safety_net else "---",
            "TOTAL":              f"PKR {final_price:,}",
        },
    }


# ─────────────────────────────────────────────────────────────────────────────
# Action 1 — SMS to Doctor
# ─────────────────────────────────────────────────────────────────────────────

def simulate_sms_to_doctor(
    provider:     dict[str, Any],
    farmer_lat:   float,
    farmer_lon:   float,
    disease_name: str,
    booked_date:  str,
    booked_time:  str,
    booking_id:   str,
) -> dict[str, Any]:
    """
    Simulates a WhatsApp/SMS to the booked provider.
    In production: Twilio or WhatsApp Business API.
    """
    maps_link    = f"https://maps.google.com/?q={farmer_lat:.6f},{farmer_lon:.6f}"
    message_body = (
        f"AgriShield Booking Alert\n"
        f"Booking ID: {booking_id}\n"
        f"Patient: Farmer ({farmer_lat:.4f}, {farmer_lon:.4f})\n"
        f"Issue: {disease_name}\n"
        f"Appointment: {booked_date} at {booked_time}\n"
        f"Location: {maps_link}\n"
        f"Please confirm attendance."
    )
    short_ref = booking_id.replace("-", "")[-6:].lower()
    logger.info("SMS simulated -> %s | %s", provider["name"], booking_id)
    return {
        "action":          "POST /api/sms/doctor",
        "status":          "SENT",
        "recipient":       provider["name"],
        "channel":         "whatsapp_simulation",
        "message_id":      f"mock-wa-{short_ref}",
        "message_preview": message_body[:120] + "...",
        "timestamp":       datetime.utcnow().isoformat() + "Z",
    }


# ─────────────────────────────────────────────────────────────────────────────
# Action 2 — Community Alert (conditional)
# ─────────────────────────────────────────────────────────────────────────────

def simulate_community_alert(
    farmer_lat:          float,
    farmer_lon:          float,
    disease_name:        str,
    contagion_radius_km: float,
    providers:           list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Geofenced warning broadcast to farms within contagion_radius_km.
    Uses providers list as farm proxies (same GPS footprint in mock data).
    """
    nearby_ids: list[str] = []
    for p in providers:
        loc = p.get("location", {})
        dist = haversine_km(farmer_lat, farmer_lon,
                            loc.get("latitude", 0.0),
                            loc.get("longitude", 0.0))
        if dist <= contagion_radius_km:
            nearby_ids.append(p["provider_id"])

    alert_urdu = (
        f"خبردار: آپ کے {contagion_radius_km}کلومیٹر کے قریب "
        f"{disease_name} کا پھیلاؤ ہوا ہے۔ فوری اپنی فصل کا معائنہ کریں۔"
    )
    logger.info("Community alert | %s | radius=%.1fkm | farms=%d",
                disease_name, contagion_radius_km, len(nearby_ids))
    return {
        "action":       "POST /api/alerts/community",
        "status":       "SENT",
        "alerts_sent":  len(nearby_ids),
        "target_ids":   nearby_ids[:10],
        "radius_km":    contagion_radius_km,
        "disease":      disease_name,
        "message_urdu": alert_urdu,
        "timestamp":    datetime.utcnow().isoformat() + "Z",
    }


# ─────────────────────────────────────────────────────────────────────────────
# Action 3 — Farm State Transition
# ─────────────────────────────────────────────────────────────────────────────

def simulate_farm_state_transition(
    farmer_id:     str,
    current_state: str = "Healthy",
) -> dict[str, Any]:
    """
    Booking always transitions farm to 'Treatment Assigned'.
    Persists via SQLite upsert on farm_status table (created by Task 13 init_db).
    """
    new_state = "Treatment Assigned"
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO farm_status (farmer_id, status, updated_at)
            VALUES (?, ?, datetime('now'))
            ON CONFLICT(farmer_id) DO UPDATE SET
                status = excluded.status, updated_at = excluded.updated_at
            """,
            (farmer_id, new_state),
        )
        conn.commit()
    logger.info("Farm state | %s | %s -> %s", farmer_id, current_state, new_state)
    return {
        "action":    "PUT /api/farm/status",
        "status":    "SUCCESS",
        "farmer_id": farmer_id,
        "before":    current_state,
        "after":     new_state,
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }


# ─────────────────────────────────────────────────────────────────────────────
# Action 4 — PDF Receipt Generation
# ─────────────────────────────────────────────────────────────────────────────

def generate_pdf_receipt(
    booking_id:      str,
    provider:        dict[str, Any],
    farmer_id:       str,
    booked_date:     str,
    booked_time:     str,
    price_breakdown: dict[str, Any],
    disease_name:    str,
) -> dict[str, Any]:
    """
    Returns base64-encoded PDF (reportlab) or plain text if not installed.
    Haseeb: decode pdf_base64 bytes and save as .pdf or open in WebView.
    """
    try:
        from reportlab.lib.pagesizes import A4           # type: ignore[import]
        from reportlab.pdfgen import canvas as rl_canvas  # type: ignore[import]
        import io

        buf = io.BytesIO()
        c   = rl_canvas.Canvas(buf, pagesize=A4)
        W, H = A4

        c.setFont("Helvetica-Bold", 18)
        c.drawString(50, H - 60, "AgriShield Booking Receipt")
        c.setFont("Helvetica", 11)
        c.drawString(50, H - 85,  f"Booking ID:   {booking_id}")
        c.drawString(50, H - 103, f"Generated:    {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
        c.drawString(50, H - 121, f"Farmer ID:    {farmer_id}")

        c.setFont("Helvetica-Bold", 13)
        c.drawString(50, H - 155, "Provider")
        c.setFont("Helvetica", 11)
        c.drawString(50, H - 175, f"Name:         {provider['name']}")
        c.drawString(50, H - 193, f"Appointment:  {booked_date} at {booked_time}")
        c.drawString(50, H - 211, f"Condition:    {disease_name}")

        c.setFont("Helvetica-Bold", 13)
        c.drawString(50, H - 245, "Price Breakdown")
        c.setFont("Helvetica", 11)
        y = H - 267
        for label, amount in price_breakdown.get("receipt_display", {}).items():
            if label == "TOTAL":
                c.setFont("Helvetica-Bold", 12)
            c.drawString(60,  y, str(label))
            c.drawString(280, y, str(amount))
            y -= 18

        c.setFont("Helvetica", 9)
        c.drawString(50, 40, "AgriShield - Connecting Farmers with Crop Doctors across Pakistan")
        c.save()

        pdf_bytes = buf.getvalue()
        pdf_b64   = base64.b64encode(pdf_bytes).decode("utf-8")
        file_kb   = round(len(pdf_bytes) / 1024, 1)
        logger.info("PDF receipt (reportlab) | %s | %.1fKB", booking_id, file_kb)
        return {
            "action":       "GENERATE /api/receipt/pdf",
            "status":       "SUCCESS",
            "pdf_base64":   pdf_b64,
            "file_size_kb": file_kb,
            "timestamp":    datetime.utcnow().isoformat() + "Z",
        }

    except ImportError:
        lines  = [
            "AGRISHIELD BOOKING RECEIPT", "=" * 44,
            f"Booking ID:   {booking_id}",
            f"Provider:     {provider['name']}",
            f"Appointment:  {booked_date} at {booked_time}",
            f"Condition:    {disease_name}",
            f"Farmer ID:    {farmer_id}", "=" * 44,
        ]
        for label, amount in price_breakdown.get("receipt_display", {}).items():
            lines.append(f"{label:<25} {amount}")
        text  = "\n".join(lines)
        b64   = base64.b64encode(text.encode("utf-8")).decode("utf-8")
        file_kb = round(len(text) / 1024, 1)
        logger.info("PDF receipt (text fallback) | %s | %.1fKB", booking_id, file_kb)
        return {
            "action":       "GENERATE /api/receipt/pdf",
            "status":       "SUCCESS (text fallback)",
            "pdf_base64":   b64,
            "file_size_kb": file_kb,
            "timestamp":    datetime.utcnow().isoformat() + "Z",
        }


# ─────────────────────────────────────────────────────────────────────────────
# ─────────────────────────────────────────────────────────────────────────────
# Auto-Reschedule (cancellation / no-show cascade)
# ─────────────────────────────────────────────────────────────────────────────

def simulate_sms_to_farmer(
    farmer_id:    str,
    new_provider: dict[str, Any],
    booked_date:  str,
    booked_time:  str,
) -> dict[str, Any]:
    """
    Simulates an SMS to the farmer notifying them of a cancellation and auto-reschedule.
    """
    provider_name = new_provider.get("name", "Unknown Provider")
    message_urdu = (
        f"معذرت، آپ کے پچھلے ڈاکٹر نے بکنگ منسوخ کر دی ہے۔ "
        f"ہم نے آپ کو ایک نئے ڈاکٹر ({provider_name}) کے ساتھ "
        f"{booked_date} کو {booked_time} بجے دوبارہ بک کر دیا ہے۔"
    )
    logger.info("SMS to farmer simulated | %s | %s", farmer_id, provider_name)
    return {
        "action":          "POST /api/sms/farmer",
        "status":          "SENT",
        "recipient_id":    farmer_id,
        "channel":         "whatsapp_simulation",
        "message_preview": message_urdu,
        "timestamp":       datetime.utcnow().isoformat() + "Z",
    }


async def auto_reschedule(
    original_request:      dict[str, Any],
    cancelled_provider_id: str,
    app_state:             Any,
) -> Optional[tuple[str, dict[str, Any]]]:
    """
    Re-matches and re-books after a cancellation or no-show.
    Late-imports matching_engine and scheduling_matrix to avoid circular imports.
    Returns (new_booking_id, farmer_sms_result) or None if no providers available.
    """
    from matching_engine import match_provider
    from scheduling_matrix import find_next_slot, lock_slot

    pool = [p for p in app_state.providers
            if p["provider_id"] != cancelled_provider_id]

    constraints: dict[str, Any] = {
        "allowed_provider_types": original_request.get(
            "allowed_provider_types",
            ["commercial", "ngo", "philanthropist", "government"],
        ),
        "max_fee_pkr":    original_request.get("max_fee_pkr",  999_999),
        "subsidy_flag":   original_request.get("subsidy_flag", "NONE"),
        "fallback_route": "remote_agronomist_core",
    }

    new_match = await match_provider(
        farmer_lat=         original_request["farmer_lat"],
        farmer_lon=         original_request["farmer_lon"],
        farmer_raw_text=    original_request.get("raw_text", "crop issue"),
        search_constraints= constraints,
        providers=          pool,
        top_n=              1,
    )

    if new_match["status"] == "FALLBACK" or not new_match.get("top_providers"):
        logger.warning("Auto-reschedule failed — no providers after excluding %s.",
                       cancelled_provider_id)
        return None

    new_pid = new_match["top_providers"][0]["provider_id"]
    slot    = find_next_slot(
        provider_id=new_pid,
        urgency=    original_request.get("urgency", "next_day"),
        farmer_lat= original_request["farmer_lat"],
        farmer_lon= original_request["farmer_lon"],
    )
    if slot is None:
        return None

    day_idx, hour_idx, date_str, time_str = slot
    new_booking_id = lock_slot(
        provider_id=new_pid,
        day_index=  day_idx,
        hour_index= hour_idx,
        farmer_id=  original_request["farmer_id"],
        farmer_lat= original_request["farmer_lat"],
        farmer_lon= original_request["farmer_lon"],
    )

    new_provider = next((p for p in pool if p["provider_id"] == new_pid), {})
    simulate_sms_to_doctor(
        provider=     new_provider,
        farmer_lat=   original_request["farmer_lat"],
        farmer_lon=   original_request["farmer_lon"],
        disease_name= original_request.get("disease_name", "Crop Disease"),
        booked_date=  date_str,
        booked_time=  time_str,
        booking_id=   new_booking_id,
    )

    farmer_sms = simulate_sms_to_farmer(
        farmer_id=    original_request["farmer_id"],
        new_provider= new_provider,
        booked_date=  date_str,
        booked_time=  time_str,
    )

    logger.info("Auto-rescheduled: old=%s new=%s booking=%s",
                cancelled_provider_id, new_pid, new_booking_id)
    return new_booking_id, farmer_sms


# ─────────────────────────────────────────────────────────────────────────────
# Trace Formatter
# ─────────────────────────────────────────────────────────────────────────────

def format_booking_trace(
    booking_id:      str,
    provider:        dict[str, Any],
    before_state:    dict[str, Any],
    farm_result:     dict[str, Any],
    alert_result:    Optional[dict[str, Any]],
    pdf_result:      dict[str, Any],
    booked_date:     str,
    booked_time:     str,
    price_breakdown: dict[str, Any],
    execution_count: int,
) -> dict[str, Any]:
    """
    Builds the SimulationAgent trace entry.
    Faseeh maps type='OutcomeEvaluation' to the green outcome card.
    """
    alert_note = (
        f"{alert_result['alerts_sent']} community alerts within "
        f"{alert_result.get('radius_km', 0)}km. "
        if alert_result else ""
    )
    content = (
        f"All {execution_count} simulation actions executed. "
        f"Booking {booking_id} confirmed for {provider['name']} "
        f"on {booked_date} at {booked_time}. "
        f"SMS dispatched. {alert_note}"
        f"Farm: {before_state['farm_status']} -> {farm_result['after']}. "
        f"PDF receipt {pdf_result.get('file_size_kb', 0)}KB."
    )
    return {
        "agent":   "SimulationAgent",
        "module":  "BookingAndSimulationEngine",
        "type":    "OutcomeEvaluation",
        "content": content,
        "metadata": {
            "booking_id":       booking_id,
            "actions_executed": execution_count,
            "final_price_pkr":  price_breakdown["final_price_pkr"],
            "subsidy_applied":  price_breakdown["subsidy_applied"],
        },
    }
