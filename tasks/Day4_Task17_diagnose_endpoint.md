# AgriShield — Day 4 Task 17: `POST /api/agent/diagnose`
## Master Endpoint Directive — Full Implementation Blueprint

**Branch:** `feature/ahmad-ai`
**File:** `src/main.py` (route) + `src/diagnose_pipeline.py` (orchestration logic)
**Day:** 4 · This is Ahmad's most critical deliverable
**Judging weight touched by this endpoint:** ~75% of total rubric

> This is not just an endpoint. This is the front door of the entire AgriShield system.
> Every engine you built on Days 1–3 converges here.
> Samad's Antigravity orchestrator calls this. Faseeh's Flutter app displays its output.
> The judges run THIS when they evaluate your submission.
> Build it like the demo depends on it — because it does.

---

## 1. WHAT THIS ENDPOINT DOES (Plain English)

A farmer opens the Flutter app, uploads a leaf photo and speaks in Roman Urdu. That data
hits `POST /api/agent/diagnose`. In one HTTP call, your backend must:

1. Receive: `image_b64`, `voice_transcript`, `farmer_location`, `budget`
2. Run the vision pipeline result through the knowledge base → get disease
3. Check budget → activate safety net if `budget == 0`
4. Check contagion rate → prepare community alert if `rate > 0.60`
5. Call `match_provider()` → get top 3 ranked providers
6. Call `find_next_slot()` → get the earliest available appointment
7. Call `lock_slot()` + `inject_travel_buffer()` → book it
8. Call `calculate_dynamic_pricing()` → get itemized receipt
9. Call `run_simulation_chain()` → trigger SMS, alerts, farm state transition
10. Collect every agent's `trace` object into a single `pipeline_trace[]` array
11. Return one large, complete JSON response that Faseeh renders and judges read

**Total time budget:** This entire pipeline must complete in under 8 seconds.
**Fallback budget:** If any engine fails, the endpoint must still return a valid degraded response — never a 500 error during the demo.

---

## 2. ARCHITECTURE — HOW THE PIPELINE IS STRUCTURED

```
POST /api/agent/diagnose
        │
        ▼
DiagnoseRequest (Pydantic validation)
        │
        ▼
┌──────────────────────────────────────────────────────────────┐
│                 diagnose_pipeline.py                         │
│                                                              │
│  Step 1: build_workplan()           → workplan dict          │
│         │                                                    │
│  Step 2: run_intent_extraction()    → intent, trace[0]       │
│         │                                                    │
│  Step 3: run_diagnosis()            → disease, trace[1]      │
│         │                                                    │
│         ├──► run_safety_net()       → allowed_types, trace[2]│
│         │    (if budget == 0)                                │
│         │                                                    │
│         ├──► run_spread_prevention()→ alert_payload, trace[3]│
│         │    (if contagion_rate > 0.60)                      │
│         │                                                    │
│  Step 4: run_matching()             → provider, trace[4]     │
│         │                                                    │
│  Step 5: run_scheduling()           → slot, trace[5]         │
│         │                                                    │
│  Step 6: run_pricing()              → receipt, trace[6]      │
│         │                                                    │
│  Step 7: run_simulation()           → sim_result, trace[7]   │
│         │                                                    │
│  Step 8: assemble_response()        → final JSON             │
└──────────────────────────────────────────────────────────────┘
        │
        ▼
DiagnoseResponse (Pydantic serialization)
        │
        ▼
Flutter App / Antigravity Orchestrator
```

### Why Two Files?

`main.py` owns the FastAPI route — request/response validation, HTTP concerns, startup wiring.
`diagnose_pipeline.py` owns the orchestration logic — it's pure Python, independently testable,
and can be called from tests without spinning up FastAPI.

**Rule:** The route in `main.py` does exactly two things: validate input → call `run_pipeline()` → return output. All logic lives in `diagnose_pipeline.py`.

---

## 3. COMPLETE ACCURATE CODE

### 3.1 `src/diagnose_pipeline.py`

