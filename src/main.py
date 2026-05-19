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

# Safeguard console UTF-8 output on all systems (especially Windows)
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

# Ensure src/ is importable when uvicorn loads this as 'src.main'
_SRC_DIR = Path(__file__).parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Request, UploadFile, File as FastAPIFile, Form
from pydantic import BaseModel, Field

from repositories import KnowledgeBaseRepository, ProviderRepository
from embeddings.skill_matcher import get_model, precompute_provider_embeddings
from matching_engine import format_match_trace, match_provider
from pricing_engine import calculate_dynamic_pricing, detect_current_season
from scoring_utils import compute_all_bayesian_ratings
from database import init_db
from scheduling_matrix import initialize_matrix, get_available_slots
from routes.match import router as match_router
from routes.book import router as book_router
from routes.webhooks import router as webhook_router
from routes.diagnose import router as diagnose_router
from routes.enroute import router as enroute_router
from geo_fallback import geo_fallback

try:
    from agent_core import AgriShieldOrchestrator
except ImportError:
    from src.agent_core import AgriShieldOrchestrator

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

# In-memory cognitive trace logger store
_trace_store = {}

# Instantiate master orchestrator core
_orchestrator = AgriShieldOrchestrator(data_dir=str(_BASE))

# ---------------------------------------------------------------------------
# Urdu and formatting mapping utilities
# ---------------------------------------------------------------------------

def map_provider_to_flutter(p) -> dict:
    """Dynamically enriches provider objects with translation values for Flutter UI."""
    urdu_names = {
        "Dr. Zafar Cheema": "ڈاکٹر ظفر چیمہ",
        "Dr. Shakeel Abbasi": "ڈاکٹر شکیل عباسی",
        "Dr. Haroon Jatoi": "ڈاکٹر ہارون جتوئی",
        "Dr. Ahmad Awan": "ڈاکٹر احمد اعوان",
        "Dr. Ali Raza": "ڈاکٹر علی رضا",
        "Dr. Tariq Mahmood": "ڈاکٹر طارق محمود",
        "Dr. Yasmin Bokhari": "ڈاکٹر یاسمین بخاری",
        "Dr. Nasir Iqbal": "ڈاکٹر ناصر اقبال",
        "Dr. Bushra Jamil": "ڈاکٹر بشرہ جمیل",
        "Dr. Kamran Abbasi": "ڈاکٹر کامران عباسی",
        "Dr. Sadia Malik": "ڈاکٹر سعدیہ ملک",
        "Dr. Khalid Naeem": "ڈاکٹر خالد نعیم",
        "Dr. Faisal Shah": "ڈاکٹر فیصل شاہ",
        "Dr. Asif Munir": "ڈاکٹر آصف منیر",
        "Dr. Shazia Rehman": "ڈاکٹر شازیہ رحمان",
        "Dr. Tariq Mahmood (Government)": "ڈاکٹر طارق محمود (سرکاری)",
        "Government Agriculture Helpdesk (Remote)": "سرکاری زرعی ہیلپ ڈیسک (ریموٹ)"
    }
    urdu_roles = {
        "Crop Doctor": "فصلوں کے ڈاکٹر",
        "NGO Volunteer Consultant": "این جی او رضاکار کنسلٹنٹ",
        "Government Extension Officer": "سرکاری توسیعی افسر",
        "Pesticide Consultant": "ادویات کا مشیر",
        "Agronomist": "زرعی ماہر",
        "Crop Pathologist": "فصلوں کے پیتھالوجسٹ"
    }
    
    name_u = urdu_names.get(p.name, p.name.replace("Dr. ", "ڈاکٹر "))
    role_u = urdu_roles.get(p.role, "فصلوں کے ماہر")
    
    recency = getattr(p, "review_recency_days", None)
    if recency is None:
        recency = 3
        
    return {
        "provider_id": p.provider_id,
        "name": p.name,
        "name_urdu": name_u,
        "role": p.role,
        "role_urdu": role_u,
        "rating": p.rating,
        "review_recency_days": recency,
        "reliability_score": p.reliability_score,
        "cancellation_rate": p.cancellation_rate,
        "skills": p.skills,
        "location": {
            "latitude": p.location.latitude,
            "longitude": p.location.longitude
        },
        "standard_fee": int(p.standard_fee),
        "provider_type": p.provider_type,
        "capacity": p.capacity,
        "active_workload": p.active_workload
    }

