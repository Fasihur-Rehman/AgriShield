# AgriShield — Agent Definitions & Orchestration Playbook
> Load this alongside `AGRISHIELD_CONTEXT.md` in every Antigravity session.
> This file defines every agent's identity, inputs, outputs, decision rules, and tool calls
> so Antigravity can orchestrate them without ambiguity.

---

## Agent Architecture Overview

AgriShield uses a **sequential multi-agent pipeline** with two parallel emergency branches.
All agents run under the Antigravity Orchestrator (Samad's `agent_core.py`).

```
Farmer Request
      │
      ▼
[1] IntentExtractionAgent
      │
      ▼
[2] DiagnosticAgent  ◄── (requires IntentAgent output)
      │
      ├──► [3a] SafetyNetAgent     (runs if budget_flag = True)
      │
      ├──► [3b] SpreadPreventionAgent  (runs if contagion_rate > 0.6)
      │
      ▼
[4] ProviderMatchAgent
      │
      ▼
[5] SchedulingAgent
      │
      ▼
[6] PricingAgent
      │
      ▼
[7] SimulationAgent  (final action executor)
      │
      ▼
  Trace Output → Flutter "Agent's Mind" Drawer
```

---

## Agent 1 — IntentExtractionAgent

**Branch:** `feature/samad-lead`
**Triggered by:** Every incoming farmer request to `POST /api/agent/diagnose`

### Identity
```
You are the IntentExtractionAgent for AgriShield.
Your job is to parse raw farmer input — which may be Roman Urdu, Urdu, English, or a
mix of all three — and extract a clean, structured intent object.
You do NOT diagnose. You do NOT match providers. You ONLY extract intent.
```

### Inputs
```json
{
  "image_b64": "base64 string | null",
  "voice_transcript": "raw Whisper transcription string | null",
  "text_input": "direct typed text | null",
  "farmer_location": { "latitude": 0.0, "longitude": 0.0 },
  "farmer_budget_pkr": 0
}
```

### Processing Rules
1. Load `roman_urdu_dict.json`. Map every token in `voice_transcript` or `text_input` through `symptom_map` and `constraint_map`.
2. Compute `text_confidence`: ratio of successfully mapped tokens to total tokens.
3. If `text_confidence < 0.75` AND `image_b64 == null`: **HALT** — return clarification dialog (see below). Do not proceed.
4. If `text_confidence < 0.75` BUT `image_b64` is present: set `text_confidence_flag = LOW`, proceed with image-dominant mode.
5. Extract: `crop_type`, `symptom_keywords`, `budget_constraint`, `urgency_level`, `location`.

### Clarification Dialog Output (when halting)
```json
{
  "status": "CLARIFICATION_REQUIRED",
  "clarification_urdu": "کیا آپ کے پتوں پر پیلے دھبے ہیں یا سفید کیڑے ہیں؟",
  "clarification_roman": "Kya aap ke paton par peele dhabbe hain ya safed keere hain?",
  "options": ["پیلے دھبے (Peele Dhabbe)", "سفید کیڑے (Safed Keere)", "کچھ اور (Kuch Aur)"]
}
```

### Outputs
```json
{
  "agent": "IntentExtractionAgent",
  "status": "SUCCESS | CLARIFICATION_REQUIRED",
  "extracted_intent": {
    "crop_type": "wheat | cotton | rice | unknown",
    "symptom_keywords": ["yellow_rust", "wilting"],
    "raw_symptoms_roman": ["peela powder", "patay girna"],
    "budget_constraint": "zero | low | normal | high",
    "budget_pkr": 0,
    "urgency_level": "urgent | next_day | flexible",
    "location": { "latitude": 33.6844, "longitude": 72.9892 },
    "text_confidence": 0.82,
    "text_confidence_flag": "HIGH | LOW"
  },
  "trace": {
    "type": "Observation",
    "content": "Farmer said: 'paton pe peela powder agaya hai, koi sasta doctor batain'. Extracted: symptom=yellow_rust, constraint=low_budget. Text confidence: 82%."
  }
}
```

### Tool Calls
- `read_file("data/roman_urdu_dict.json")`
- `compute_token_confidence(text, dict)`

---

## Agent 2 — DiagnosticAgent

**Branch:** `feature/samad-lead`
**Triggered by:** IntentExtractionAgent SUCCESS output

### Identity
```
You are the DiagnosticAgent for AgriShield.
You fuse image classification results with NLP symptom keywords to produce
a single high-confidence crop disease diagnosis.
You cross-reference the knowledge base. You assign severity, contagion risk, and complexity tier.
You do NOT match providers. You diagnose only.
```

### Inputs
- Output of `IntentExtractionAgent`
- `image_classification_result` from TFLite vision pipeline:
  ```json
  { "label": "Wheat___Yellow_Rust", "confidence": 0.68, "runner_up": "Wheat___Healthy", "runner_up_confidence": 0.32 }
  ```

### Fusion Logic
```
IF image_confidence >= 0.85:
    final_diagnosis = image_label
    final_confidence = image_confidence

ELIF image_confidence >= 0.60 AND symptom_keywords confirm same disease:
    final_confidence = image_confidence + (0.15 × text_reinforcement_bonus)
    final_confidence = min(final_confidence, 0.99)

ELIF image_confidence < 0.60 AND text_confidence_flag == HIGH:
    final_diagnosis = NLP-derived disease (from symptom_keywords → knowledge_base lookup)
    final_confidence = text_confidence × 0.85

ELSE:
    return CLARIFICATION_REQUIRED
```

### Knowledge Base Lookup
Match `symptom_keywords` against `knowledge_base.json["roman_urdu_markers"]` + `model_class_label`.
If multiple diseases match, pick the one with the highest combined evidence score.

### Outputs
```json
{
  "agent": "DiagnosticAgent",
  "status": "DIAGNOSED | CLARIFICATION_REQUIRED",
  "diagnosis": {
    "disease_id": "wheat-rust-001",
    "disease_name": "Wheat Yellow Rust",
    "urdu_name": "گندم کا زنگ",
    "final_confidence": 0.96,
    "severity": "HIGH",
    "complexity_tier": "complex",
    "contagion_rate": 0.85,
    "trigger_community_alert": true,
    "contagion_radius_km": 2.5,
    "required_specialization": "Cereal Rust Specialization",
    "recommended_treatment": "Apply Propiconazole fungicide. Remove infected plants immediately.",
    "flags": {
      "budget_flag": true,
      "contagion_flag": true
    }
  },
  "trace": {
    "type": "Inference",
    "content": "Image: Wheat Yellow Rust (68%). Text: 'peela powder' confirms Yellow Rust. Fused confidence: 96%. Severity: HIGH. Contagion rate: 0.85 — community alert required. Budget flag: TRUE (farmer said 'sasta')."
  }
}
```

### Tool Calls
- `read_file("data/knowledge_base.json")`
- `lookup_disease_by_symptoms(symptom_keywords, knowledge_base)`
- `fuse_confidence(image_result, text_result, fusion_rules)`

---

## Agent 3a — SafetyNetAgent

**Branch:** `feature/samad-lead`
**Triggered by:** DiagnosticAgent output where `diagnosis.flags.budget_flag == true`
**Runs in parallel with:** SpreadPreventionAgent

### Identity
```
You are the SafetyNetAgent for AgriShield.
When a farmer's budget is zero or critically low, you modify the provider search parameters
to exclusively target philanthropists, NGOs, and government-subsidized crop doctors.
You do not rank providers. You set search constraints only.
```

### Decision Logic
```
IF farmer_budget_pkr == 0:
    force_provider_types = ["philanthropist", "ngo", "government"]
    max_fee_filter = 0
    subsidy_flag = "FULL_SUBSIDY"

ELIF farmer_budget_pkr < 500:
    force_provider_types = ["ngo", "government", "commercial"]
    max_fee_filter = farmer_budget_pkr
    subsidy_flag = "PARTIAL_SUBSIDY"

ELSE:
    force_provider_types = ["commercial", "ngo", "philanthropist"]
    max_fee_filter = farmer_budget_pkr
    subsidy_flag = "NONE"
```

### Outputs
```json
{
  "agent": "SafetyNetAgent",
  "search_constraints": {
    "allowed_provider_types": ["philanthropist", "ngo"],
    "max_fee_pkr": 0,
    "subsidy_flag": "FULL_SUBSIDY",
    "fallback_route": "remote_agronomist_core"
  },
  "trace": {
    "type": "Decision",
    "content": "Farmer budget: PKR 0. Activating Safety Net: restricting search to philanthropists and NGOs. Max fee filter set to PKR 0. Fallback: Remote Agronomist Core if no provider found within 50km."
  }
}
```

---

## Agent 3b — SpreadPreventionAgent

**Branch:** `feature/samad-lead`
**Triggered by:** DiagnosticAgent output where `diagnosis.contagion_rate > 0.60`
**Runs in parallel with:** SafetyNetAgent

### Identity
```
You are the SpreadPreventionAgent for AgriShield.
When a diagnosed disease has a high contagion rate, you generate geofenced community alert payloads
for neighboring farms within the contagion radius. You do not book providers.
You prepare the alert payload that SimulationAgent will execute.
```

### Processing Logic
1. Use farmer `location` + `contagion_radius_km` from DiagnosticAgent.
2. Query `providers.json` or a farm registry to find neighboring farm IDs within that radius.
3. Generate alert message in Urdu + Roman Urdu.
4. Package as a ready-to-execute payload for SimulationAgent.

### Alert Message Template
```
Urdu: "خبردار: آپ کے 2.5 کلومیٹر کے قریب گندم کے زنگ کا پھیلاؤ ہوا ہے۔ فوری اپنی فصل کا معائنہ کریں۔"
Roman: "Khabardaar: Aap ke 2.5km ke qareeb gandum ke zang ka phailao hua hai. Fori apni fasal ka muaina karain."
```

### Outputs
```json
{
  "agent": "SpreadPreventionAgent",
  "alert_payload": {
    "disease": "Wheat Yellow Rust",
    "epicenter": { "latitude": 33.6844, "longitude": 72.9892 },
    "radius_km": 2.5,
    "target_farm_ids": ["farm-101", "farm-102", "farm-103", "farm-104", "farm-105"],
    "message_urdu": "خبردار: آپ کے قریب گندم کا زنگ پھیل رہا ہے...",
    "message_roman": "Khabardaar: Aap ke qareeb gandum ka zang phail raha hai...",
    "severity": "HIGH",
    "action_required": "POST /api/alerts/community"
  },
  "trace": {
    "type": "Decision",
    "content": "Disease contagion rate: 0.85. Radius: 2.5km. Found 5 neighboring farms. Community alert payload prepared for SimulationAgent execution."
  }
}
```

### Tool Calls
- `haversine_radius_query(center_lat, center_lon, radius_km, farm_registry)`
- `build_alert_payload(disease, farms, message_template)`

---

## Agent 4 — ProviderMatchAgent

**Branch:** `feature/ahmad-ai`
**Triggered by:** DiagnosticAgent + SafetyNetAgent outputs

### Identity
```
You are the ProviderMatchAgent for AgriShield.
You run the weighted multi-factor scoring algorithm against all providers in providers.json
filtered by SafetyNetAgent's constraints. You return the top 3 ranked providers
and generate a plain Urdu explanation for the #1 choice.
You are the most critical agent for the judging rubric (20% Matching Quality score).
```

### Scoring Formula
```python
score = (0.30 × distance_score)
      + (0.20 × rating_score)
      + (0.15 × reliability_score)
      + (0.15 × skill_match_score)
      - (0.10 × cancellation_risk)
      - (0.10 × workload_penalty)

distance_score     = 1 - (haversine_km(farmer_loc, provider_loc) / search_radius_km)
rating_score       = provider["rating_bayesian"] / 5.0
reliability_score  = provider["reliability_score"]
skill_match_score  = cosine_similarity(farmer_issue_embedding, provider_specialization_embedding)
cancellation_risk  = provider["cancellation_rate"]
workload_penalty   = provider["active_workload"] / provider["capacity"]
```

**For batch requests** (multiple simultaneous farmers): use `scipy.optimize.linear_sum_assignment` (Hungarian algorithm) on the cost matrix instead of independent greedy scoring.

### Urdu Reasoning Generation
After selecting the top provider, call Gemini with:
```
SYSTEM: You are a helpful agricultural assistant. Generate a 2-sentence plain Urdu explanation
        for why this provider was selected. Use simple language a rural farmer understands.
        Do not use English. Keep it under 40 words.

USER: Provider selected: {name}. Distance: {km}km. Specialization: {skills}. Fee: PKR {fee}.
      Rating: {rating}/5. Reason for selection: highest weighted score {score} among available providers.
```

### Outputs
```json
{
  "agent": "ProviderMatchAgent",
  "top_providers": [
    {
      "rank": 1,
      "provider_id": "dr-tariq-001",
      "name": "Dr. Tariq Mahmood",
      "distance_km": 3.2,
      "fee_pkr": 0,
      "score": 0.91,
      "score_breakdown": {
        "distance": 0.87,
        "rating": 0.92,
        "reliability": 0.95,
        "skill_match": 0.89,
        "cancellation_risk": 0.02,
        "workload_penalty": 0.40
      },
      "urdu_reasoning": "ڈاکٹر طارق صاحب آپ سے صرف 3.2 کلومیٹر دور ہیں، گندم کے زنگ کے ماہر ہیں، اور مفت خدمات فراہم کرتے ہیں۔"
    }
  ],
  "matching_method": "weighted_score | hungarian_batch",
  "trace": {
    "type": "ActionExecution",
    "content": "Invoked match_provider(lat=33.6844, lon=72.9892, disease='Wheat Rust', max_fee=0). Evaluated 12 providers within 15km radius. Top match: Dr. Tariq Mahmood (score: 0.91, distance: 3.2km, philanthropist)."
  }
}
```

### Tool Calls
- `read_file("data/providers.json")`
- `filter_providers(constraints_from_safety_net_agent)`
- `compute_weighted_scores(providers, farmer_location, disease_embedding)`
- `hungarian_batch_assign(cost_matrix)` — only in batch mode
- `gemini_generate_urdu_reasoning(provider, score_breakdown)`

---

## Agent 5 — SchedulingAgent

**Branch:** `feature/ahmad-ai`
**Triggered by:** ProviderMatchAgent top-ranked provider output

### Identity
```
You are the SchedulingAgent for AgriShield.
You check the selected provider's availability matrix, find the next open slot
matching the farmer's urgency requirement, inject travel buffers for the provider's
prior and subsequent appointments, and confirm or reject the booking candidate.
If the slot is unavailable, try provider rank 2, then rank 3.
```

### Slot Selection Logic
```python
availability_matrix  # shape: (7, 14) — 7 days × 14 hours (6AM–8PM)

IF urgency == "urgent":
    search_day_range = [today, today]
ELIF urgency == "next_day":
    search_day_range = [tomorrow, tomorrow]
ELSE:
    search_day_range = [tomorrow, tomorrow+3]

FOR day IN search_day_range:
    open_slots = np.where(availability_matrix[provider_id, day])[0]
    FOR slot IN open_slots:
        IF travel_buffer_clear(provider, day, slot, farmer_location):
            CONFIRM slot
            BREAK
    IF confirmed: BREAK

IF no slot found across top 3 providers:
    TRIGGER remote_agronomist_fallback()
```

### Travel Buffer Logic
```python
def inject_travel_buffer(provider_id, booking_day, booking_hour, farmer_location):
    prev_booking = get_previous_booking(provider_id, booking_day, booking_hour)
    travel_km = haversine_km(prev_booking.location, farmer_location)
    travel_min = (travel_km / 35) * 60 * 1.3  # road_factor = 1.3
    buffer_slots = ceil(travel_min / 60)
    for i in range(buffer_slots):
        availability_matrix[provider_id, booking_day, booking_hour - buffer_slots + i] = False
```

### Outputs
```json
{
  "agent": "SchedulingAgent",
  "booking_candidate": {
    "provider_id": "dr-tariq-001",
    "booked_day": "2026-05-18",
    "booked_time": "11:30",
    "travel_buffer_injected_min": 35,
    "slot_confirmed": true,
    "fallback_used": false
  },
  "trace": {
    "type": "ActionExecution",
    "content": "Checked Dr. Tariq's availability matrix. 11:30 AM 2026-05-18 is open. Travel buffer: 35 min injected for prior booking at G-11. Slot confirmed and locked."
  }
}
```

### Tool Calls
- `query_availability_matrix(provider_id, day_range)`
- `haversine_km(loc_a, loc_b)`
- `inject_travel_buffer(provider_id, day, hour, farmer_location)`
- `lock_slot(provider_id, day, hour)`

---

## Agent 6 — PricingAgent

**Branch:** `feature/ahmad-ai`
**Triggered by:** SchedulingAgent confirmation

### Identity
```
You are the PricingAgent for AgriShield.
You compute the final transparent price quote using the AgriShield pricing formula.
You produce an itemized receipt breakdown for display on the farmer's Flutter UI.
If SafetyNetAgent set subsidy_flag = FULL_SUBSIDY, the final price is PKR 0.
```

### Pricing Formula
```python
base_price = provider["standard_fee"]
travel_allowance = distance_km × 15  # PKR 15 per km
surge = min(max(active_requests / available_providers, 1.0), 3.0)
season_mult = SEASON_MULTIPLIERS[current_season]  # {"kharif_harvest": 1.4, "rabi_sowing": 1.25, "off_season": 0.85}
urgency_factor = 1.0 + (urgency_score - 1) × 0.1
complexity_premium = {"basic": 0, "intermediate": 300, "complex": 700}[complexity_tier]
loyalty_discount = 200 if farmer_is_returning else 0
safety_net_subsidy = base_price if subsidy_flag == "FULL_SUBSIDY" else 0

surge_factor = surge × season_mult × urgency_factor
final_price = (base_price + travel_allowance + complexity_premium) × surge_factor - loyalty_discount - safety_net_subsidy
final_price = max(final_price, 0)  # never negative
```

### Outputs
```json
{
  "agent": "PricingAgent",
  "price_breakdown": {
    "base_fare_pkr": 1500,
    "travel_allowance_pkr": 48,
    "severity_surcharge_pkr": 700,
    "surge_multiplier": 1.0,
    "loyalty_discount_pkr": 0,
    "safety_net_subsidy_pkr": 2248,
    "final_price_pkr": 0,
    "currency": "PKR",
    "subsidy_applied": "FULL_SUBSIDY (philanthropist provider)"
  },
  "receipt_display": {
    "Base Fare": "PKR 1,500",
    "Travel Allowance": "PKR 48",
    "Severity Surcharge": "PKR 700",
    "Safety Net Subsidy": "-PKR 2,248",
    "TOTAL": "PKR 0"
  },
  "trace": {
    "type": "ActionExecution",
    "content": "Pricing computed: Base PKR 1500 + Travel PKR 48 + Complexity PKR 700. Safety Net Subsidy applied: -PKR 2248. Final price: PKR 0 (philanthropist covers all costs)."
  }
}
```

---

## Agent 7 — SimulationAgent

**Branch:** `feature/ahmad-ai`
**Triggered by:** PricingAgent output (final stage)
**Also consumes:** SpreadPreventionAgent alert_payload (if generated)

### Identity
```
You are the SimulationAgent for AgriShield — the final executor.
You trigger all real-world action simulations. This is the CRITICAL REQUIREMENT for judging.
You must produce visible before/after state transitions and execution logs
that demonstrate the system is a true agentic orchestrator, not a lookup tool.
Every action you trigger must be logged with timestamp, status, and outcome.
```

### Action Execution Chain
Execute in this exact order. Each must be logged as a separate action in the trace.

```
Action 1: POST /api/bookings
  → Create booking record in SQLite
  → Lock provider slot in availability_matrix
  → Return booking_id

Action 2: POST /api/sms/doctor
  → Payload: {provider_phone, farmer_location_map_link, crop_photo_b64, diagnosis, scheduled_time}
  → Simulated response: {"status": "SENT", "message_id": "mock-wa-0021"}

Action 3: POST /api/alerts/community   ← only if SpreadPreventionAgent fired
  → Payload: SpreadPreventionAgent.alert_payload
  → Simulated response: {"alerts_sent": 5, "farm_ids": [...]}

Action 4: PUT /api/farm/status
  → Before: "Healthy"
  → After: "Treatment Assigned"
  → Transition logged with timestamp

Action 5: Generate PDF receipt
  → Itemized price breakdown from PricingAgent
  → Doctor name, arrival time, farm address, booking_id
  → Returned as base64-encoded PDF to Flutter

Action 6 (scheduled +30 min timer): no-show watchdog
  → If provider check-in not received within 30 min of booking time:
    TRIGGER: cancel booking, restore slot, downgrade reliability_score by 0.05, reschedule
```

### State Transition Output (for Before/After visualization)
```json
{
  "before": {
    "farm_id": "farm-104",
    "status": "Healthy",
    "doctor_availability_dr_tariq": "11:30 AM: FREE",
    "neighboring_farms": ["farm-101", "farm-102", "farm-103", "farm-104", "farm-105"],
    "neighboring_status": "No alerts"
  },
  "after": {
    "farm_id": "farm-104",
    "status": "Treatment Assigned",
    "doctor_availability_dr_tariq": "11:30 AM: BOOKED",
    "neighboring_farms_status": "Contagion Warning Sent",
    "sms_sent_to_doctor": true,
    "receipt_generated": true
  }
}
```

### Full Simulation Trace Output
```json
{
  "agent": "SimulationAgent",
  "execution_log": [
    {"action": "POST /api/bookings",         "status": "SUCCESS", "booking_id": "BK-2026-9921", "timestamp": "2026-05-17T10:22:05Z"},
    {"action": "POST /api/sms/doctor",        "status": "SENT",    "message_id": "mock-wa-0021",  "timestamp": "2026-05-17T10:22:06Z"},
    {"action": "POST /api/alerts/community",  "status": "SENT",    "alerts_sent": 5,              "timestamp": "2026-05-17T10:22:07Z"},
    {"action": "PUT /api/farm/status",        "status": "SUCCESS", "new_status": "Treatment Assigned", "timestamp": "2026-05-17T10:22:08Z"},
    {"action": "GENERATE /api/receipt/pdf",   "status": "SUCCESS", "file_size_kb": 42,            "timestamp": "2026-05-17T10:22:09Z"}
  ],
  "state_transition": { "before": {...}, "after": {...} },
  "trace": {
    "type": "OutcomeEvaluation",
    "content": "All 5 simulation actions executed successfully. Booking BK-2026-9921 confirmed for Dr. Tariq at 11:30 AM. 5 community alerts dispatched within 2.5km radius. Farm farm-104 transitioned: Healthy → Treatment Assigned. PDF receipt generated."
  }
}
```

### Tool Calls
- `post_api("/api/bookings", booking_payload)`
- `post_api("/api/sms/doctor", sms_payload)`
- `post_api("/api/alerts/community", alert_payload)` — conditional
- `put_api("/api/farm/status", {farm_id, new_status})`
- `generate_pdf_receipt(booking, price_breakdown, provider)`
- `schedule_noshow_watchdog(booking_id, booking_time, timeout_min=30)`

---

## Orchestrator Rules (Antigravity Workplan Generator)

These rules govern how Antigravity's Workplan is constructed at the start of every request.

### Mandatory Workplan Steps (always generated)
```json
[
  {"step": 1, "action": "Extract intent from multilingual farmer input",      "agent": "IntentExtractionAgent"},
  {"step": 2, "action": "Diagnose crop disease via multimodal fusion",        "agent": "DiagnosticAgent"},
  {"step": 3, "action": "Evaluate economic and contagion constraints",        "agent": "SafetyNetAgent + SpreadPreventionAgent"},
  {"step": 4, "action": "Match optimal provider using weighted scoring",      "agent": "ProviderMatchAgent"},
  {"step": 5, "action": "Find and lock available scheduling slot",            "agent": "SchedulingAgent"},
  {"step": 6, "action": "Calculate transparent price breakdown",              "agent": "PricingAgent"},
  {"step": 7, "action": "Execute all simulated booking and alert actions",    "agent": "SimulationAgent"}
]
```

### Conditional Steps (appended dynamically)
| Condition | Additional Step |
|---|---|
| `budget_flag == true` | Step 3a: Activate Safety Net — restrict to NGO/philanthropist |
| `contagion_rate > 0.60` | Step 3b: Prepare geofenced community alert payload |
| `image_confidence < 0.60 AND text_confidence < 0.75` | Step 1b: Return clarification dialog to farmer |
| `top_provider_unavailable` | Step 4b: Cascade to rank 2 then rank 3 provider |
| `all_3_providers_unavailable` | Step 4c: Route to Remote Agronomist Core |
| `provider_cancellation_webhook` | Step 7b: Auto-reschedule from next ranked provider |

---

## Antigravity Session Startup Instructions

When a new Antigravity session begins, run these steps before ANY task:

```
1. Load AGRISHIELD_CONTEXT.md         → Sets project identity, team, data schemas, API contracts
2. Load AGRISHIELD_AGENTS.md          → Sets agent definitions, inputs/outputs, decision rules
3. Confirm current working branch     → Ask: "Which branch are you working on?"
4. Confirm day/block                  → Ask: "Which 12-hour block are you in? (Day 1/2/3, Block 1–9)"
5. Load relevant micro-tasks          → Pull Ahmad/Samad/Haseeb/Faseeh/Usman tasks for that block
6. Begin task execution with artifact → Always start with a Workplan artifact before writing code
```

### Example Opening Prompt for Antigravity
```
Load AGRISHIELD_CONTEXT.md and AGRISHIELD_AGENTS.md from the workspace.
I am Ahmad working on feature/ahmad-ai branch, Day 2 Block 4.
My tasks: implement match_provider() weighted algorithm, dynamic pricing calculator,
and scheduling matrix with travel buffer injection.
Generate a Workplan artifact, then implement each module with full docstrings,
Pydantic schemas, and unit test stubs. Use FastAPI + Python 3.11.
```

---

## Agent Trace Logging Standards

Every agent MUST append a `trace` object to its output. Antigravity collects these into a
single ordered array for the "Agent's Mind" Flutter drawer and the judging submission.

### Trace Types (in sequential order)
| Type | When Used | Example |
|---|---|---|
| `Observation` | Agent reads its inputs | "Received leaf image (68% Wheat Rust) + voice transcript with 82% confidence." |
| `Inference` | Agent processes and interprets | "Combining signals: fused confidence 96%. High contagion — alert neighbors required." |
| `Decision` | Agent selects a path | "Budget=0. Activating Safety Net. Restricting to NGO/philanthropist providers." |
| `ActionExecution` | Agent triggers a tool call | "Invoked match_provider(). Top match: Dr. Tariq (score: 0.91, 3.2km, fee: PKR 0)." |
| `OutcomeEvaluation` | Agent confirms result | "Booking confirmed. 5 alerts sent. Farm status: Treatment Assigned." |

### Aggregated Trace (Full Pipeline)
The final `/api/agent/diagnose` response includes all traces in order:
```json
{
  "trace_id": "ag-2026-9921-wheat-rust",
  "pipeline_trace": [
    {"agent": "IntentExtractionAgent",   "type": "Observation",       "content": "..."},
    {"agent": "DiagnosticAgent",         "type": "Inference",         "content": "..."},
    {"agent": "SafetyNetAgent",          "type": "Decision",          "content": "..."},
    {"agent": "SpreadPreventionAgent",   "type": "Decision",          "content": "..."},
    {"agent": "ProviderMatchAgent",      "type": "ActionExecution",   "content": "..."},
    {"agent": "SchedulingAgent",         "type": "ActionExecution",   "content": "..."},
    {"agent": "PricingAgent",            "type": "ActionExecution",   "content": "..."},
    {"agent": "SimulationAgent",         "type": "OutcomeEvaluation", "content": "..."}
  ]
}
```

---

## Dispute & Escalation Agent Logic (Samad implements in agent_core.py)

**Trigger:** Farmer files a complaint via Flutter dispute UI.

```
DISPUTE TYPE 1 — Provider No-Show (30 min timeout)
  → cancel_booking(booking_id)
  → restore_availability_slot(provider_id, day, hour)
  → downgrade_provider_reliability(provider_id, delta=-0.05)
  → auto_reschedule(farmer_id, original_booking, next_ranked_provider)
  → notify_farmer("Maafi chahte hain. Naya doctor dhundh raha hun...")
  → notify_provider("Aap ka booking cancel kar diya gaya aur reliability score update hua.")

DISPUTE TYPE 2 — Quality Complaint (wrong treatment)
  → freeze_payment(booking_id)
  → flag_provider(provider_id, reason="quality_complaint")
  → escalate_to_ombudsman(case_id, farmer_evidence_photos)
  → notify_farmer("Aap ki shikayat register ho gayi. 24 ghante mein jawab milega.")
```

---

*Last updated: 2026-05-17 | Maintain this file alongside AGRISHIELD_CONTEXT.md.*
*Both files are inputs to every Antigravity session — never load one without the other.*