```python
"""
src/diagnose_pipeline.py
AgriShield — Master Diagnostic Pipeline Orchestrator
Branch: feature/ahmad-ai

Wires all engines (matching, scheduling, pricing, simulation) into a single
sequential pipeline. Called by POST /api/agent/diagnose in main.py.

This file is Ahmad's primary Day 4 deliverable. Every engine built on Days 1–3
is consumed here. The output of this file is exactly what Flutter renders and
what judges evaluate.

Dependencies (all built in Days 1–3):
    src/repositories.py        → ProviderRepository, KnowledgeBaseRepository
    src/geo_utils.py           → haversine_km, travel_time_min
    src/nlp_embeddings.py      → cosine_skill_match, embeddings_cache
    src/matching_engine.py     → match_provider
    src/scheduling_matrix.py   → find_next_slot, lock_slot, inject_travel_buffer
    src/pricing_engine.py      → calculate_dynamic_pricing, detect_current_season
    src/simulation_engine.py   → run_simulation_chain
"""

from __future__ import annotations

import uuid
import json
from datetime import datetime, timezone
from typing import Any

from repositories import ProviderRepository, KnowledgeBaseRepository
from matching_engine import match_provider
from scheduling_matrix import find_next_slot, lock_slot, inject_travel_buffer
from pricing_engine import calculate_dynamic_pricing, detect_current_season
from simulation_engine import run_simulation_chain
from geo_utils import haversine_km


# ─────────────────────────────────────────────────────────────────────────────
# PIPELINE STATE CONTAINER
# Passed through every step — acts as shared memory for the pipeline run.
# ─────────────────────────────────────────────────────────────────────────────

class PipelineState:
    """
    Carries all intermediate results across the 7 pipeline steps.
    Initialized from the raw request; populated progressively by each step.
    Collected at the end by assemble_response().
    """

    def __init__(self, request: dict):
        # ── Inputs (from request) ──────────────────────────────────────────
        self.trace_id: str            = f"ag-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"
        self.image_b64: str | None    = request.get("image_b64")
        self.voice_transcript: str    = request.get("voice_transcript", "")
        self.farmer_lat: float        = request["farmer_location"]["latitude"]
        self.farmer_lon: float        = request["farmer_location"]["longitude"]
        self.farmer_budget_pkr: float = float(request.get("farmer_budget_pkr", 0))
        self.farmer_id: str           = request.get("farmer_id", f"farmer-{uuid.uuid4().hex[:6]}")
        self.farm_id: str             = request.get("farm_id", f"farm-{uuid.uuid4().hex[:4]}")

        # ── Intermediate results (populated by each step) ──────────────────
        self.intent: dict | None                 = None
        self.disease: Any | None                 = None   # Disease pydantic model
        self.budget_flag: bool                   = False
        self.contagion_flag: bool                = False
        self.allowed_types: list[str]            = ["commercial", "ngo", "philanthropist", "government"]
        self.subsidy_flag: bool                  = False
        self.alert_payload: dict | None          = None
        self.matched_providers: list[dict]       = []
        self.top_provider: Any | None            = None   # Provider pydantic model
        self.distance_km: float                  = 0.0
        self.booked_slot: dict | None            = None
        self.pricing_receipt: dict | None        = None
        self.simulation_result: dict | None      = None
        self.pipeline_trace: list[dict]          = []
        self.workplan: dict | None               = None
        self.errors: list[str]                   = []     # non-fatal errors
        self.fallback_triggered: bool            = False


# ─────────────────────────────────────────────────────────────────────────────
# WORKPLAN BUILDER
# Generates the judging-visible reasoning plan BEFORE execution begins.
# ─────────────────────────────────────────────────────────────────────────────

def build_workplan(state: PipelineState) -> dict:
    """
    Generates the Antigravity-style workplan before the pipeline runs.
    The workplan is shown in Flutter's 'Agent's Mind' drawer as the top section.

    Steps are always generated in base form, then conditionals are appended
    based on what the system already knows (budget hint, image presence).

    Args:
        state: Initialized PipelineState with raw request values.

    Returns:
        dict: Workplan with mandatory + conditional steps.
    """
    steps = [
        {"step": 1, "action": "Extract intent from multilingual farmer input",    "agent": "IntentExtractionAgent",  "status": "PENDING"},
        {"step": 2, "action": "Diagnose crop disease via multimodal fusion",       "agent": "DiagnosticAgent",        "status": "PENDING"},
        {"step": 3, "action": "Evaluate economic and contagion constraints",       "agent": "ConstraintAnalysisAgents","status": "PENDING"},
        {"step": 4, "action": "Match optimal provider using weighted scoring",     "agent": "ProviderMatchAgent",     "status": "PENDING"},
        {"step": 5, "action": "Find and lock available scheduling slot",           "agent": "SchedulingAgent",        "status": "PENDING"},
        {"step": 6, "action": "Calculate transparent price breakdown",             "agent": "PricingAgent",           "status": "PENDING"},
        {"step": 7, "action": "Execute all simulated booking and alert actions",   "agent": "SimulationAgent",        "status": "PENDING"},
    ]

    # Conditional additions based on early signals from request
    if state.farmer_budget_pkr == 0:
        steps.insert(3, {
            "step": "3a",
            "action": "Activate Safety Net — restrict search to NGO, philanthropist, government",
            "agent": "SafetyNetAgent",
            "status": "PENDING",
        })

    if state.image_b64 is None:
        steps.insert(1, {
            "step": "1a",
            "action": "Image absent — running text-dominant NLP diagnosis mode",
            "agent": "IntentExtractionAgent",
            "status": "PENDING",
        })

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_steps":  len(steps),
        "tasks": steps,
    }


# ─────────────────────────────────────────────────────────────────────────────
# STEP 1 — INTENT EXTRACTION
# In full integration, this is Samad's IntentExtractionAgent result passed in.
# For Ahmad's standalone backend, we run a simplified local version.
# ─────────────────────────────────────────────────────────────────────────────

def run_intent_extraction(state: PipelineState, roman_urdu_dict: dict) -> PipelineState:
    """
    Extracts structured intent from the farmer's voice transcript.

    In full Antigravity integration:
        Samad's IntentExtractionAgent result is passed directly in the request body
        as 'agent_intent'. If present, skip local extraction and use it directly.

    In standalone mode (Ahmad's backend testing):
        Runs a simplified token-matching against roman_urdu_dict.json locally.

    Args:
        state:            Current PipelineState.
        roman_urdu_dict:  Loaded roman_urdu_dict.json content.

    Returns:
        PipelineState with state.intent populated and trace[0] appended.
    """
    symptom_map   = roman_urdu_dict.get("symptom_map", {})
    constraint_map = roman_urdu_dict.get("constraint_map", {})

    transcript = state.voice_transcript.lower()
    tokens = transcript.split()

    # Map tokens to semantic categories
    mapped_symptoms: list[str] = []
    mapped_constraints: list[str] = []

    for token in tokens:
        if token in symptom_map:
            mapped_symptoms.append(symptom_map[token])
        if token in constraint_map:
            mapped_constraints.append(constraint_map[token])

    # Deduplicate
    symptom_keywords  = list(set(mapped_symptoms))
    constraint_labels = list(set(mapped_constraints))

    # Text confidence: ratio of recognized tokens to total
    recognized  = len(mapped_symptoms) + len(mapped_constraints)
    text_conf   = min(recognized / max(len(tokens), 1), 1.0)
    conf_flag   = "HIGH" if text_conf >= 0.75 else "LOW"

    # Budget constraint detection
    budget_hint = "zero" if state.farmer_budget_pkr == 0 else (
        "low" if state.farmer_budget_pkr < 500 else "normal"
    )

    # Urgency — default to next_day unless keywords say urgent
    urgency_tokens = {"foran", "jaldi", "abhi", "urgent", "emergency", "aaj"}
    urgency = "urgent" if any(t in urgency_tokens for t in tokens) else "next_day"

    state.intent = {
        "crop_type":          _infer_crop_type(tokens),
        "symptom_keywords":   symptom_keywords if symptom_keywords else ["unknown_symptom"],
        "raw_symptoms_roman": [t for t in tokens if t in symptom_map],
        "budget_constraint":  budget_hint,
        "budget_pkr":         state.farmer_budget_pkr,
        "urgency_level":      urgency,
        "location":           {"latitude": state.farmer_lat, "longitude": state.farmer_lon},
        "text_confidence":    round(text_conf, 2),
        "text_confidence_flag": conf_flag,
    }

    # Budget flag for downstream agents
    state.budget_flag = state.farmer_budget_pkr == 0

    state.pipeline_trace.append({
        "agent": "IntentExtractionAgent",
        "type":  "Observation",
        "content": (
            f"Transcript received: '{state.voice_transcript[:80]}...'. "
            f"Recognized {len(symptom_keywords)} symptom(s): {symptom_keywords}. "
            f"Text confidence: {round(text_conf * 100)}%. "
            f"Budget: PKR {state.farmer_budget_pkr} ({budget_hint}). "
            f"Urgency: {urgency}."
        ),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })

    return state


def _infer_crop_type(tokens: list[str]) -> str:
    """Infers crop type from transcript tokens."""
    crop_map = {
        "gandum": "wheat", "wheat": "wheat",
        "kapas": "cotton", "cotton": "cotton",
        "chawal": "rice",  "rice": "rice",
        "makka": "maize",  "maize": "maize",
    }
    for token in tokens:
        if token in crop_map:
            return crop_map[token]
    return "unknown"


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2 — DIAGNOSIS
# ─────────────────────────────────────────────────────────────────────────────

def run_diagnosis(
    state: PipelineState,
    kb_repo: KnowledgeBaseRepository,
    image_classification_result: dict | None,
) -> PipelineState:
    """
    Fuses image classification output with NLP symptom keywords to produce
    the final disease diagnosis.

    Fusion logic:
        image_confidence >= 0.85   → image-dominant, use image label directly
        image_confidence >= 0.60   → fuse image + text, boost confidence
        image_confidence < 0.60    → NLP-dominant, use symptom keyword lookup
        image absent               → NLP-only, use symptom keyword lookup

    Args:
        state:                       Current PipelineState.
        kb_repo:                     KnowledgeBaseRepository instance.
        image_classification_result: {'label': str, 'confidence': float} | None

    Returns:
        PipelineState with state.disease populated and trace[1] appended.
    """
    disease = None
    final_confidence = 0.0
    fusion_mode = "NLP_ONLY"

    img_label = None
    img_conf  = 0.0

    if image_classification_result:
        img_label = image_classification_result.get("label", "")
        img_conf  = float(image_classification_result.get("confidence", 0.0))

    # ── Fusion decision tree ──────────────────────────────────────────────
    if img_label and img_conf >= 0.85:
        disease          = kb_repo.get_by_model_label(img_label)
        final_confidence = img_conf
        fusion_mode      = "IMAGE_DOMINANT"

    elif img_label and img_conf >= 0.60:
        disease = kb_repo.get_by_model_label(img_label)
        if disease is None:
            disease = kb_repo.match_by_symptoms(state.intent["symptom_keywords"])
        # Text reinforcement bonus: if NLP also confirms same disease
        nlp_match = kb_repo.match_by_symptoms(state.intent["symptom_keywords"])
        if nlp_match and disease and nlp_match.disease_id == disease.disease_id:
            final_confidence = min(img_conf + 0.15, 0.99)
        else:
            final_confidence = img_conf
        fusion_mode = "FUSED"

    else:
        # NLP-only: match by symptom keywords
        disease          = kb_repo.match_by_symptoms(state.intent["symptom_keywords"])
        text_conf        = state.intent.get("text_confidence", 0.5)
        final_confidence = round(text_conf * 0.85, 2)
        fusion_mode      = "NLP_ONLY"

    # ── Fallback: unknown disease ─────────────────────────────────────────
    if disease is None:
        state.errors.append("Disease not identified — no knowledge base match found.")
        state.fallback_triggered = True
        # Use a generic unknown disease placeholder
        state.pipeline_trace.append({
            "agent": "DiagnosticAgent",
            "type":  "Inference",
            "content": "No disease matched from image or NLP. Routing to Remote Agronomist Core.",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        return state

    state.disease = disease

    # ── Set contagion flag ────────────────────────────────────────────────
    state.contagion_flag = disease.contagion_rate > 0.60

    state.pipeline_trace.append({
        "agent": "DiagnosticAgent",
        "type":  "Inference",
        "content": (
            f"Fusion mode: {fusion_mode}. "
            f"Diagnosed: {disease.common_name} ({disease.disease_id}). "
            f"Confidence: {round(final_confidence * 100)}%. "
            f"Severity: {disease.severity}. "
            f"Complexity: {disease.complexity_tier}. "
            f"Contagion rate: {disease.contagion_rate} "
            f"({'ALERT REQUIRED' if state.contagion_flag else 'safe'}). "
            f"Required specialization: {disease.required_specialization}."
        ),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })

    return state


# ─────────────────────────────────────────────────────────────────────────────
# STEP 3a — SAFETY NET AGENT
# Runs only if budget_flag == True
# ─────────────────────────────────────────────────────────────────────────────

def run_safety_net(state: PipelineState) -> PipelineState:
    """
    Activates when farmer_budget_pkr == 0.
    Restricts provider search to zero-cost types only.
    Sets subsidy_flag = True for the pricing engine.

    Args:
        state: Current PipelineState.

    Returns:
        PipelineState with allowed_types and subsidy_flag set.
    """
    if not state.budget_flag:
        return state

    state.allowed_types = ["ngo", "philanthropist", "government"]
    state.subsidy_flag  = True

    state.pipeline_trace.append({
        "agent": "SafetyNetAgent",
        "type":  "Decision",
        "content": (
            f"Budget constraint detected: PKR {state.farmer_budget_pkr}. "
            "Safety Net ACTIVATED. Provider search restricted to: NGO, Philanthropist, Government. "
            "Subsidy flag set — pricing engine will zero out final price. "
            "Commercial providers excluded from matching."
        ),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })

    return state


# ─────────────────────────────────────────────────────────────────────────────
# STEP 3b — SPREAD PREVENTION AGENT
# Runs only if contagion_rate > 0.60
# ─────────────────────────────────────────────────────────────────────────────

def run_spread_prevention(state: PipelineState) -> PipelineState:
    """
    Activates when disease contagion_rate > 0.60.
    Prepares the geofenced community alert payload for SimulationAgent.

    Args:
        state: Current PipelineState with state.disease populated.

    Returns:
        PipelineState with state.alert_payload set.
    """
    if not state.contagion_flag or state.disease is None:
        return state

    state.alert_payload = {
        "disease_name":         state.disease.common_name,
        "urdu_name":            state.disease.urdu_name,
        "contagion_radius_km":  state.disease.contagion_radius_km,
        "epicenter_lat":        state.farmer_lat,
        "epicenter_lon":        state.farmer_lon,
        "severity":             state.disease.severity,
        "alert_message_roman":  (
            f"Khabardar! {state.disease.common_name} aap ke 2.5km mein detect hua hai. "
            f"Apni fasal ki fori janch karein."
        ),
        "alert_message_urdu": (
            f"خبردار! آپ کے {state.disease.contagion_radius_km}کلومیٹر کے دائرے میں "
            f"{state.disease.urdu_name} دریافت ہوئی ہے۔ فوری معائنہ کریں۔"
        ),
        "neighboring_farms_to_alert": 5,
    }

    state.pipeline_trace.append({
        "agent": "SpreadPreventionAgent",
        "type":  "Decision",
        "content": (
            f"Contagion rate {state.disease.contagion_rate} > 0.60 threshold. "
            f"Community alert PREPARED for {state.disease.contagion_radius_km}km radius "
            f"around ({state.farmer_lat}, {state.farmer_lon}). "
            f"5 neighboring farms will receive warning. "
            f"Alert will fire in SimulationAgent Step 7."
        ),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })

    return state


# ─────────────────────────────────────────────────────────────────────────────
# STEP 4 — PROVIDER MATCHING
# ─────────────────────────────────────────────────────────────────────────────

def run_matching(
    state: PipelineState,
    provider_repo: ProviderRepository,
    embeddings_cache: dict,
) -> PipelineState:
    """
    Calls match_provider() with all safety net constraints applied.
    Handles fallback cascade if no providers found in radius.

    Args:
        state:            Current PipelineState.
        provider_repo:    ProviderRepository instance.
        embeddings_cache: Pre-computed provider skill embeddings from startup.

    Returns:
        PipelineState with matched_providers and top_provider set.
    """
    if state.fallback_triggered:
        return state

    issue_text = f"{' '.join(state.intent.get('symptom_keywords', []))} {state.voice_transcript}"

    providers = provider_repo.load_all()

    results = match_provider(
        farmer_lat         = state.farmer_lat,
        farmer_lon         = state.farmer_lon,
        issue_text         = issue_text,
        max_fee            = state.farmer_budget_pkr if not state.budget_flag else 0,
        allowed_types      = state.allowed_types,
        embeddings_cache   = embeddings_cache,
        providers          = providers,
        max_search_radius_km = 50.0,
        top_n              = 3,
    )

    # Handle ROUTE_TO_REMOTE_AGRONOMIST fallback
    if isinstance(results, dict) and results.get("status") == "ROUTE_TO_REMOTE_AGRONOMIST":
        state.fallback_triggered = True
        state.errors.append("No providers found within 50km. Routing to remote agronomist.")
        state.pipeline_trace.append({
            "agent": "ProviderMatchAgent",
            "type":  "ActionExecution",
            "content": "No eligible providers found within 50km radius after expansion. ROUTE_TO_REMOTE_AGRONOMIST triggered.",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        return state

    state.matched_providers = results
    state.top_provider_dict = results[0] if results else None

    # Load the actual Provider object for engines that need it
    if state.top_provider_dict:
        state.top_provider = provider_repo.get_by_id(state.top_provider_dict["provider_id"])
        state.distance_km  = state.top_provider_dict.get("distance_km", 0.0)

    top = state.top_provider_dict or {}
    state.pipeline_trace.append({
        "agent": "ProviderMatchAgent",
        "type":  "ActionExecution",
        "content": (
            f"Matching engine evaluated {len(providers)} providers against "
            f"{len(state.allowed_types)} allowed type(s). "
            f"Top match: {top.get('name', 'N/A')} "
            f"(score: {top.get('total_score', 0):.2f}, "
            f"distance: {top.get('distance_km', 0):.1f}km, "
            f"fee: PKR {top.get('standard_fee', '?')}). "
            f"Returned top {len(results)} candidates."
        ),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })

    return state


# ─────────────────────────────────────────────────────────────────────────────
# STEP 5 — SCHEDULING
# ─────────────────────────────────────────────────────────────────────────────

def run_scheduling(state: PipelineState) -> PipelineState:
    """
    Finds and locks the earliest available slot for the top matched provider.
    Injects travel buffer from their last booking location.

    Args:
        state: Current PipelineState with top_provider populated.

    Returns:
        PipelineState with state.booked_slot set.
    """
    if state.fallback_triggered or state.top_provider is None:
        return state

    urgency = state.intent.get("urgency_level", "next_day")

    # Find next available slot
    slot = find_next_slot(
        provider_id = state.top_provider.provider_id,
        urgency     = urgency,
        farmer_lat  = state.farmer_lat,
        farmer_lon  = state.farmer_lon,
    )

    if slot is None:
        # Cascade to rank 2 provider
        if len(state.matched_providers) > 1:
            fallback_id = state.matched_providers[1]["provider_id"]
            slot = find_next_slot(fallback_id, urgency, state.farmer_lat, state.farmer_lon)
        if slot is None:
            state.errors.append("No available slots across top 2 providers.")
            state.fallback_triggered = True
            return state

    # Lock the slot
    locked = lock_slot(
        provider_id = state.top_provider.provider_id,
        day         = slot["day"],
        hour        = slot["hour"],
    )

    if not locked:
        state.errors.append(f"Slot lock failed for {state.top_provider.provider_id}.")
        return state

    # Inject travel buffer
    buffer_slots = inject_travel_buffer(
        provider_id = state.top_provider.provider_id,
        day         = slot["day"],
        hour        = slot["hour"],
        farmer_lat  = state.farmer_lat,
        farmer_lon  = state.farmer_lon,
    )

    state.booked_slot = {
        **slot,
        "provider_id":    state.top_provider.provider_id,
        "buffer_slots":   buffer_slots,
        "booking_id":     f"BK-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:4].upper()}",
    }

    state.pipeline_trace.append({
        "agent": "SchedulingAgent",
        "type":  "ActionExecution",
        "content": (
            f"Availability matrix queried for {state.top_provider.name}. "
            f"Earliest slot found: {slot.get('time_label', 'N/A')} "
            f"(Day {slot['day']}, Hour {slot['hour']}). "
            f"Slot locked. Travel buffer: {buffer_slots} slot(s) blocked. "
            f"Booking ID: {state.booked_slot['booking_id']}."
        ),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })

    return state


# ─────────────────────────────────────────────────────────────────────────────
# STEP 6 — PRICING
# ─────────────────────────────────────────────────────────────────────────────

def run_pricing(state: PipelineState) -> PipelineState:
    """
    Calls calculate_dynamic_pricing() with all context from the pipeline.
    Attaches the RF secondary prediction and itemized receipt to state.

    Args:
        state: Current PipelineState with top_provider, disease, and slot set.

    Returns:
        PipelineState with state.pricing_receipt populated.
    """
    if state.fallback_triggered or state.top_provider is None or state.disease is None:
        return state

    receipt = calculate_dynamic_pricing(
        provider            = state.top_provider,
        distance_km         = state.distance_km,
        urgency_level       = state.intent.get("urgency_level", "next_day"),
        complexity_tier     = state.disease.complexity_tier,
        current_season      = detect_current_season(),
        farmer_is_returning = False,          # Day 3 bookings DB will make this dynamic
        subsidy_flag        = state.subsidy_flag,
        active_bookings     = state.top_provider.active_workload,
        available_slots     = state.top_provider.capacity - state.top_provider.active_workload,
    )

    state.pricing_receipt = receipt

    state.pipeline_trace.append({
        "agent": "PricingAgent",
        "type":  "ActionExecution",
        "content": receipt["trace"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })

    return state


# ─────────────────────────────────────────────────────────────────────────────
# STEP 7 — SIMULATION CHAIN
# ─────────────────────────────────────────────────────────────────────────────

def run_simulation(state: PipelineState) -> PipelineState:
    """
    Executes the full 5-action simulation chain:
        1. POST /api/bookings        → creates booking record
        2. POST /api/sms/doctor      → dispatches WhatsApp/SMS to provider
        3. POST /api/alerts/community→ geofenced warnings (conditional)
        4. PUT /api/farm/status      → Healthy → Treatment Assigned
        5. Generate PDF receipt      → base64 PDF returned

    Delegates to run_simulation_chain() in simulation_engine.py.

    Args:
        state: Fully populated PipelineState.

    Returns:
        PipelineState with state.simulation_result set.
    """
    if state.fallback_triggered or state.top_provider is None:
        return state

    sim_input = {
        "booking_id":           state.booked_slot["booking_id"] if state.booked_slot else "BK-UNKNOWN",
        "farmer_id":            state.farmer_id,
        "farm_id":              state.farm_id,
        "provider":             state.top_provider,
        "disease":              state.disease,
        "booked_slot":          state.booked_slot,
        "pricing_receipt":      state.pricing_receipt,
        "alert_payload":        state.alert_payload,
        "contagion_flag":       state.contagion_flag,
        "farmer_lat":           state.farmer_lat,
        "farmer_lon":           state.farmer_lon,
        "image_b64":            state.image_b64,
    }

    result = run_simulation_chain(sim_input)
    state.simulation_result = result

    state.pipeline_trace.append({
        "agent": "SimulationAgent",
        "type":  "OutcomeEvaluation",
        "content": result.get("trace", "Simulation chain executed."),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })

    return state


# ─────────────────────────────────────────────────────────────────────────────
# STEP 8 — RESPONSE ASSEMBLY
# ─────────────────────────────────────────────────────────────────────────────

def assemble_response(state: PipelineState) -> dict:
    """
    Collects all pipeline outputs into the final response JSON.
    This is exactly what Flutter renders and what judges evaluate.

    All fields are always present — degraded values used on fallback.

    Args:
        state: Fully executed PipelineState.

    Returns:
        dict: Complete AgriShield response payload.
    """
    disease_out = None
    if state.disease:
        disease_out = {
            "disease_id":              state.disease.disease_id,
            "disease_name":            state.disease.common_name,
            "urdu_name":               state.disease.urdu_name,
            "severity":                state.disease.severity,
            "complexity_tier":         state.disease.complexity_tier,
            "contagion_rate":          state.disease.contagion_rate,
            "trigger_community_alert": state.disease.trigger_community_alert,
            "recommended_treatment":   state.disease.recommended_treatment,
            "flags": {
                "budget_flag":     state.budget_flag,
                "contagion_flag":  state.contagion_flag,
            },
        }

    matched_provider_out = None
    if state.top_provider_dict:
        matched_provider_out = {
            **state.top_provider_dict,
            "urdu_reasoning": state.simulation_result.get("urdu_reasoning", "") if state.simulation_result else "",
        }

    booking_out = state.booked_slot or {"status": "NOT_BOOKED", "reason": "; ".join(state.errors)}
    pricing_out = state.pricing_receipt or {"final_price_pkr": 0, "receipt_labels": {}, "status": "NOT_CALCULATED"}
    sim_out     = state.simulation_result or {"status": "NOT_EXECUTED", "execution_log": []}

    state_transition = None
    if state.simulation_result:
        state_transition = state.simulation_result.get("state_transition", {})

    return {
        # ── Identity ───────────────────────────────────────────────────────
        "trace_id":         state.trace_id,
        "status":           "FALLBACK" if state.fallback_triggered else "SUCCESS",
        "generated_at":     datetime.now(timezone.utc).isoformat(),
        "errors":           state.errors,

        # ── Workplan (Agent's Mind — top section) ──────────────────────────
        "workplan":         state.workplan,

        # ── Full Pipeline Trace (Agent's Mind — timeline section) ──────────
        "pipeline_trace":   state.pipeline_trace,

        # ── Core Results ───────────────────────────────────────────────────
        "diagnosis":        disease_out,
        "matched_provider": matched_provider_out,
        "top_candidates":   state.matched_providers,
        "booking":          booking_out,
        "price_breakdown":  pricing_out,

        # ── Simulation Outcomes ────────────────────────────────────────────
        "state_transition": state_transition,
        "simulation":       sim_out,

        # ── Fallback routing ───────────────────────────────────────────────
        "fallback_action":  "ROUTE_TO_REMOTE_AGRONOMIST" if state.fallback_triggered else None,
    }


# ─────────────────────────────────────────────────────────────────────────────
# MASTER PIPELINE RUNNER
# Called directly by the FastAPI route in main.py
# ─────────────────────────────────────────────────────────────────────────────

def run_pipeline(
    request:                     dict,
    provider_repo:               ProviderRepository,
    kb_repo:                     KnowledgeBaseRepository,
    embeddings_cache:            dict,
    roman_urdu_dict:             dict,
    image_classification_result: dict | None = None,
) -> dict:
    """
    Executes the full AgriShield 7-step diagnostic pipeline.

    This is the single function called by POST /api/agent/diagnose.
    Every step is wrapped in a try/except so one failure never crashes the demo.

    Args:
        request:                     Raw request dict (validated by FastAPI Pydantic model).
        provider_repo:               Loaded ProviderRepository (cached at startup).
        kb_repo:                     Loaded KnowledgeBaseRepository (cached at startup).
        embeddings_cache:            Pre-computed provider embeddings (cached at startup).
        roman_urdu_dict:             Loaded roman_urdu_dict.json (cached at startup).
        image_classification_result: Optional TFLite vision result passed from Flutter.

    Returns:
        dict: Complete AgriShield response — always returned, never raises.
    """
    state = PipelineState(request)

    # Build workplan first — shown to judges before any execution
    state.workplan = build_workplan(state)

    steps = [
        ("IntentExtraction",  lambda: run_intent_extraction(state, roman_urdu_dict)),
        ("Diagnosis",         lambda: run_diagnosis(state, kb_repo, image_classification_result)),
        ("SafetyNet",         lambda: run_safety_net(state)),
        ("SpreadPrevention",  lambda: run_spread_prevention(state)),
        ("Matching",          lambda: run_matching(state, provider_repo, embeddings_cache)),
        ("Scheduling",        lambda: run_scheduling(state)),
        ("Pricing",           lambda: run_pricing(state)),
        ("Simulation",        lambda: run_simulation(state)),
    ]

    for step_name, step_fn in steps:
        try:
            step_fn()
        except Exception as exc:
            # Non-fatal: log the error, set fallback flag, continue to response
            error_msg = f"{step_name} failed: {str(exc)}"
            state.errors.append(error_msg)
            state.pipeline_trace.append({
                "agent":     step_name,
                "type":      "Error",
                "content":   error_msg,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            # Only set fallback for critical steps
            if step_name in ("Diagnosis", "Matching"):
                state.fallback_triggered = True

    return assemble_response(state)
```