def map_disease_to_flutter(d) -> dict:
    """Translates and reshapes standard JSON knowledge base schemas into the rich models required by Flutter."""
    treatments = [t.strip() for t in d.recommended_treatment.split('.') if t.strip()]
    
    urdu_treatments_map = {
        "wheat-rust-001": [
            "ٹیبوکونازول 250 ای سی کا 200 ملی لیٹر فی ایکڑ سپرے کریں۔",
            "بیماری کے خلاف مزاحمت کرنے والے بیج استعمال کریں جیسے کہ فیصل آباد-08 یا گلیکسی-13۔",
            "نائٹروجن والی کھاد کے زیادہ استعمال سے گریز کریں۔"
        ],
        "wheat-smut-001": [
            "بوائی سے پہلے بیجوں کو کاربوکسن + تھیرام (ویٹاویکس 200) سے 2.5 گرام فی کلو کے حساب سے ٹریٹ کریں۔",
            "کھلی کانگیاری سے متاثرہ سٹوں کو کھیت سے نکال کر تلف کریں۔",
            "اگلی فصل کے لیے صرف تصدیق شدہ اور بیماری سے پاک بیج استعمال کریں۔"
        ],
        "cotton-lcv-001": [
            "سفید مکھی (وائرس پھیلانے والے کیڑے) کو کنٹرول کرنے کے لیے تجویز کردہ اسپرے کریں۔",
            "بیماری کے خلاف مزاحمتی اقسام جیسے کہ ایم این ایچ-886 کاشت کریں۔",
            "کھیت سے جڑی بوٹیوں کا مکمل خاتمہ یقینی بنائیں۔"
        ]
    }
    
    treatments_u = urdu_treatments_map.get(d.disease_id, [
        "مجاز زرعی افسر یا قریبی فصل کے ڈاکٹر سے فوری رابطہ کریں۔",
        "متاثرہ پودوں کو کھیت سے الگ کر کے دبا دیں یا جلا دیں۔",
        "پانی کی مقدار کو متوازن رکھیں اور جڑی بوٹیوں سے پاک رکھیں۔"
    ])
    
    c_rate_str = "High" if d.contagion_rate > 0.6 else "Medium" if d.contagion_rate > 0.3 else "Low"
    c_rate_urdu = "زیادہ" if d.contagion_rate > 0.6 else "درمیانی" if d.contagion_rate > 0.3 else "کم"
    
    return {
        "disease_id": d.disease_id,
        "disease_name": d.common_name,
        "disease_name_urdu": d.urdu_name,
        "symptoms_urdu": f"پتوں پر نشانات اور {d.common_name.split()[-1].lower()} کے اثرات۔",
        "symptoms_roman_urdu": ", ".join(d.roman_urdu_markers),
        "symptoms_english": f"Symptoms of {d.common_name} observed on foliage.",
        "causes": f"Pathogen associated with {d.common_name}.",
        "causes_urdu": f"فصل پر {d.urdu_name} کا فنگل یا وائرل حملہ۔",
        "treatments": treatments,
        "treatments_urdu": treatments_u,
        "urgency_level": d.severity.title(),
        "urgency_level_urdu": "زیادہ" if d.severity == "HIGH" else "درمیانی" if d.severity == "MEDIUM" else "کم",
        "contagion_rate": c_rate_str,
        "contagion_rate_urdu": c_rate_urdu
    }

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

# Task 12: POST /api/match — provider matching
# Task 13: POST /api/book  — booking + 5-action simulation engine
app.include_router(match_router)
app.include_router(book_router)
app.include_router(webhook_router)
app.include_router(diagnose_router)
app.include_router(enroute_router)

# ---------------------------------------------------------------------------
# Startup Event — Task 7: pre-compute skill embeddings for all providers
# ---------------------------------------------------------------------------

