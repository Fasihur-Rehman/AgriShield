"""
src/main.py
===========
AgriShield FastAPI application entry point.

Endpoints live on this file:
  GET  /                       → health check
  GET  /api/providers          → list providers (filterable by radius + type)
  GET  /api/knowledge-base     → list all disease records

Ahmad's domain — feature/ahmad-ai branch.
"""



import sys
from pathlib import Path

# Ensure src/ is importable when uvicorn loads this as 'src.main'
_SRC_DIR = Path(__file__).parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field

from repositories import KnowledgeBaseRepository, ProviderRepository
from embeddings.skill_matcher import get_model, precompute_provider_embeddings
from matching_engine import format_match_trace, match_provider
from pricing_engine import calculate_dynamic_pricing, detect_current_season
from scoring_utils import compute_all_bayesian_ratings

# ---------------------------------------------------------------------------
# Data paths
# ---------------------------------------------------------------------------
_BASE = Path(__file__).parent.parent / "data"

# ---------------------------------------------------------------------------
# Startup validation: load & cache both JSON files.
# Any schema violation raises RuntimeError here → server refuses to boot.
# ---------------------------------------------------------------------------
try:
    _provider_repo = ProviderRepository(_BASE / "providers.json")
    _kb_repo = KnowledgeBaseRepository(_BASE / "knowledge_base.json")
except RuntimeError as exc:
    raise SystemExit(f"\n[BOOT ERROR] {exc}\n") from exc

# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------
app = FastAPI(
    title="AgriShield FastAPI Backend",
    description=(
        "Backend service for the AgriShield multi-agent AI orchestrator. "
        "Provides provider matching, disease diagnosis support, and simulation APIs."
    ),
    version="1.0.0",
)


# ---------------------------------------------------------------------------
# Startup Event — Task 7: pre-compute skill embeddings for all providers
# ---------------------------------------------------------------------------

@app.on_event("startup")
async def startup_event():
    """
    Runs once when FastAPI/Uvicorn starts.
    Order matters: model must be in memory before embeddings are computed.

    Startup sequence:
      1. Force model load into RAM
      2. Load providers from JSON
      3. Compute Bayesian ratings (Task 8) -- fast, no deps
      4. Compute skill embeddings (Task 7) -- slower, ~1.5s
      5. Store enriched providers in app.state

    After this event:
      - app.state.providers is a list of plain dicts, each with:
        - 'rating_bayesian' (float) from Task 8
        - '_embedding' (torch.Tensor, shape 384) from Task 7
      - app.state.rating_prior_mean is the global prior for live updates
      - All route handlers can access app.state.providers directly.
    """
    # 1. Force model load into RAM (avoids cold-start latency on first request)
    get_model()

    # 2. Load providers from repository -- returns Pydantic model instances
    pydantic_providers = _provider_repo.load_all()

    # 3. Convert to plain dicts (precompute_provider_embeddings expects dicts
    #    with a "skills" key, not Pydantic objects)
    provider_dicts = [p.model_dump() for p in pydantic_providers]

    # 4. -- TASK 8: Bayesian ratings ---------------------------------------
    provider_dicts, prior_mean = compute_all_bayesian_ratings(provider_dicts)
    app.state.rating_prior_mean = prior_mean
    # -----------------------------------------------------------------------

    # 5. -- TASK 7: Pre-compute embeddings ----------------------------------
    #     (~1.5 seconds for 50 providers; runs only once at startup)
    provider_dicts = precompute_provider_embeddings(provider_dicts)
    # -----------------------------------------------------------------------

    # 6. Store enriched provider dicts in app state -- accessible in all routes
    app.state.providers = provider_dicts

    print(
        f"[OK] AgriShield backend ready. "
        f"Bayesian ratings computed (prior={prior_mean:.3f}). "
        f"Skill embeddings pre-computed for {len(provider_dicts)} providers."
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/", tags=["Health"])
def health_check():
    """Server health check — returns live status and data layer counts."""
    return {
        "status": "AgriShield backend is live",
        "providers_loaded": len(_provider_repo.load_all()),
        "diseases_loaded": len(_kb_repo.load_all()),
    }


@app.get("/api/providers", tags=["Providers"])
def get_providers(
    lat: Optional[float] = Query(
        default=None,
        description="Farmer latitude (decimal degrees). Required with `lon` for radius filter.",
    ),
    lon: Optional[float] = Query(
        default=None,
        description="Farmer longitude (decimal degrees). Required with `lat` for radius filter.",
    ),
    radius_km: float = Query(
        default=50.0,
        ge=1.0,
        le=500.0,
        description="Search radius in kilometres (default 50 km). Only used when `lat` + `lon` are provided.",
    ),
    type: Optional[str] = Query(
        default=None,
        description="Filter by provider type: commercial | ngo | philanthropist | government.",
    ),
):
    """
    Return a filtered list of registered providers.

    **Filter precedence:**
    1. If `lat` + `lon` + `radius_km` → spatial filter first, then optional type filter on result.
    2. If only `type` → type filter on all providers.
    3. If no params → return all 50 providers.

    **Response:**
    ```json
    { "count": 12, "providers": [ ...provider objects... ] }
    ```
    """
    # Validate: lat and lon must both be present for radius filtering
    if (lat is None) != (lon is None):
        raise HTTPException(
            status_code=422,
            detail="Both `lat` and `lon` must be provided together for radius filtering.",
        )

    # Validate provider type
    valid_types = {"commercial", "ngo", "philanthropist", "government"}
    if type is not None and type not in valid_types:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid provider type '{type}'. Must be one of: {sorted(valid_types)}.",
        )

    # Apply filters
    if lat is not None and lon is not None:
        results = _provider_repo.filter_by_radius(lat, lon, radius_km)
        if type is not None:
            results = [p for p in results if p.provider_type == type]
    elif type is not None:
        results = _provider_repo.filter_by_type(type)
    else:
        results = _provider_repo.load_all()

    return {
        "count": len(results),
        "providers": [p.model_dump() for p in results],
    }