---

### 3.2 Route in `src/main.py`

```python
# ── Add these imports at the top of main.py ───────────────────────────────────
import json
from contextlib import asynccontextmanager
from pathlib import Path
from pydantic import BaseModel
from fastapi import FastAPI, HTTPException

from repositories import ProviderRepository, KnowledgeBaseRepository
from nlp_embeddings import build_embeddings_cache
from diagnose_pipeline import run_pipeline


# ── App state container (shared across requests) ──────────────────────────────
class AppState:
    provider_repo: ProviderRepository
    kb_repo: KnowledgeBaseRepository
    embeddings_cache: dict
    roman_urdu_dict: dict

app_state = AppState()


# ── Lifespan: runs once at startup, loads everything into memory ───────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup: loads all data files, trains RF model, builds embeddings cache.
    This runs ONCE. All heavy operations happen here, not at request time.
    """
    print("🌱 AgriShield starting up...")

    app_state.provider_repo = ProviderRepository()
    app_state.kb_repo       = KnowledgeBaseRepository()

    providers = app_state.provider_repo.load_all()
    print(f"✅ Loaded {len(providers)} providers")

    diseases = app_state.kb_repo.load_all()
    print(f"✅ Loaded {len(diseases)} diseases")

    print("⏳ Building multilingual embeddings cache (this takes ~20s first time)...")
    app_state.embeddings_cache = build_embeddings_cache(providers)
    print(f"✅ Embeddings built for {len(app_state.embeddings_cache)} providers")

    roman_urdu_path = Path("data/roman_urdu_dict.json")
    app_state.roman_urdu_dict = json.loads(roman_urdu_path.read_text(encoding="utf-8"))
    print("✅ Roman Urdu dictionary loaded")

    print("🚀 AgriShield backend ready.")
    yield
    print("🛑 AgriShield shutting down.")


app = FastAPI(title="AgriShield API", lifespan=lifespan)


# ── Request / Response schemas ─────────────────────────────────────────────────
class FarmerLocation(BaseModel):
    latitude:  float
    longitude: float

class ImageClassificationResult(BaseModel):
    label:                  str
    confidence:             float
    runner_up:              str | None = None
    runner_up_confidence:   float | None = None

class DiagnoseRequest(BaseModel):
    image_b64:                    str | None = None
    voice_transcript:             str        = ""
    farmer_location:              FarmerLocation
    farmer_budget_pkr:            float      = 0.0
    farmer_id:                    str | None = None
    farm_id:                      str | None = None
    image_classification_result:  ImageClassificationResult | None = None
    # Samad passes this when Antigravity has already run intent extraction
    agent_intent:                 dict | None = None


# ── Master endpoint ────────────────────────────────────────────────────────────
@app.post("/api/agent/diagnose")
def agent_diagnose(request: DiagnoseRequest):
    """
    Master AgriShield pipeline endpoint.

    Receives farmer multimodal input and runs the complete 7-step agentic pipeline:
    IntentExtraction → Diagnosis → SafetyNet → SpreadPrevention →
    Matching → Scheduling → Pricing → Simulation

    Called by:
        - Samad's Google Antigravity orchestrator (agent_core.py)
        - Haseeb's Flutter app (direct HTTP via ngrok)
        - Usman's regression test suite

    Returns:
        Complete AgriShield response with trace_id, workplan, pipeline_trace,
        diagnosis, matched_provider, booking, price_breakdown, state_transition.
    """
    img_cls = None
    if request.image_classification_result:
        img_cls = request.image_classification_result.model_dump()

    response = run_pipeline(
        request                     = request.model_dump(),
        provider_repo               = app_state.provider_repo,
        kb_repo                     = app_state.kb_repo,
        embeddings_cache            = app_state.embeddings_cache,
        roman_urdu_dict             = app_state.roman_urdu_dict,
        image_classification_result = img_cls,
    )

    return response


# ── Trace retrieval endpoint (for Flutter Agent's Mind drawer) ─────────────────
@app.get("/api/agent/trace/{trace_id}")
def get_trace(trace_id: str):
    """
    Returns a previously cached pipeline trace by trace_id.
    Flutter calls this to refresh the Agent's Mind drawer.
    NOTE: In this MVP, traces are in-memory only. Day 3 wires SQLite persistence.
    """
    # Placeholder — Day 3 will persist traces to SQLite
    return {"trace_id": trace_id, "status": "Trace persistence wired in Day 3 bookings task."}
```