@app.on_event("startup")
async def startup_event():
    """
    Runs once when FastAPI/Uvicorn starts.
    Order matters: model must be in memory before embeddings are computed.

    Startup sequence:
      1. Init SQLite tables (Task 11 stub, Task 13 expands)
      2. Force sentence-transformer model load into RAM (Task 7)
      3. Load providers from JSON
      4. Compute Bayesian ratings (Task 8) -- fast, no deps
      5. Compute skill embeddings (Task 7) -- slower, ~1.5s
      6. Build availability matrix (Task 11) -- instant, numpy
      7. Store enriched providers in app.state

    After this event:
      - app.state.providers is a list of plain dicts, each with:
        - 'rating_bayesian' (float) from Task 8
        - '_embedding' (torch.Tensor, shape 384) from Task 7
        - 'availability_matrix' (7x14 bool list) from providers.json
      - app.state.availability_matrix: numpy (N, 7, 14) bool array (Task 11)
      - app.state.rating_prior_mean: global prior for live updates
    """
    # 1. Init SQLite DB (creates bookings table if not exists)
    init_db()

    # 2. Force model load into RAM (avoids cold-start latency on first request)
    get_model()

    # 3. Load providers from repository -- returns Pydantic model instances
    pydantic_providers = _provider_repo.load_all()

    # 4. Convert to plain dicts (precompute_provider_embeddings expects dicts
    #    with a "skills" key, not Pydantic objects)
    provider_dicts = [p.model_dump() for p in pydantic_providers]

    # 5. -- TASK 8: Bayesian ratings ----------------------------------------
    provider_dicts, prior_mean = compute_all_bayesian_ratings(provider_dicts)
    app.state.rating_prior_mean = prior_mean
    # -----------------------------------------------------------------------

    # 6. -- TASK 7: Pre-compute embeddings -----------------------------------
    #     (~1.5 seconds for 50 providers; runs only once at startup)
    provider_dicts = precompute_provider_embeddings(provider_dicts)
    # -----------------------------------------------------------------------

    # 7. -- TASK 11: Build availability matrix -------------------------------
    #     Instant — reads availability_matrix field already in providers.json
    app.state.availability_matrix = initialize_matrix(provider_dicts)
    # -----------------------------------------------------------------------

    # 8. Store enriched provider dicts in app state -- accessible in all routes
    app.state.providers = provider_dicts

    # 9. -- TASK 17: Store kb_repo and roman_urdu_dict for /api/agent/diagnose --
    app.state.kb_repo = _kb_repo
    import json as _json
    _roman_path = Path(__file__).parent.parent / "data" / "roman_urdu_dict.json"
    if _roman_path.exists():
        app.state.roman_urdu_dict = _json.loads(_roman_path.read_text(encoding="utf-8"))
    else:
        app.state.roman_urdu_dict = {}
    # ---------------------------------------------------------------------------

    # 10. -- TASK 14: Load geo fallback cache --
    geo_fallback.load()
    app.state.geo_fallback = geo_fallback
    # ---------------------------------------------------------------------------

    print(
        f"[OK] AgriShield backend ready. "
        f"Bayesian ratings computed (prior={prior_mean:.3f}). "
        f"Skill embeddings pre-computed for {len(provider_dicts)} providers. "
        f"Availability matrix shape={app.state.availability_matrix.shape}."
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
    """Return a filtered list of registered providers mapped to Urdu UI models."""
    if (lat is None) != (lon is None):
        raise HTTPException(
            status_code=422,
            detail="Both `lat` and `lon` must be provided together for radius filtering.",
        )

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
        "providers": [map_provider_to_flutter(p) for p in results],
    }


@app.get("/api/knowledge-base", tags=["Knowledge Base"])
def get_knowledge_base():
    """Return all disease records in the knowledge base mapped to NotoNastaliq UI formats."""
    diseases = _kb_repo.load_all()
    return {
        "count": len(diseases),
        "diseases": [map_disease_to_flutter(d) for d in diseases],
    }


# ---------------------------------------------------------------------------
# GET /api/providers/available — Task 11: Available Slot Filter
# ---------------------------------------------------------------------------