@app.get("/api/knowledge-base", tags=["Knowledge Base"])
def get_knowledge_base():
    """
    Return all disease records in the knowledge base.

    **Response:**
    ```json
    { "count": 10, "diseases": [ ...disease objects... ] }
    ```
    """
    diseases = _kb_repo.load_all()
    return {
        "count": len(diseases),
        "diseases": [d.model_dump() for d in diseases],
    }


# ---------------------------------------------------------------------------
# POST /api/pricing/quote — Task 10: Dynamic Pricing Engine
# ---------------------------------------------------------------------------

class PricingQuoteRequest(BaseModel):
    """Request body for the dynamic pricing quote endpoint."""

    provider_id: str = Field(
        ...,
        description="Provider ID from ProviderRepository (e.g. 'prov-001').",
    )
    distance_km: float = Field(
        ..., gt=0,
        description="Haversine distance from farmer to provider in km.",
    )
    urgency_level: str = Field(
        default="flexible",
        description="'urgent' | 'next_day' | 'flexible'. Defaults to flexible.",
    )
    complexity_tier: str = Field(
        default="basic",
        description="'basic' | 'intermediate' | 'complex'. From DiagnosticAgent.",
    )
    current_season: str | None = Field(
        default=None,
        description="Override season. Auto-detected from system month if omitted.",
    )
    farmer_is_returning: bool = Field(
        default=False,
        description="True if farmer has a prior completed booking (PKR 150 discount).",
    )
    subsidy_flag: bool = Field(
        default=False,
        description="True if SafetyNetAgent activated full subsidy. Overrides to PKR 0.",
    )
    active_bookings: int = Field(
        default=1, ge=0,
        description="Current active bookings count — demand signal for surge.",
    )
    available_slots: int = Field(
        default=5, ge=0,
        description="Remaining open slots in availability matrix — supply signal.",
    )


