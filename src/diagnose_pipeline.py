"""
src/diagnose_pipeline.py
AgriShield — Master Diagnostic Pipeline Orchestrator
Branch: feature/ahmad-ai

Wires all engines into a single sequential pipeline.
Called by POST /api/agent/diagnose in routes/diagnose.py.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from geo_utils import haversine_km

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# PIPELINE STATE CONTAINER
# ─────────────────────────────────────────────────────────────────────────────

class PipelineState:
    """Carries all intermediate results across the 7 pipeline steps."""

    def __init__(self, request: dict):
        self.trace_id: str = f"ag-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"
        self.image_b64: str | None = request.get("image_b64")
        self.voice_transcript: str = request.get("voice_transcript", "")
        self.farmer_lat: float = request["farmer_location"]["latitude"]
        self.farmer_lon: float = request["farmer_location"]["longitude"]
        self.farmer_budget_pkr: float = float(request.get("farmer_budget_pkr", 0))
        self.farmer_id: str = request.get("farmer_id", f"farmer-{uuid.uuid4().hex[:6]}")
        self.farm_id: str = request.get("farm_id", f"farm-{uuid.uuid4().hex[:4]}")

        self.intent: dict | None = None
        self.disease: Any | None = None
        self.budget_flag: bool = False
        self.contagion_flag: bool = False
        self.allowed_types: list[str] = ["commercial", "ngo", "philanthropist", "government"]
        self.subsidy_flag: bool = False
        self.alert_payload: dict | None = None
        self.matched_providers: list[dict] = []
        self.top_provider_dict: dict | None = None
        self.top_provider: Any | None = None
        self.distance_km: float = 0.0
        self.booked_slot: dict | None = None
        self.pricing_receipt: dict | None = None
        self.simulation_result: dict | None = None
        self.pipeline_trace: list[dict] = []
        self.workplan: dict | None = None
        self.errors: list[str] = []
        self.fallback_triggered: bool = False


# ─────────────────────────────────────────────────────────────────────────────
# WORKPLAN BUILDER
# ─────────────────────────────────────────────────────────────────────────────

def build_workplan(state: PipelineState) -> dict:
    steps = [
        {"step": 1, "action": "Extract intent from multilingual farmer input", "agent": "IntentExtractionAgent", "status": "PENDING"},
        {"step": 2, "action": "Diagnose crop disease via multimodal fusion", "agent": "DiagnosticAgent", "status": "PENDING"},
        {"step": 3, "action": "Evaluate economic and contagion constraints", "agent": "ConstraintAnalysisAgents", "status": "PENDING"},
        {"step": 4, "action": "Match optimal provider using weighted scoring", "agent": "ProviderMatchAgent", "status": "PENDING"},
        {"step": 5, "action": "Find and lock available scheduling slot", "agent": "SchedulingAgent", "status": "PENDING"},
        {"step": 6, "action": "Calculate transparent price breakdown", "agent": "PricingAgent", "status": "PENDING"},
        {"step": 7, "action": "Execute all simulated booking and alert actions", "agent": "SimulationAgent", "status": "PENDING"},
    ]
    if state.farmer_budget_pkr == 0:
        steps.insert(3, {"step": "3a", "action": "Activate Safety Net — restrict to NGO, philanthropist, government", "agent": "SafetyNetAgent", "status": "PENDING"})
    if state.image_b64 is None:
        steps.insert(1, {"step": "1a", "action": "Image absent — running text-dominant NLP diagnosis mode", "agent": "IntentExtractionAgent", "status": "PENDING"})
    return {"generated_at": datetime.now(timezone.utc).isoformat(), "total_steps": len(steps), "tasks": steps}


# ─────────────────────────────────────────────────────────────────────────────
# STEP 1 — INTENT EXTRACTION
# ─────────────────────────────────────────────────────────────────────────────

def _infer_crop_type(tokens: list[str]) -> str:
    crop_map = {"gandum": "wheat", "wheat": "wheat", "kapas": "cotton", "cotton": "cotton",
                "chawal": "rice", "rice": "rice", "makka": "maize", "maize": "maize"}
    for t in tokens:
        if t in crop_map:
            return crop_map[t]
    return "unknown"


def run_intent_extraction(state: PipelineState, roman_urdu_dict: dict) -> PipelineState:
    symptom_map = roman_urdu_dict.get("symptom_map", {})
    constraint_map = roman_urdu_dict.get("constraint_map", {})
    transcript = state.voice_transcript.lower()
    tokens = transcript.split()

    mapped_symptoms = [symptom_map[t] for t in tokens if t in symptom_map and symptom_map[t] != ""]
    mapped_constraints = [constraint_map[t] for t in tokens if t in constraint_map and constraint_map[t] != ""]
    symptom_keywords = [s for s in list(set(mapped_symptoms)) if s]
    recognized = len(mapped_symptoms) + len(mapped_constraints)
    text_conf = min(recognized / max(len(tokens), 1), 1.0)

    urgency_tokens = {"foran", "jaldi", "abhi", "urgent", "emergency", "aaj"}
    urgency = "urgent" if any(t in urgency_tokens for t in tokens) else "next_day"
    budget_hint = "zero" if state.farmer_budget_pkr == 0 else ("low" if state.farmer_budget_pkr < 500 else "normal")

    state.intent = {
        "crop_type": _infer_crop_type(tokens),
        "symptom_keywords": symptom_keywords if symptom_keywords else ["unknown_symptom"],
        "raw_symptoms_roman": [t for t in tokens if t in symptom_map and symptom_map[t] != ""],
        "budget_constraint": budget_hint,
        "budget_pkr": state.farmer_budget_pkr,
        "urgency_level": urgency,
        "location": {"latitude": state.farmer_lat, "longitude": state.farmer_lon},
        "text_confidence": round(text_conf, 2),
        "text_confidence_flag": "HIGH" if text_conf >= 0.75 else "LOW",
    }
    state.budget_flag = state.farmer_budget_pkr == 0

    state.pipeline_trace.append({
        "agent": "IntentExtractionAgent", "type": "Observation",
        "content": (f"Transcript: '{state.voice_transcript[:80]}'. "
                    f"Symptoms: {symptom_keywords}. Confidence: {round(text_conf*100)}%. "
                    f"Budget: PKR {state.farmer_budget_pkr} ({budget_hint}). Urgency: {urgency}."),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })
    return state


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2 — DIAGNOSIS
# ─────────────────────────────────────────────────────────────────────────────

def run_diagnosis(state: PipelineState, kb_repo: Any, image_classification_result: dict | None) -> PipelineState:
    disease = None
    final_confidence = 0.0
    fusion_mode = "NLP_ONLY"
    img_label, img_conf = None, 0.0

    if image_classification_result:
        img_label = image_classification_result.get("label", "")
        img_conf = float(image_classification_result.get("confidence", 0.0))

    if img_label and img_conf >= 0.85:
        disease, final_confidence, fusion_mode = kb_repo.get_by_model_label(img_label), img_conf, "IMAGE_DOMINANT"
    elif img_label and img_conf >= 0.60:
        raw_sympts = state.intent.get("raw_symptoms_roman", []) or state.intent["symptom_keywords"]
        disease = kb_repo.get_by_model_label(img_label) or kb_repo.match_by_symptoms(raw_sympts)
        nlp_match = kb_repo.match_by_symptoms(raw_sympts)
        final_confidence = min(img_conf + 0.15, 0.99) if (nlp_match and disease and nlp_match.disease_id == disease.disease_id) else img_conf
        fusion_mode = "FUSED"
    else:
        raw_sympts = state.intent.get("raw_symptoms_roman", []) or state.intent["symptom_keywords"]
        disease = kb_repo.match_by_symptoms(raw_sympts)
        final_confidence = round(state.intent.get("text_confidence", 0.5) * 0.85, 2)
        fusion_mode = "NLP_ONLY"

    if disease is None:
        state.errors.append("Disease not identified — no knowledge base match.")
        state.fallback_triggered = True
        state.pipeline_trace.append({"agent": "DiagnosticAgent", "type": "Inference",
            "content": "No disease matched from image or NLP. Routing to Remote Agronomist Core.",
            "timestamp": datetime.now(timezone.utc).isoformat()})
        return state

    state.disease = disease
    state.contagion_flag = disease.contagion_rate > 0.60
    state.pipeline_trace.append({"agent": "DiagnosticAgent", "type": "Inference",
        "content": (f"Fusion: {fusion_mode}. Diagnosed: {disease.common_name} ({disease.disease_id}). "
                    f"Confidence: {round(final_confidence*100)}%. Severity: {disease.severity}. "
                    f"Contagion: {disease.contagion_rate} ({'ALERT' if state.contagion_flag else 'safe'})."),
        "timestamp": datetime.now(timezone.utc).isoformat()})
    return state


# ─────────────────────────────────────────────────────────────────────────────
# STEP 3a — SAFETY NET
# ─────────────────────────────────────────────────────────────────────────────

def run_safety_net(state: PipelineState) -> PipelineState:
    if not state.budget_flag:
        return state
    state.allowed_types = ["ngo", "philanthropist", "government"]
    state.subsidy_flag = True
    state.pipeline_trace.append({
        "agent": "SafetyNetAgent",
        "type": "Inference",
        "content": "Zero budget declared. Farmer is financially vulnerable. Activating Social Safety Net...",
        "timestamp": datetime.now(timezone.utc).isoformat()
    })
    state.pipeline_trace.append({
        "agent": "SafetyNetAgent",
        "type": "Decision",
        "content": f"Budget PKR {state.farmer_budget_pkr}. Safety Net ACTIVATED. Restricted to NGO, Philanthropist, Government. Subsidy flag set.",
        "timestamp": datetime.now(timezone.utc).isoformat()
    })
    return state


# ─────────────────────────────────────────────────────────────────────────────
# STEP 3b — SPREAD PREVENTION
# ─────────────────────────────────────────────────────────────────────────────

def run_spread_prevention(state: PipelineState) -> PipelineState:
    if not state.contagion_flag or state.disease is None:
        return state
    state.alert_payload = {
        "disease_name": state.disease.common_name, "urdu_name": state.disease.urdu_name,
        "contagion_radius_km": state.disease.contagion_radius_km,
        "epicenter_lat": state.farmer_lat, "epicenter_lon": state.farmer_lon,
        "severity": state.disease.severity, "neighboring_farms_to_alert": 5,
        "alert_message_urdu": (f"خبردار! آپ کے {state.disease.contagion_radius_km}کلومیٹر کے دائرے میں "
                               f"{state.disease.urdu_name} دریافت ہوئی ہے۔ فوری معائنہ کریں۔"),
    }
    state.pipeline_trace.append({"agent": "SpreadPreventionAgent", "type": "Decision",
        "content": (f"Contagion {state.disease.contagion_rate} > 0.60. Alert prepared for "
                    f"{state.disease.contagion_radius_km}km radius. 5 farms warned."),
        "timestamp": datetime.now(timezone.utc).isoformat()})
    return state


# ─────────────────────────────────────────────────────────────────────────────
# STEP 4 — PROVIDER MATCHING
# ─────────────────────────────────────────────────────────────────────────────

async def run_matching(state: PipelineState, providers: list[dict]) -> PipelineState:
    if state.fallback_triggered:
        return state
    from matching_engine import match_provider

    issue_text = f"{' '.join(state.intent.get('symptom_keywords', []))} {state.voice_transcript}"
    constraints = {
        "allowed_provider_types": state.allowed_types,
        "max_fee_pkr": state.farmer_budget_pkr if not state.budget_flag else 0,
        "subsidy_flag": "FULL_SUBSIDY" if state.subsidy_flag else "NONE",
        "fallback_route": "remote_agronomist_core",
    }

    result = await match_provider(
        farmer_lat=state.farmer_lat, farmer_lon=state.farmer_lon,
        farmer_raw_text=issue_text, search_constraints=constraints,
        providers=providers, top_n=3,
    )

    if result.get("status") == "FALLBACK" or not result.get("top_providers"):
        state.fallback_triggered = True
        state.errors.append("No providers found within 50km.")
        state.pipeline_trace.append({"agent": "ProviderMatchAgent", "type": "ActionExecution",
            "content": "No eligible providers found. ROUTE_TO_REMOTE_AGRONOMIST triggered.",
            "timestamp": datetime.now(timezone.utc).isoformat()})
        return state

    state.matched_providers = result["top_providers"]
    state.top_provider_dict = result["top_providers"][0]
    state.distance_km = state.top_provider_dict.get("distance_km", 0.0)

    top = state.top_provider_dict
    state.pipeline_trace.append({"agent": "ProviderMatchAgent", "type": "ActionExecution",
        "content": (f"Evaluated {result.get('pool_size', '?')} providers. "
                    f"Top: {top.get('name', 'N/A')} (score: {top.get('score', 0):.2f}, "
                    f"dist: {top.get('distance_km', 0):.1f}km, fee: PKR {top.get('fee_pkr', '?')}). "
                    f"Returned {len(state.matched_providers)} candidates."),
        "timestamp": datetime.now(timezone.utc).isoformat()})
    return state


# ─────────────────────────────────────────────────────────────────────────────
# STEP 5 — SCHEDULING
# ─────────────────────────────────────────────────────────────────────────────

def run_scheduling(state: PipelineState) -> PipelineState:
    if state.fallback_triggered or state.top_provider_dict is None:
        return state
    from scheduling_matrix import find_next_slot, lock_slot, day_index_to_date, hour_index_to_display

    urgency = state.intent.get("urgency_level", "next_day")
    provider_id = state.top_provider_dict["provider_id"]

    slot = find_next_slot(provider_id=provider_id, urgency=urgency,
                          farmer_lat=state.farmer_lat, farmer_lon=state.farmer_lon)

    # Cascade to rank-2 if needed
    if slot is None and len(state.matched_providers) > 1:
        provider_id = state.matched_providers[1]["provider_id"]
        slot = find_next_slot(provider_id=provider_id, urgency=urgency,
                              farmer_lat=state.farmer_lat, farmer_lon=state.farmer_lon)

    if slot is None:
        state.errors.append("No available slots across top providers.")
        state.fallback_triggered = True
        return state

    day_idx, hour_idx, date_str, time_str = slot
    booking_id = lock_slot(provider_id=provider_id, day_index=day_idx, hour_index=hour_idx,
                           farmer_id=state.farmer_id, farmer_lat=state.farmer_lat, farmer_lon=state.farmer_lon)

    state.booked_slot = {
        "booking_id": booking_id, "provider_id": provider_id,
        "day": day_idx, "hour": hour_idx,
        "date_label": date_str, "time_label": time_str,
    }
    state.pipeline_trace.append({"agent": "SchedulingAgent", "type": "ActionExecution",
        "content": (f"Slot found: {time_str} on {date_str}. Locked. Booking ID: {booking_id}."),
        "timestamp": datetime.now(timezone.utc).isoformat()})
    return state


# ─────────────────────────────────────────────────────────────────────────────
# STEP 6 — PRICING
# ─────────────────────────────────────────────────────────────────────────────

def run_pricing(state: PipelineState) -> PipelineState:
    if state.fallback_triggered or state.top_provider_dict is None or state.disease is None:
        return state
    from pricing_engine import calculate_dynamic_pricing, detect_current_season
    from repositories import ProviderRepository

    # Build a mock provider-like object for the pricing engine
    p = state.top_provider_dict

    class _ProviderProxy:
        def __init__(self, d: dict):
            self.standard_fee = float(d.get("fee_pkr", d.get("standard_fee", 0)))
            self.name = d.get("name", "Unknown")
            self.provider_type = d.get("provider_type", "commercial")

    receipt = calculate_dynamic_pricing(
        provider=_ProviderProxy(p), distance_km=state.distance_km,
        urgency_level=state.intent.get("urgency_level", "next_day"),
        complexity_tier=state.disease.complexity_tier,
        current_season=detect_current_season(),
        farmer_is_returning=False, subsidy_flag=state.subsidy_flag,
        active_bookings=3, available_slots=8,
    )
    state.pricing_receipt = receipt
    state.pipeline_trace.append({"agent": "PricingAgent", "type": "ActionExecution",
        "content": receipt.get("trace", "Pricing calculated."),
        "timestamp": datetime.now(timezone.utc).isoformat()})
    return state


# ─────────────────────────────────────────────────────────────────────────────
# STEP 7 — SIMULATION CHAIN (adapter over individual sim functions)
# ─────────────────────────────────────────────────────────────────────────────

def run_simulation(state: PipelineState, providers: list[dict]) -> PipelineState:
    if state.fallback_triggered or state.top_provider_dict is None:
        return state
    from simulation_engine import (simulate_sms_to_doctor, simulate_community_alert,
                                   simulate_farm_state_transition, generate_pdf_receipt)

    provider_dict = state.top_provider_dict
    booking_id = state.booked_slot["booking_id"] if state.booked_slot else "BK-UNKNOWN"
    date_str = state.booked_slot.get("date_label", "TBD") if state.booked_slot else "TBD"
    time_str = state.booked_slot.get("time_label", "TBD") if state.booked_slot else "TBD"
    disease_name = state.disease.common_name if state.disease else "Crop Disease"

    execution_log = []

    # 1. SMS to doctor
    sms = simulate_sms_to_doctor(
        provider=provider_dict,
        farmer_lat=state.farmer_lat,
        farmer_lon=state.farmer_lon,
        disease_name=disease_name,
        booked_date=date_str,
        booked_time=time_str,
        booking_id=booking_id
    )
    execution_log.append(sms)

    # 2. Community alert (conditional)
    if state.contagion_flag and state.alert_payload:
        alert = simulate_community_alert(
            farmer_lat=state.farmer_lat,
            farmer_lon=state.farmer_lon,
            disease_name=disease_name,
            contagion_radius_km=state.disease.contagion_radius_km if state.disease else 2.5,
            providers=providers
        )
        execution_log.append(alert)

    # 3. Farm state transition
    farm_result = simulate_farm_state_transition(
        farmer_id=state.farmer_id,
        current_state="Healthy"
    )
    execution_log.append(farm_result)

    # 4. PDF receipt
    pdf = generate_pdf_receipt(
        booking_id=booking_id,
        provider=provider_dict,
        farmer_id=state.farmer_id,
        booked_date=date_str,
        booked_time=time_str,
        price_breakdown=state.pricing_receipt if state.pricing_receipt else {},
        disease_name=disease_name
    )
    execution_log.append(pdf)

    before_status = farm_result.get("before", "Healthy")
    after_status = farm_result.get("after", "Treatment Assigned")

    state.simulation_result = {
        "status": "SUCCESS", "execution_log": execution_log,
        "state_transition": {
            "before": {"farm_id": state.farm_id, "status": before_status, "neighboring_status": "No alerts"},
            "after": {"farm_id": state.farm_id, "status": after_status,
                      "neighboring_status": "Contagion Warning Sent" if state.contagion_flag else "No alerts",
                      "sms_sent": True, "receipt_generated": True},
        },
    }
    state.pipeline_trace.append({"agent": "SimulationAgent", "type": "OutcomeEvaluation",
        "content": f"All {len(execution_log)} actions executed. SMS sent. Farm → {after_status}. PDF generated.",
        "timestamp": datetime.now(timezone.utc).isoformat()})
    return state


# ─────────────────────────────────────────────────────────────────────────────
# RESPONSE ASSEMBLY
# ─────────────────────────────────────────────────────────────────────────────

def assemble_response(state: PipelineState) -> dict:
    disease_out = None
    if state.disease:
        disease_out = {
            "disease_id": state.disease.disease_id, "disease_name": state.disease.common_name,
            "urdu_name": state.disease.urdu_name, "severity": state.disease.severity,
            "complexity_tier": state.disease.complexity_tier,
            "contagion_rate": state.disease.contagion_rate,
            "trigger_community_alert": state.disease.trigger_community_alert,
            "recommended_treatment": state.disease.recommended_treatment,
            "flags": {"budget_flag": state.budget_flag, "contagion_flag": state.contagion_flag},
        }

    matched_provider_out = None
    if state.top_provider_dict:
        matched_provider_out = {**state.top_provider_dict,
            "urdu_reasoning": state.top_provider_dict.get("urdu_reasoning", "")}

    booking_out = state.booked_slot or {"status": "NOT_BOOKED", "reason": "; ".join(state.errors)}
    pricing_out = state.pricing_receipt or {"final_price_pkr": 0, "receipt_labels": {}, "status": "NOT_CALCULATED"}
    sim_out = state.simulation_result or {"status": "NOT_EXECUTED", "execution_log": []}
    state_transition = state.simulation_result.get("state_transition", {}) if state.simulation_result else None

    return {
        "trace_id": state.trace_id,
        "status": "FALLBACK" if state.fallback_triggered else "SUCCESS",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "errors": state.errors,
        "workplan": state.workplan,
        "pipeline_trace": state.pipeline_trace,
        "diagnosis": disease_out,
        "matched_provider": matched_provider_out,
        "top_candidates": state.matched_providers,
        "booking": booking_out,
        "price_breakdown": pricing_out,
        "state_transition": state_transition,
        "simulation": sim_out,
        "fallback_action": "ROUTE_TO_REMOTE_AGRONOMIST" if state.fallback_triggered else None,
    }


# ─────────────────────────────────────────────────────────────────────────────
# MASTER PIPELINE RUNNER
# ─────────────────────────────────────────────────────────────────────────────

async def run_pipeline(
    request: dict,
    providers: list[dict],
    kb_repo: Any,
    roman_urdu_dict: dict,
    image_classification_result: dict | None = None,
) -> dict:
    """Execute the full 7-step pipeline. Never raises — always returns valid JSON."""
    state = PipelineState(request)
    state.workplan = build_workplan(state)

    # Synchronous steps
    sync_steps = [
        ("IntentExtraction", lambda: run_intent_extraction(state, roman_urdu_dict)),
        ("Diagnosis", lambda: run_diagnosis(state, kb_repo, image_classification_result)),
        ("SafetyNet", lambda: run_safety_net(state)),
        ("SpreadPrevention", lambda: run_spread_prevention(state)),
    ]

    for step_name, step_fn in sync_steps:
        try:
            step_fn()
        except Exception as exc:
            error_msg = f"{step_name} failed: {exc}"
            state.errors.append(error_msg)
            state.pipeline_trace.append({"agent": step_name, "type": "Error",
                "content": error_msg, "timestamp": datetime.now(timezone.utc).isoformat()})
            if step_name in ("Diagnosis",):
                state.fallback_triggered = True

    # Async step: Matching
    try:
        await run_matching(state, providers)
    except Exception as exc:
        state.errors.append(f"Matching failed: {exc}")
        state.pipeline_trace.append({"agent": "Matching", "type": "Error",
            "content": str(exc), "timestamp": datetime.now(timezone.utc).isoformat()})
        state.fallback_triggered = True

    # Remaining sync steps
    post_steps = [
        ("Scheduling", lambda: run_scheduling(state)),
        ("Pricing", lambda: run_pricing(state)),
        ("Simulation", lambda: run_simulation(state, providers)),
    ]

    for step_name, step_fn in post_steps:
        try:
            step_fn()
        except Exception as exc:
            error_msg = f"{step_name} failed: {exc}"
            state.errors.append(error_msg)
            state.pipeline_trace.append({"agent": step_name, "type": "Error",
                "content": error_msg, "timestamp": datetime.now(timezone.utc).isoformat()})

    return assemble_response(state)
