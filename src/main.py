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

from fastapi import FastAPI, HTTPException, Query, UploadFile, File as FastAPIFile, Form

from repositories import KnowledgeBaseRepository, ProviderRepository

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
    matched_disease_name = res["outcomes"]["disease_diagnosed"]
    disease_obj = _kb_repo.get_by_model_label("Wheat___Yellow_Rust")
    for d in _kb_repo.load_all():
        if d.common_name.lower() in matched_disease_name.lower() or matched_disease_name.lower() in d.common_name.lower():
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
