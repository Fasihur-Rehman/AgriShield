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
