"""
Task 12 — POST /api/match FastAPI Route
AgriShield | feature/ahmad-ai branch

Thin HTTP wrapper around match_provider() (Task 9) and find_next_slot() (Task 11).
Contains NO business logic — all scoring, filtering, embedding, and matching
lives in Task 9. All scheduling lives in Task 11.

Consumed by:
  - Haseeb's Flutter app (direct HTTP POST, JSON response)
  - Samad's ProviderMatchAgent (Antigravity tool call, reads full trace)
  - POST /api/agent/diagnose pipeline (internal forward call)

Schema is FROZEN after Day 2 night sync — do not rename any response fields.
Haseeb's Dart fromJson() and Faseeh's Flutter widgets depend on exact names.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from matching_engine import match_provider, format_match_trace
from scheduling_matrix import find_next_slot
from geo_fallback import geo_fallback

logger = logging.getLogger(__name__)

router = APIRouter(tags=["matching"])

# ─────────────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────────────

VALID_PROVIDER_TYPES: frozenset[str] = frozenset(
    {"commercial", "ngo", "philanthropist", "government"}
)
VALID_URGENCIES: frozenset[str] = frozenset({"urgent", "next_day", "flexible"})
DEFAULT_PROVIDER_TYPES: list[str] = [
    "commercial", "ngo", "philanthropist", "government"
]


# ─────────────────────────────────────────────────────────────────────────────
# Request Schema
# ─────────────────────────────────────────────────────────────────────────────

class MatchRequest(BaseModel):
    """
    Request body for POST /api/match.

    All fields documented in Task 12 spec Section 3.
    Schema is frozen after Day 2 night sync — do not add/rename fields
    without a Haseeb + Faseeh co-sign in team chat.
    """

    farmer_lat: float = Field(
        ...,
        ge=-90.0, le=90.0,
        description="Farmer GPS latitude in decimal degrees.",
        examples=[33.6844],
    )
    farmer_lon: float = Field(
        ...,
        ge=-180.0, le=180.0,
        description="Farmer GPS longitude in decimal degrees.",
        examples=[72.9892],
    )
    raw_text: str = Field(
        ...,
        min_length=3,
        description=(
            "Raw farmer input — Roman Urdu, Urdu script, or English. "
            "Fed directly to the multilingual skill-match embedding (Task 7)."
        ),
        examples=["paton pe peela powder agaya hai, koi sasta doctor batain"],
    )
    max_fee_pkr: int = Field(
        default=999_999,
        ge=0,
        description=(
            "Maximum consultation fee farmer can pay in PKR. "
            "Set to 0 to trigger SafetyNet — routes to philanthropist/NGO only."
        ),
        examples=[0],
    )
    allowed_provider_types: list[str] = Field(
        default=DEFAULT_PROVIDER_TYPES,
        description=(
            "Provider types to include in the matching pool. "
            "Output from SafetyNetAgent. One or more of: "
            "commercial | ngo | philanthropist | government."
        ),
        examples=[["philanthropist", "ngo"]],
    )
    urgency: str = Field(
        default="next_day",
        description=(
            "Scheduling urgency. Controls which day window find_next_slot() "
            "searches first: urgent=today, next_day=tomorrow, flexible=1–4 days."
        ),
        examples=["next_day"],
    )
    farmer_id: str = Field(
        default="guest",
        description="Farmer identifier for booking record tracking (Task 13).",
        examples=["farmer-g13-001"],
    )
    top_n: int = Field(
        default=3,
        ge=1,
        le=5,
        description="Number of top providers to return. Max 5.",
        examples=[3],
    )

    # ── Validators ────────────────────────────────────────────────────────────

    @field_validator("raw_text")
    @classmethod
    def text_not_whitespace(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("raw_text cannot be empty or whitespace only")
        return v.strip()

    @field_validator("urgency")
    @classmethod
    def urgency_valid(cls, v: str) -> str:
        if v not in VALID_URGENCIES:
            raise ValueError(
                f"urgency must be one of {sorted(VALID_URGENCIES)}, got '{v}'"
            )
        return v

    @field_validator("allowed_provider_types")
    @classmethod
    def types_valid(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("allowed_provider_types cannot be empty")
        invalid = set(v) - VALID_PROVIDER_TYPES
        if invalid:
            raise ValueError(
                f"Invalid provider types: {sorted(invalid)}. "
                f"Must be a subset of {sorted(VALID_PROVIDER_TYPES)}."
            )
        return v

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "farmer_lat": 33.6844,
                    "farmer_lon": 72.9892,
                    "raw_text": "paton pe peela powder agaya hai, koi sasta doctor batain",
                    "max_fee_pkr": 0,
                    "allowed_provider_types": ["philanthropist", "ngo"],
                    "urgency": "next_day",
                    "farmer_id": "farmer-g13-001",
                }
            ]
        }
    }


# ─────────────────────────────────────────────────────────────────────────────
# Route Handler
# ─────────────────────────────────────────────────────────────────────────────

@router.post(
    "/api/match",
    summary="Match farmer request to best available crop doctor",
    description=(
        "Runs the 6-component weighted matching algorithm (Task 9) against all "
        "registered providers, applies SafetyNet budget/type filtering, generates "
        "Urdu reasoning for the top match via Gemini, populates next available "
        "scheduling slots (Task 11), and returns the top-N ranked providers with "
        "full score breakdowns and an Antigravity agent trace.\n\n"
        "**No providers found** returns HTTP 200 with `status: FALLBACK` — "
        "not a 404. Haseeb must check `response.status`, not HTTP status code."
    ),
    response_description=(
        "Top N matched providers with scores, Urdu reasoning, scheduling slots, "
        "and Antigravity pipeline trace."
    ),
)
async def api_match(req: MatchRequest, request: Request) -> dict[str, Any]:
    """
    POST /api/match — Core provider matching endpoint.

    Processing pipeline:
      1. Guard: verify server is ready (providers loaded by startup event)
      2. Build search_constraints from request fields (SafetyNet contract)
      3. Call match_provider() — Task 9 scoring engine (~50ms)
      4. Refresh next_available_slot using req.urgency — Task 11
         (match_provider uses "next_day" default; we override with actual urgency)
      5. Attach formatted Antigravity trace for Faseeh's Agent's Mind drawer
      6. Return structured response

    HTTP error codes:
      500 — Server startup not yet complete
      422 — Pydantic validation failure (missing fields, invalid values)
      200 — Always returned for match results, even if status=FALLBACK
    """

    # ── Step 1: Server readiness guard ────────────────────────────────────────
    if not hasattr(request.app.state, "providers"):
        logger.error(
            "POST /api/match called before startup completed. "
            "providers not yet in app.state."
        )
        raise HTTPException(
            status_code=500,
            detail="Server not ready. Startup still in progress. Try again in a moment.",
        )

    providers: list[dict[str, Any]] = request.app.state.providers

    # ── Step 2: Build search_constraints ──────────────────────────────────────
    #    This is the dict SafetyNetAgent would produce in the agentic pipeline.
    #    When POST /api/match is called directly (not via agent), we build it here.
    search_constraints: dict[str, Any] = {
        "allowed_provider_types": req.allowed_provider_types,
        "max_fee_pkr":            req.max_fee_pkr,
        "subsidy_flag":           "FULL_SUBSIDY" if req.max_fee_pkr == 0 else "NONE",
        "fallback_route":         "remote_agronomist_core",
    }

    logger.info(
        "POST /api/match | farmer=(%.4f, %.4f) | text='%s...' | "
        "max_fee=%d | urgency=%s | types=%s | top_n=%d",
        req.farmer_lat, req.farmer_lon,
        req.raw_text[:40],
        req.max_fee_pkr,
        req.urgency,
        req.allowed_provider_types,
        req.top_n,
    )

    # ── Step 2.5: Validate and resolve farmer coordinates (Task 14 Fallback) ──
    resolved_lat, resolved_lon, used_fallback = geo_fallback.resolve(
        lat=req.farmer_lat,
        lon=req.farmer_lon,
        hint=req.raw_text,
    )
    if used_fallback:
        logger.warning(
            f"Farmer coordinates ({req.farmer_lat}, {req.farmer_lon}) "
            f"invalid — resolved to fallback ({resolved_lat}, {resolved_lon})"
        )

    # ── Step 3: Run matching engine — Task 9 ──────────────────────────────────
    match_result: dict[str, Any] = await match_provider(
        farmer_lat=         resolved_lat,
        farmer_lon=         resolved_lon,
        farmer_raw_text=    req.raw_text,
        search_constraints= search_constraints,
        providers=          providers,
        top_n=              req.top_n,
    )

    # ── Step 4: Refresh next_available_slot with actual urgency — Task 11 ──────
    #    match_provider() internally calls find_next_slot("next_day", ...) as default.
    #    The request may specify "urgent" or "flexible" — recalculate so the slot
    #    displayed to the farmer matches their urgency level.
    for provider_result in match_result.get("top_providers", []):
        pid = provider_result.get("provider_id", "")
        try:
            slot = find_next_slot(
                provider_id=pid,
                urgency=    req.urgency,
                farmer_lat= resolved_lat,
                farmer_lon= resolved_lon,
            )
            provider_result["next_available_slot"] = slot[3] if slot else None  # "11:00 AM"
            provider_result["next_available_date"] = slot[2] if slot else None  # "2026-05-19"
        except (RuntimeError, ValueError):
            # Matrix not initialised (edge case) — leave field as-is from Task 9
            logger.warning(
                "find_next_slot failed for provider %s — leaving slot from Task 9 result.",
                pid
            )

    # ── Step 5: Attach formatted Antigravity trace ────────────────────────────
    match_result["trace"] = format_match_trace(match_result)
    match_result["geo_fallback_used"] = used_fallback

    logger.info(
        "POST /api/match | status=%s | pool=%d | top=%s",
        match_result.get("status"),
        match_result.get("pool_size", 0),
        match_result["top_providers"][0]["name"]
        if match_result.get("top_providers") else "None",
    )

    # ── Step 6: Return ────────────────────────────────────────────────────────
    return match_result