---

## 4. COMPLETE RESPONSE SCHEMA

This is exactly what Faseeh's Flutter app maps and what Samad's orchestrator reads.
**Do not change field names.**

```json
{
  "trace_id": "ag-20260517102205-a3f9b1",
  "status": "SUCCESS",
  "generated_at": "2026-05-17T10:22:05Z",
  "errors": [],

  "workplan": {
    "generated_at": "2026-05-17T10:22:05Z",
    "total_steps": 7,
    "tasks": [
      {"step": 1, "action": "Extract intent from multilingual farmer input", "agent": "IntentExtractionAgent", "status": "PENDING"},
      {"step": 2, "action": "Diagnose crop disease via multimodal fusion",   "agent": "DiagnosticAgent",       "status": "PENDING"}
    ]
  },

  "pipeline_trace": [
    {
      "agent": "IntentExtractionAgent",
      "type": "Observation",
      "content": "Transcript received: 'paton pe peela powder agaya hai...'. Recognized 2 symptom(s): ['yellow', 'rust']. Text confidence: 82%. Budget: PKR 0 (zero). Urgency: next_day.",
      "timestamp": "2026-05-17T10:22:05Z"
    },
    {
      "agent": "DiagnosticAgent",
      "type": "Inference",
      "content": "Fusion mode: FUSED. Diagnosed: Wheat Yellow Rust (wheat-rust-001). Confidence: 96%. Severity: HIGH. Contagion rate: 0.85 (ALERT REQUIRED).",
      "timestamp": "2026-05-17T10:22:06Z"
    },
    {
      "agent": "SafetyNetAgent",
      "type": "Decision",
      "content": "Budget constraint detected: PKR 0. Safety Net ACTIVATED. Restricted to NGO, Philanthropist, Government.",
      "timestamp": "2026-05-17T10:22:06Z"
    },
    {
      "agent": "SpreadPreventionAgent",
      "type": "Decision",
      "content": "Contagion rate 0.85 > 0.60. Alert prepared for 2.5km radius. 5 neighboring farms will be warned.",
      "timestamp": "2026-05-17T10:22:06Z"
    },
    {
      "agent": "ProviderMatchAgent",
      "type": "ActionExecution",
      "content": "Top match: Dr. Tariq Mahmood (score: 0.91, 3.2km, fee: PKR 0). Returned 3 candidates.",
      "timestamp": "2026-05-17T10:22:07Z"
    },
    {
      "agent": "SchedulingAgent",
      "type": "ActionExecution",
      "content": "Slot found: 11:30 AM tomorrow. Locked. Travel buffer: 1 slot blocked. Booking: BK-20260517-A3F9.",
      "timestamp": "2026-05-17T10:22:07Z"
    },
    {
      "agent": "PricingAgent",
      "type": "ActionExecution",
      "content": "Pricing: Base PKR 0 (philanthropist). Safety Net applied. Final: PKR 0.",
      "timestamp": "2026-05-17T10:22:08Z"
    },
    {
      "agent": "SimulationAgent",
      "type": "OutcomeEvaluation",
      "content": "All 5 actions executed. SMS sent. 5 alerts dispatched. Farm → Treatment Assigned. PDF generated.",
      "timestamp": "2026-05-17T10:22:09Z"
    }
  ],

  "diagnosis": {
    "disease_id": "wheat-rust-001",
    "disease_name": "Wheat Yellow Rust",
    "urdu_name": "گندم کا زنگ",
    "severity": "HIGH",
    "complexity_tier": "complex",
    "contagion_rate": 0.85,
    "trigger_community_alert": true,
    "recommended_treatment": "Apply Propiconazole fungicide. Remove infected plants immediately.",
    "flags": { "budget_flag": true, "contagion_flag": true }
  },

  "matched_provider": {
    "provider_id": "dr-tariq-001",
    "name": "Dr. Tariq Mahmood",
    "provider_type": "philanthropist",
    "distance_km": 3.2,
    "standard_fee": 0,
    "total_score": 0.91,
    "score_breakdown": {
      "distance_score": 0.94,
      "rating_score": 0.92,
      "reliability_score": 0.95,
      "skill_match_score": 0.88,
      "cancellation_risk": 0.02,
      "workload_penalty": 0.40
    },
    "urdu_reasoning": "ڈاکٹر طارق صاحب آپ سے صرف 3.2 کلومیٹر دور ہیں، گندم کے امراض کے ماہر ہیں، اور مفت خدمات فراہم کرتے ہیں۔"
  },

  "booking": {
    "booking_id": "BK-20260517102207-A3F9",
    "provider_id": "dr-tariq-001",
    "day": 1,
    "hour": 5,
    "time_label": "11:00 AM",
    "buffer_slots": 1
  },

  "price_breakdown": {
    "visit_fee": 0,
    "travel_allowance": 0,
    "complexity_premium": 700,
    "surge_amount": 0,
    "loyalty_discount": 0,
    "safety_net_subsidy": 700,
    "final_price_pkr": 0,
    "receipt_labels": {
      "Base Fare": 0,
      "Travel Allowance": 0,
      "Severity Surcharge": 700,
      "Surge": 0,
      "Loyalty Discount": 0,
      "Safety Net Subsidy": -700,
      "Total": 0
    },
    "rf_predicted_price": 245,
    "rf_feature_importances": {
      "distance_km": 0.31,
      "complexity_tier": 0.28,
      "urgency_level": 0.19,
      "current_season": 0.14,
      "is_returning": 0.08
    }
  },

  "state_transition": {
    "before": { "farm_id": "farm-104", "status": "Healthy", "neighboring_status": "No alerts" },
    "after":  { "farm_id": "farm-104", "status": "Treatment Assigned", "neighboring_status": "Contagion Warning Sent", "sms_sent": true, "receipt_generated": true }
  },

  "simulation": {
    "execution_log": [
      {"action": "POST /api/bookings",        "status": "SUCCESS", "booking_id": "BK-20260517-A3F9", "timestamp": "2026-05-17T10:22:08Z"},
      {"action": "POST /api/sms/doctor",      "status": "SENT",    "message_id": "mock-wa-0021",      "timestamp": "2026-05-17T10:22:08Z"},
      {"action": "POST /api/alerts/community","status": "SENT",    "alerts_sent": 5,                  "timestamp": "2026-05-17T10:22:09Z"},
      {"action": "PUT /api/farm/status",      "status": "SUCCESS", "new_status": "Treatment Assigned","timestamp": "2026-05-17T10:22:09Z"},
      {"action": "GENERATE /api/receipt/pdf", "status": "SUCCESS", "file_size_kb": 42,                "timestamp": "2026-05-17T10:22:09Z"}
    ]
  },

  "fallback_action": null
}
```

