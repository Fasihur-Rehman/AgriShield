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

from fastapi import FastAPI, HTTPException, Query

from repositories import KnowledgeBaseRepository, ProviderRepository
from embeddings.skill_matcher import get_model, precompute_provider_embeddings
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