@app.post("/api/pricing/quote", tags=["Pricing"])
def api_pricing_quote(req: PricingQuoteRequest):
    """
    Return an itemised dynamic price quote for a farmer-to-provider booking.

    This endpoint is the HTTP surface of Task 10's ``calculate_dynamic_pricing()``.
    Called by:
    - Samad's ``PricingAgent`` (Antigravity orchestrator)
    - Faseeh's Flutter pricing card screen

    **Formula:**
    ``Final = visit_fee + travel (km x PKR15) + complexity_premium + surge - loyalty - subsidy``

    **Safety net:** If ``subsidy_flag=True``, total is forced to PKR 0 and the
    full pre-subsidy amount is shown as ``safety_net_subsidy`` for the NGO's records.

    **ML proof:** Response includes ``rf_predicted_price`` and
    ``rf_feature_importances`` from a Random Forest trained at server startup.
    """
    # Lookup provider from module-level repository (avoids re-reading JSON per request)
    provider = _provider_repo.get_by_id(req.provider_id)
    if provider is None:
        raise HTTPException(
            status_code=404,
            detail=f"Provider '{req.provider_id}' not found. "
                   "Check /api/providers for valid IDs.",
        )

    # Validate enums early
    valid_urgency    = {"urgent", "next_day", "flexible"}
    valid_complexity = {"basic", "intermediate", "complex"}
    if req.urgency_level not in valid_urgency:
        raise HTTPException(422, f"urgency_level must be one of {sorted(valid_urgency)}")
    if req.complexity_tier not in valid_complexity:
        raise HTTPException(422, f"complexity_tier must be one of {sorted(valid_complexity)}")

    season = req.current_season or detect_current_season()

    receipt = calculate_dynamic_pricing(
        provider            = provider,
        distance_km         = req.distance_km,
        urgency_level       = req.urgency_level,
        complexity_tier     = req.complexity_tier,
        current_season      = season,
        farmer_is_returning = req.farmer_is_returning,
        subsidy_flag        = req.subsidy_flag,
        active_bookings     = req.active_bookings,
        available_slots     = req.available_slots,
    )

    return {"status": "QUOTED", "receipt": receipt}


# ---------------------------------------------------------------------------
# POST /api/match — Task 9: Weighted Provider Matching
# ---------------------------------------------------------------------------

class MatchRequest(BaseModel):
    """Request body for the provider matching endpoint."""

    farmer_lat: float = Field(
        ..., ge=-90, le=90,
        description="Farmer GPS latitude in decimal degrees.",
    )
    farmer_lon: float = Field(
        ..., ge=-180, le=180,
        description="Farmer GPS longitude in decimal degrees.",
    )
    raw_text: str = Field(
        ..., min_length=1,
        description="Raw farmer input (Roman Urdu / Urdu / English).",
    )
    max_fee_pkr: int = Field(
        default=999_999, ge=0,
        description="Maximum consultation fee farmer can afford (PKR). 0 = free only.",
    )
    allowed_provider_types: list[str] = Field(
        default=["commercial", "ngo", "philanthropist", "government"],
        description="Provider types to include. Populated by SafetyNetAgent.",
    )


@app.post("/api/match", tags=["Matching"])
async def api_match(req: MatchRequest, request: Request):
    """
    Run the weighted provider matching algorithm and return top-3 providers.

    This endpoint is the HTTP surface of Task 9's ``match_provider()``.
    It is called by:
    - Samad's ``ProviderMatchAgent`` (via Antigravity orchestrator)
    - Haseeb's Flutter app (provider match card screen)

    The ``search_constraints`` dict is constructed from the request body,
    mirroring what ``SafetyNetAgent`` would produce for the same budget.

    **Response includes:**
    - `top_providers`: ranked list of up to 3 providers with score breakdowns
    - `urdu_reasoning`: 2-sentence Urdu explanation for rank-1 (via Gemini)
    - `trace`: Antigravity pipeline trace entry for the Agent's Mind drawer
    - `text_confidence`: confidence that farmer's text was understood

    **Fallback:** If no providers pass filters within 50 km, returns
    `status: FALLBACK` with `fallback_route: remote_agronomist_core`.
    """
    # Validate provider types early (before the async engine call)
    valid_types = {"commercial", "ngo", "philanthropist", "government"}
    invalid = set(req.allowed_provider_types) - valid_types
    if invalid:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid provider type(s): {sorted(invalid)}. "
                   f"Must be one of: {sorted(valid_types)}.",
        )

    search_constraints = {
        "allowed_provider_types": req.allowed_provider_types,
        "max_fee_pkr":            req.max_fee_pkr,
        "subsidy_flag":           "FULL_SUBSIDY" if req.max_fee_pkr == 0 else "NONE",
        "fallback_route":         "remote_agronomist_core",
    }

    result = await match_provider(
        farmer_lat=         req.farmer_lat,
        farmer_lon=         req.farmer_lon,
        farmer_raw_text=    req.raw_text,
        search_constraints= search_constraints,
        providers=          request.app.state.providers,
    )

    # Attach a clean formatted trace entry for the Agent's Mind drawer
    result["trace"] = format_match_trace(result)
    return result