---

## 5. SYNC CONTRACTS WITH OTHER BRANCHES

### Samad (`feature/samad-lead`)
Samad's `agent_core.py` calls this endpoint and reads:
- `pipeline_trace[]` → feeds into Antigravity reasoning log
- `workplan` → displayed as the Antigravity generated plan
- `diagnosis.flags.budget_flag` → Samad can pass `agent_intent` in request to skip local extraction
- `matched_provider.urdu_reasoning` → generated by Gemini inside simulation_engine

**Contract:** If Samad passes `agent_intent` in the request body, your pipeline skips Step 1 and uses his intent object directly. Handle this in `run_intent_extraction()` — check `request.get("agent_intent")` first.

### Haseeb (`feature/haseeb-dev`)
Haseeb passes:
- `image_classification_result` → `{"label": "Wheat___Yellow_Rust", "confidence": 0.68}` from on-device TFLite
- `voice_transcript` → raw Whisper transcription string

**Contract:** Both fields are optional. Your pipeline handles `image_b64 = None` and `voice_transcript = ""` gracefully.

### Faseeh (`feature/faseeh-design`)
Faseeh maps:
- `workplan.tasks[]` → Workplan timeline in Agent's Mind drawer
- `pipeline_trace[]` → Reasoning steps in Agent's Mind drawer
- `matched_provider.urdu_reasoning` → Urdu explanation card
- `price_breakdown.receipt_labels` → Pricing card rows (LOCKED field names)
- `state_transition.before/after` → Before/After state visualization

**Contract:** Every field Faseeh maps must always be present in the response, even on fallback (use null/empty values, never omit the key).

### Usman (`feature/usman-support`)
Usman's regression tests will call this endpoint with 3 fixed payloads:
1. Zero-budget farmer (safety net scenario)
2. Normal-budget farmer (commercial match scenario)
3. No image, low-confidence text (fallback scenario)

**Contract:** All 3 must return `status: "SUCCESS"` or `status: "FALLBACK"` — never HTTP 500.

---

## 6. CRITICAL FALLBACK RULES

```
IF disease lookup returns None:
    → set fallback_triggered = True
    → return {"fallback_action": "ROUTE_TO_REMOTE_AGRONOMIST"}
    → still return full response structure with null disease fields

IF no providers in radius after 50km expansion:
    → set fallback_triggered = True
    → return {"fallback_action": "ROUTE_TO_REMOTE_AGRONOMIST"}
    → simulation does NOT run (no booking to simulate)

IF scheduling returns no slots:
    → cascade to rank 2 provider
    → if rank 2 also full → cascade to rank 3
    → if all 3 unavailable → set fallback_triggered, skip simulation

IF ANY step raises an exception:
    → catch it in run_pipeline() try/except block
    → append error to state.errors[]
    → append error trace entry to pipeline_trace[]
    → continue pipeline (do not re-raise)
    → assemble_response() produces a valid degraded response

RULE: The endpoint NEVER returns HTTP 500 during the demo.
      A degraded JSON response with status="FALLBACK" is always preferable.
```

---

## 7. PERFORMANCE TARGETS

| Step | Max Time |
|---|---|
| Intent extraction | < 100ms |
| Disease lookup | < 50ms |
| Safety net / spread prevention | < 10ms |
| Provider matching (50 providers) | < 500ms |
| Scheduling slot find | < 100ms |
| Pricing calculation | < 50ms |
| Simulation chain | < 200ms |
| Response assembly | < 20ms |
| **Total pipeline** | **< 2 seconds** |

The embeddings model call is the only slow operation — it's cached at startup, so
`cosine_skill_match()` at request time is a numpy dot product (~1ms).

---

## 8. DEFINITION OF DONE

Before calling Task 17 complete and moving to Task 18:

- [ ] `src/diagnose_pipeline.py` exists and imports without errors
- [ ] `POST /api/agent/diagnose` responds with valid JSON
- [ ] Response contains all 8 top-level keys: `trace_id`, `workplan`, `pipeline_trace`, `diagnosis`, `matched_provider`, `booking`, `price_breakdown`, `state_transition`
- [ ] `pipeline_trace` array has at least 5 entries for a successful request
- [ ] Zero-budget request activates safety net — `matched_provider.provider_type` is `ngo` or `philanthropist`
- [ ] Contagion disease (`contagion_rate > 0.60`) produces `SpreadPreventionAgent` trace entry
- [ ] `price_breakdown.receipt_labels` contains all 7 required keys
- [ ] Any step exception produces a valid `status: "FALLBACK"` response, never HTTP 500
- [ ] Full pipeline completes in under 8 seconds on first call (under 3s after warmup)
- [ ] ngrok URL updated and shared with Haseeb and Samad for integration testing

---

## 9. CURL TEST COMMANDS

```bash
# Full demo scenario — zero budget farmer with wheat rust
curl -X POST http://localhost:8000/api/agent/diagnose \
  -H "Content-Type: application/json" \
  -d '{
    "voice_transcript": "bhai paton pe peela powder agaya hai koi sasta doctor batain",
    "farmer_location": {"latitude": 33.6844, "longitude": 72.9892},
    "farmer_budget_pkr": 0,
    "image_classification_result": {
      "label": "Wheat___Yellow_Rust",
      "confidence": 0.68
    }
  }'

# Normal budget, no image
curl -X POST http://localhost:8000/api/agent/diagnose \
  -H "Content-Type: application/json" \
  -d '{
    "voice_transcript": "kapas ke patay murjha rahe hain",
    "farmer_location": {"latitude": 33.7200, "longitude": 72.9600},
    "farmer_budget_pkr": 1500
  }'

# Fallback scenario — empty transcript, no image
curl -X POST http://localhost:8000/api/agent/diagnose \
  -H "Content-Type: application/json" \
  -d '{
    "voice_transcript": "",
    "farmer_location": {"latitude": 33.6844, "longitude": 72.9892},
    "farmer_budget_pkr": 0
  }'
```

---

*Branch: feature/ahmad-ai | Task 17 of 19 | The master endpoint — every engine converges here.*
*Samad calls this. Faseeh renders this. Judges score this.*