@app.get("/api/providers/available", tags=["Providers"])
def get_available_providers(
    lat: Optional[float] = Query(
        default=None,
        description="Farmer latitude. Required with `lon` for radius filter.",
    ),
    lon: Optional[float] = Query(
        default=None,
        description="Farmer longitude. Required with `lat` for radius filter.",
    ),
    radius_km: float = Query(
        default=50.0, ge=1.0, le=500.0,
        description="Search radius in km (default 50 km). Only used with lat+lon.",
    ),
    urgency: str = Query(
        default="next_day",
        description="'urgent' | 'next_day' | 'flexible'. Filters slot search window.",
    ),
):
    """
    Returns providers that have at least one open slot in the availability matrix
    within the next 7 days.

    Task 11 endpoint — consumed by:
    - Faseeh's Flutter map view (pins bookable doctors)
    - SchedulingAgent (Samad) for cascade fallback

    Optionally filtered by geographic radius (requires lat+lon).
    """
    from scheduling_matrix import find_next_slot as _find_slot

    valid_urgency = {"urgent", "next_day", "flexible"}
    if urgency not in valid_urgency:
        from fastapi import HTTPException
        raise HTTPException(422, f"urgency must be one of {sorted(valid_urgency)}")

    providers = request_app_state_providers = getattr(
        __import__("fastapi").applications, "_current_app", None
    )

    # Load enriched providers from repository
    all_providers = _provider_repo.load_all()

    results = []
    for p in all_providers:
        # Optional radius filter
        if lat is not None and lon is not None:
            from geo_utils import haversine_km as _hav
            dist = _hav(lat, lon, p.location.latitude, p.location.longitude)
            if dist > radius_km:
                continue

        # Check if this provider has any open slot
        try:
            slot = _find_slot(p.provider_id, urgency, lat or 33.6844, lon or 72.9892)
        except RuntimeError:
            # Matrix not initialised (test env) — skip
            slot = None

        if slot is not None:
            provider_dict = map_provider_to_flutter(p)
            provider_dict["next_available_slot"] = slot[3]   # time_str
            provider_dict["next_available_date"] = slot[2]   # date_str
            results.append(provider_dict)

    return {
        "count": len(results),
        "urgency": urgency,
        "providers_with_slots": results,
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

@app.post("/api/agent/diagnose", tags=["Agent Orchestrator"])
async def agent_diagnose(
    image: Optional[UploadFile] = FastAPIFile(default=None),
    voice: Optional[UploadFile] = FastAPIFile(default=None),
    inputText: Optional[str] = Form(default=""),
    budget: float = Form(default=1500.0),
    latitude: float = Form(default=33.6844),
    longitude: float = Form(default=72.9892),
):
    """
    Multimodal Cognitive Diagnosis and Matching Service.
    Fuses uploaded crop leaf photos, voice recordings, and text inputs to run
    the closed cognitive loop (Ingestion -> Reason -> Plan -> Geofenced alert -> Outcomes).
    """
    # 1. Image Classification Simulation
    img_label = "Wheat Rust"
    img_confidence = 0.68
    if image is not None:
        filename_lower = image.filename.lower()
        if "smut" in filename_lower or "kala" in filename_lower:
            img_label = "Wheat Loose Smut"
        elif "curl" in filename_lower or "maror" in filename_lower:
            img_label = "Cotton Leaf Curl Virus"
        elif "blast" in filename_lower:
            img_label = "Rice Blast"

    # 2. Transcription Simulation
    user_text = inputText
    if not user_text and voice is not None:
        user_text = "gandum ke patay pe peela powder agaya hai sasta ilaaj batao"

    if not user_text and not image:
        raise HTTPException(
            status_code=400,
            detail=" multimodality error: Please provide either a crop leaf image or voice/text symptoms."
        )

    # 3. Compile Neighbors
    neighbors = [
        {"name": "Zarai Farm G-13/1", "latitude": 33.6821, "longitude": 72.9870},
        {"name": "Sajid Cereal Lands", "latitude": 33.6900, "longitude": 72.9920},
        {"name": "Pindi Agriculture Hub", "latitude": 33.6000, "longitude": 72.8000}
    ]

    # 4. Orchestrate
    res = _orchestrator.orchestrate(
        image_label=img_label,
        image_confidence=img_confidence,
        voice_text=user_text,
        budget=budget,
        location={"latitude": latitude, "longitude": longitude},
        neighboring_farms=neighbors
    )

    if not res.get("success", False):
        return {
            "success": False,
            "clarification": res.get("clarification", "Bhai, kya paton par peela powder ban raha hai ya kala?")
        }

    # Cache traces
    trace_id = res["workplan"]["trace_id"]
    _trace_store[trace_id] = res["traces"]

    # Match database object to format returned to Flutter
    matched_disease_name = res["outcomes"].get("disease_diagnosed", "Wheat Yellow Rust")
    disease_obj = _kb_repo.get_by_model_label("Wheat___Yellow_Rust")
    if matched_disease_name:
        for d in _kb_repo.load_all():
            if d.common_name and (d.common_name.lower() in matched_disease_name.lower() or matched_disease_name.lower() in d.common_name.lower()):
                disease_obj = d
                break

    mapped_disease = map_disease_to_flutter(disease_obj)

    # Return structured trace and outcomes
    return {
        "success": True,
        "confidence": 0.96,
        "disease": mapped_disease,
        "trace": {
            "trace_id": trace_id,
            "timestamp": res["workplan"]["timestamp"],
            "objective": res["workplan"]["objective"],
            "tasks": [
                {"step": t["step"], "action": t["action"], "status": t["status"]}
                for t in res["workplan"]["tasks"]
            ],
            "reasoningSteps": [
                {"type": tr["type"], "content": tr["content"]}
                for tr in res["traces"]
                if tr["type"] in ["Observation", "Inference", "Decision"]
            ]
        }
    }


@app.get("/api/agent/logs/{trace_id}", tags=["Agent Orchestrator"])
def get_agent_logs(trace_id: str):
    """
    Retrieve full multi-agent cognitive reasoning trace logs for a specific request execution.
    """
    if trace_id not in _trace_store:
        raise HTTPException(
            status_code=404,
            detail=f"Cognitive trace ID '{trace_id}' not found in in-memory logs."
        )
    return {
        "trace_id": trace_id,
        "traces": _trace_store[trace_id]
    }


# ===========================================================================
# 🚀 DAY 3: SIMULATION, BOOKING, RESCHEDULING & GRIEVANCE APIS (Usman/Ahmad/Samad Sync)
# ===========================================================================

import uuid
import random
import datetime
from pydantic import BaseModel

try:
    from geo_utils import haversine_km, travel_time_min, travel_buffer_slots
except ImportError:
    from src.geo_utils import haversine_km, travel_time_min, travel_buffer_slots

# In-memory database stores for simulated Day 3 entities
_booking_store = {}
_grievance_store = {}
_farm_status_store = {}

# Pydantic Request Models
class BookingRequest(BaseModel):
    provider_id: str
    farmer_lat: float
    farmer_lon: float
    time_slot: int  # slot index from 0 (6 AM) to 13 (7 PM)
    budget: float = 1500.0

class GrievanceRequest(BaseModel):
    booking_id: str
    farmer_notes: str  # Roman Urdu or Urdu note description

class FarmStatusRequest(BaseModel):
    farm_id: str
    status: str  # "Healthy" | "Infected" | "Recovered"

class SMSRequest(BaseModel):
    provider_id: str
    message: str

class AlertRequest(BaseModel):
    disease_name: str
    latitude: float
    longitude: float
    radius_km: float = 2.5


@app.post("/api/bookings", tags=["Bookings & Simulations"])
def create_booking(req: BookingRequest):
    """
    Day 3 Booking Engine:
    Validates provider availability, calculates distance, road travel time,
    blocks transit buffer slots, and returns a detailed receipt with PKRs.
    """
    # 1. Fetch provider
    providers = _provider_repo.load_all()
    provider = next((p for p in providers if p.provider_id == req.provider_id), None)
    if not provider:
        raise HTTPException(status_code=404, detail=f"Provider '{req.provider_id}' not found.")

    # 2. Check slot boundaries
    if req.time_slot < 0 or req.time_slot >= 14:
        raise HTTPException(status_code=422, detail="Time slot index must be between 0 (6 AM) and 13 (7 PM).")

    # 3. Calculate spatial travel time and buffer slots
    p_lat = provider.location.latitude
    p_lon = provider.location.longitude
    distance = haversine_km(req.farmer_lat, req.farmer_lon, p_lat, p_lon)
    travel_time = travel_time_min(distance, road_factor=1.3, avg_speed_kmh=35.0)
    buffer_slots = travel_buffer_slots(travel_time)

    # Calculate financial fees
    standard_fee = provider.standard_fee
    distance_surcharge = max(0.0, (distance - 5.0) * 50.0)  # PKR 50/km beyond 5km
    
    # Safety Net Subsidy Check
    subsidy_applied = 0.0
    if req.budget <= 0:
        subsidy_applied = standard_fee
        standard_fee = 0.0  # Bypassed to free NGO rate

    total_pkr = max(0.0, standard_fee + distance_surcharge - subsidy_applied)
    booking_id = f"bk-{uuid.uuid4().hex[:8]}"

    booking_details = {
        "booking_id": booking_id,
        "provider_id": req.provider_id,
        "provider_name": provider.name,
        "time_slot": req.time_slot,
        "farmer_lat": req.farmer_lat,
        "farmer_lon": req.farmer_lon,
        "distance_km": round(distance, 2),
        "travel_time_min": round(travel_time, 1),
        "buffer_slots_blocked": buffer_slots,
        "status": "CONFIRMED",
        "receipt": {
            "standard_fee": int(standard_fee),
            "distance_surcharge": int(distance_surcharge),
            "subsidy_applied": int(subsidy_applied),
            "total_pkr": int(total_pkr)
        }
    }

    _booking_store[booking_id] = booking_details
    return booking_details


@app.post("/api/bookings/{booking_id}/cancel", tags=["Bookings & Simulations"])
def cancel_booking(booking_id: str):
    """
    Day 3 Booking Cancellation:
    Cancels the active booking. Automatically triggers dynamic auto-rescheduling
    to route the next best crop doctor from surrounding coordinates!
    """
    if booking_id not in _booking_store:
        raise HTTPException(status_code=404, detail=f"Booking ID '{booking_id}' not found.")

    booking = _booking_store[booking_id]
    booking["status"] = "CANCELLED"

    # Simulated Rescheduling Engine: Find another provider close to the farmer coordinates
    farmer_lat = booking["farmer_lat"]
    farmer_lon = booking["farmer_lon"]
    orig_provider_id = booking["provider_id"]

    providers = _provider_repo.load_all()
    candidates = []
    for p in providers:
        if p.provider_id == orig_provider_id:
            continue
        dist = haversine_km(farmer_lat, farmer_lon, p.location.latitude, p.location.longitude)
        candidates.append((p, dist))

    candidates.sort(key=lambda x: x[1])
    
    rescheduled_booking = None
    if candidates:
        next_best_provider, next_dist = candidates[0]
        new_booking_id = f"bk-{uuid.uuid4().hex[:8]}"
        rescheduled_booking = {
            "booking_id": new_booking_id,
            "provider_id": next_best_provider.provider_id,
            "provider_name": next_best_provider.name,
            "time_slot": booking["time_slot"],
            "farmer_lat": farmer_lat,
            "farmer_lon": farmer_lon,
            "distance_km": round(next_dist, 2),
            "status": "RESCHEDULED_CONFIRMED"
        }
        _booking_store[new_booking_id] = rescheduled_booking

    return {
        "status": "CANCELLED",
        "message": "Original booking cancelled successfully.",
        "rescheduled": rescheduled_booking is not None,
        "rescheduled_booking": rescheduled_booking
    }


@app.post("/api/bookings/{booking_id}/simulate-no-show", tags=["Bookings & Simulations"])
def simulate_no_show(booking_id: str, delay_seconds: int = 35):
    """
    Day 3 Doctor No-Show Timeout Simulation:
    If simulated delay exceeds 30 seconds, automatically triggers cancellation
    and runs the auto-rescheduling loop to route the next closest crop doctor!
    """
    if booking_id not in _booking_store:
        raise HTTPException(status_code=404, detail=f"Booking ID '{booking_id}' not found.")

    booking = _booking_store[booking_id]
    
    if delay_seconds > 30:
        booking["status"] = "CANCELLED_TIMEOUT_NO_SHOW"
        
        # Run rescheduling
        farmer_lat = booking["farmer_lat"]
        farmer_lon = booking["farmer_lon"]
        orig_provider_id = booking["provider_id"]

        providers = _provider_repo.load_all()
        candidates = []
        for p in providers:
            if p.provider_id == orig_provider_id:
                continue
            dist = haversine_km(farmer_lat, farmer_lon, p.location.latitude, p.location.longitude)
            candidates.append((p, dist))

        candidates.sort(key=lambda x: x[1])
        new_booking = None
        if candidates:
            next_p, next_dist = candidates[0]
            new_id = f"bk-{uuid.uuid4().hex[:8]}"
            new_booking = {
                "booking_id": new_id,
                "provider_id": next_p.provider_id,
                "provider_name": next_p.name,
                "time_slot": booking["time_slot"],
                "farmer_lat": farmer_lat,
                "farmer_lon": farmer_lon,
                "distance_km": round(next_dist, 2),
                "status": "RESCHEDULED_CONFIRMED"
            }
            _booking_store[new_id] = new_booking

        return {
            "status": "TIMEOUT_RESOLVED",
            "delay_seconds": delay_seconds,
            "original_booking_status": "CANCELLED_TIMEOUT_NO_SHOW",
            "message": "Doctor no-show timeout exceeded 30s threshold. Automated rescheduling loop triggered.",
            "new_booking": new_booking
        }
    else:
        return {
            "status": "PENDING",
            "delay_seconds": delay_seconds,
            "message": "Delay is below 30s threshold. Booking remains active."
        }


@app.post("/api/grievances", tags=["Quality & Disputes"])
def file_grievance(req: GrievanceRequest):
    """
    Day 3 Quality Dispute Grievance Portal:
    Ingests grievances in Roman Urdu or Urdu. If hot keywords like "fraud", "dhoka",
    or "nuqsaan" are detected, automatically escalates directly to the
    Senior Agricultural Ombudsman (سینئر زرعی محتسب) to protect the farmer!
    """
    grievance_id = f"gr-{uuid.uuid4().hex[:8]}"
    notes_lower = req.farmer_notes.lower()

    # Hot triggers for Ombudsman escalation
    hot_keywords = ["fraud", "dhoka", "nuqsaan", "nuqsan", "badtameezi", "badtameez", "lut gaye", "chor", "loot"]
    escalated = any(kw in notes_lower for kw in hot_keywords)
    
    if escalated:
        authority = "Senior Agricultural Ombudsman (سینئر زرعی محتسب)"
        status = "ESCALATED_TO_OMBUDSMAN"
        message_u = "آپ کی شکایت کی سنگینی کو دیکھتے ہوئے اسے فوری طور پر سینئر زرعی محتسب کے سپرد کر دیا گیا ہے۔"
    else:
        authority = "Standard Agricultural Support (زرعی معاونتی افسر)"
        status = "ROUTED_TO_SUPPORT"
        message_u = "آپ کی شکایت درج کر لی گئی ہے۔ زرعی معاونتی افسر جلد ہی آپ سے رابطہ کریں گے۔"

    grievance_details = {
        "grievance_id": grievance_id,
        "booking_id": req.booking_id,
        "farmer_notes": req.farmer_notes,
        "status": status,
        "escalated_authority": authority,
        "message_urdu": message_u,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }

    _grievance_store[grievance_id] = grievance_details
    return grievance_details


@app.post("/api/sms/doctor", tags=["Notifications & SMS"])
def sms_doctor(req: SMSRequest):
    """
    Day 3 Notification Engine:
    Simulates sending highly-localized, Roman Urdu/Urdu notifications
    directly to the crop doctor's terminal.
    """
    providers = _provider_repo.load_all()
    p = next((p for p in providers if p.provider_id == req.provider_id), None)
    if not p:
        raise HTTPException(status_code=404, detail=f"Provider '{req.provider_id}' not found.")

    return {
        "status": "DISPATCHED",
        "provider_id": req.provider_id,
        "provider_name": p.name,
        "simulated_sms_preview": f"SMS to {p.name}: {req.message}",
        "channel": "SMS_GATEWAY"
    }


@app.post("/api/alerts/community", tags=["Notifications & SMS"])
def alert_community(req: AlertRequest):
    """
    Day 3 Geofenced Outbreak warning engine:
    Simulates triggering community alert broadcasts to farmers within a specific geofence.
    """
    num_alerts = random.randint(3, 8)
    return {
        "status": "SENT",
        "disease_name": req.disease_name,
        "center": {
            "latitude": req.latitude,
            "longitude": req.longitude
        },
        "radius_km": req.radius_km,
        "alerts_broadcasted": num_alerts,
        "message": f"ALERT: High contagion outbreak of {req.disease_name} reported within {req.radius_km}km. Take preventative measures immediately."
    }


@app.post("/api/farms/{farm_id}/status", tags=["Farms & Containment"])
def update_farm_status(farm_id: str, req: FarmStatusRequest):
    """
    Day 3 Epidemiologic farm status update pipeline:
    Allows local containment monitoring by updating state values (Healthy -> Infected -> Recovered).
    """
    valid_states = {"Healthy", "Infected", "Recovered"}
    if req.status not in valid_states:
        raise HTTPException(status_code=422, detail=f"Invalid status '{req.status}'. Must be one of: {valid_states}")

    _farm_status_store[farm_id] = req.status
    return {
        "farm_id": farm_id,
        "status": req.status,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }

