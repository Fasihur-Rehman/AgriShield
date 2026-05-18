# AgriShield — Master Workspace Context
> **Load this file first in every Antigravity session.**
> It gives the agent complete situational awareness of the project, codebase, team, and constraints so it never asks redundant questions or makes misaligned decisions.

---

## 1. Project Identity

| Field | Value |
|---|---|
| **Project Name** | AgriShield (ایگری شیلڈ) |
| **Tagline** | Autonomous Multimodal AI Service Orchestrator for Pakistan's Smallholder Farmers |
| **Hackathon** | #AISeekho 2026 Google Antigravity Hackathon |
| **Primary Challenge** | Challenge 2 — AI Service Orchestrator for the Informal Economy |
| **Secondary Challenge** | Challenge 1 — Content-to-Action Agent (fused into the same system) |
| **Submission Deadline** | 5-day regional MVP qualification window |
| **Repository** | `https://github.com/abdulsamad-codes/AgriShield-Orchestrator.git` |
| **Submission Branch** | `main` (locked, stable, always submission-ready) |
| **Integration Branch** | `dev` (all features merge here first) |

---

## 2. The Problem Being Solved

Pakistan's agricultural sector is 22% of national GDP and employs 37% of the workforce. Smallholder farmers face four compounding crises:

1. **Exploitative intermediaries (Aarthis):** Uncertified pesticide dealers give wrong advice to inflate their own sales, destroying soil health and farmer margins.
2. **Language barrier:** Farmers communicate in **Roman Urdu** (e.g., *"Kapas ke patay pe peela rang agaya hai"*) — no existing platform understands this dialect natively.
3. **Geographic isolation:** Certified "crop doctors" are hours away in cities like Multan, Sargodha, or Faisalabad. Epidemic delays (Cotton Leaf Curl Virus, Wheat Rust) cause total crop failure.
4. **No safety net:** Farmers below the poverty line cannot afford consult fees. There is no automated framework to route them to NGOs, philanthropists, or government aid.

**AgriShield solves all four** via an agentic AI pipeline that speaks Roman Urdu, diagnoses crop disease from photos, matches the best affordable certified provider, and simulates the full booking → dispatch → recovery lifecycle.

---

## 3. Team & Git Branch Mapping

Every agent task must be scoped to the correct branch before generating code or files.

| Member | Branch | Role & Domain |
|---|---|---|
| **Samad (Lead)** | `feature/samad-lead` | Antigravity orchestration logic, agent state loops, system prompts, submission packaging |
| **Faseeh (Design)** | `feature/faseeh-design` | Flutter UI/UX, glassmorphism components, "Agent's Mind" drawer, map views |
| **Haseeb (Dev)** | `feature/haseeb-dev` | Flutter app core, REST API integration, TFLite model loading, Whisper pipeline |
| **Ahmad (AI/ML)** | `feature/ahmad-ai` | FastAPI backend, weighted matching engine, dynamic pricing, scheduling matrix, REST endpoints |
| **Usman (Support)** | `feature/usman-support` | CI pipelines, mock SMS/alert gateways, regression test suites, documentation |

**Git Rule:** Never generate code targeting `main` directly. All code goes to the member's feature branch → PR to `dev` → squash merge to `main` by Samad only.

---

## 4. Full System Architecture

```
Farmer Input (Flutter App)
        │
        ├── Leaf Photo (JPEG/PNG)
        └── Voice/Text (Roman Urdu / Urdu / English)
                │
                ▼
        FastAPI Backend Server  [Ahmad's domain]
                │
        ┌───────┴───────────────────────────────┐
        │                                       │
   ML Vision Module                    NLP/ASR Module
   MobileNetV3 TFLite                  Whisper + Roman Urdu
   PlantVillage dataset                Normalizer
   (Wheat Rust, Cotton LCV,            roman_urdu_dict.json
   Rice Blast, etc.)                   Confidence ≥ 75% gate
        │                                       │
        └───────────────┬───────────────────────┘
                        │
                 Multimodal Fusion Agent
                 (Combines image + text confidence)
                        │
                        ▼
        ╔══════════════════════════════════════╗
        ║   GOOGLE ANTIGRAVITY ORCHESTRATOR   ║  [Samad's domain]
        ║                                      ║
        ║  ┌─────────────────────────────┐     ║
        ║  │  Workplan Generator         │     ║
        ║  │  → Observation              │     ║
        ║  │  → Inference                │     ║
        ║  │  → Decision                 │     ║
        ║  │  → ActionExecution          │     ║
        ║  │  → OutcomeEvaluation        │     ║
        ║  └─────────────────────────────┘     ║
        ║                                      ║
        ║  Sub-Agents:                         ║
        ║  1. DiagnosticAgent                  ║
        ║  2. ConstraintAnalysisAgent          ║
        ║  3. ProviderMatchAgent               ║
        ║  4. SchedulingAgent                  ║
        ║  5. SimulationAgent                  ║
        ║  6. SafetyNetAgent                   ║
        ║  7. SpreadPreventionAgent            ║
        ╚══════════════════════════════════════╝
                        │
        ┌───────────────┼───────────────┐
        ▼               ▼               ▼
  providers.json   knowledge_base.json  availability_matrix
  (50 providers)   (10 diseases)        (7×14 numpy array)
        │
        ▼
  Action Simulation Engine  [Ahmad's domain]
  POST /api/sms/doctor
  POST /api/alerts/community
  UPDATE /api/farm/status
  POST /api/bookings
        │
        ▼
  Flutter UI Output  [Faseeh + Haseeb]
  - Diagnosis card
  - Provider match card + Urdu reasoning
  - Booking receipt (PDF)
  - "Agent's Mind" trace drawer
  - En-route simulation map
```

---

## 5. Data Files & Schemas

### 5.1 `data/providers.json` — 50 registered providers

Each provider object **must** contain all these fields for the matching engine:

```json
{
  "provider_id": "dr-tariq-001",
  "name": "Dr. Tariq Mahmood",
  "role": "Crop Doctor",
  "provider_type": "philanthropist",
  "skills": ["Wheat Rust", "Cereal Rust Specialization", "Yellow Rust"],
  "specialization_embedding": null,
  "location": { "latitude": 33.6844, "longitude": 72.9892 },
  "city": "Islamabad",
  "standard_fee": 0,
  "rating": 4.8,
  "rating_count": 23,
  "rating_bayesian": 4.62,
  "reliability_score": 0.95,
  "cancellation_rate": 0.02,
  "capacity": 5,
  "active_workload": 2,
  "response_time_avg_hr": 2.5,
  "languages": ["urdu", "punjabi"],
  "is_ngo_subsidized": true,
  "availability_matrix": "[[1,1,0,1,1,1,1,1,1,1,0,0,0,0], ...]",
  "last_booking_location": { "latitude": 33.710, "longitude": 72.960 },
  "last_booking_end_time": "10:00"
}
```

**Provider types:** `"commercial"` | `"ngo"` | `"philanthropist"` | `"government"`

### 5.2 `data/knowledge_base.json` — 10 crop diseases

```json
{
  "disease_id": "wheat-rust-001",
  "common_name": "Wheat Yellow Rust",
  "urdu_name": "گندم کا زنگ",
  "roman_urdu_markers": ["peela powder", "peela rang", "zard dhabbay", "zang"],
  "model_class_label": "Wheat___Yellow_Rust",
  "severity": "HIGH",
  "contagion_rate": 0.85,
  "complexity_tier": "complex",
  "required_specialization": "Cereal Rust Specialization",
  "recommended_treatment": "Apply Propiconazole fungicide. Remove infected plants immediately.",
  "contagion_radius_km": 2.5,
  "trigger_community_alert": true,
  "source_crops": ["wheat", "barley"]
}
```

### 5.3 Roman Urdu Normalization Map (`roman_urdu_dict.json`)

```json
{
  "symptom_map": {
    "keera": "pest", "kera": "pest", "keeda": "pest", "keda": "pest",
    "peela": "yellow", "pila": "yellow", "zard": "yellow",
    "patay": "leaf", "patte": "leaf", "pata": "leaf",
    "zang": "rust", "maila": "mold", "surkha": "red_blight",
    "girna": "wilting", "sukna": "drying", "murjhana": "wilting"
  },
  "constraint_map": {
    "sasta": "low_budget", "mahenga": "high_budget",
    "jaldi": "urgent", "abhi": "urgent", "kal": "next_day",
    "paas": "nearby", "free": "philanthropist_required"
  }
}
```

---

## 6. API Contract (FastAPI)

All endpoints live under base URL `https://agrishield.ngrok-free.app` during development.
Flutter app (`feature/haseeb-dev`) consumes all these. Ahmad owns all implementations.

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/agent/diagnose` | Main entry: accepts image + voice/text, returns full agent trace |
| `GET` | `/api/providers` | Returns all 50 providers (filterable by `?lat=&lon=&radius_km=`) |
| `GET` | `/api/providers/available` | Returns providers with open slots in given radius |
| `GET` | `/api/knowledge-base` | Returns all disease records |
| `POST` | `/api/match` | Runs weighted matching, returns top 3 providers + Urdu reasoning |
| `POST` | `/api/book` | Creates booking, blocks slot, returns receipt |
| `POST` | `/api/pricing/quote` | Returns surge-adjusted price breakdown |
| `POST` | `/api/sms/doctor` | Simulates WhatsApp/SMS dispatch to provider |
| `POST` | `/api/alerts/community` | Simulates geofenced alert to neighboring farms |
| `PUT` | `/api/farm/status` | Transitions farm state (Healthy → Infected → Treatment Assigned → Recovered) |
| `GET` | `/api/agent/logs/{trace_id}` | Returns full Antigravity reasoning trace JSON |
| `POST` | `/api/webhooks/cancellation` | Triggers auto-rescheduling on provider cancellation |

### Standard Antigravity Trace Response Schema
Every `/api/agent/diagnose` response **must** return this structure for the "Agent's Mind" drawer:

```json
{
  "trace_id": "ag-2026-XXXX-{disease}-{timestamp}",
  "timestamp": "ISO8601",
  "workplan": {
    "objective": "string",
    "tasks": [
      { "step": 1, "action": "string", "status": "COMPLETED|IN_PROGRESS|PENDING" }
    ]
  },
  "reasoning_steps": [
    { "type": "Observation", "content": "string" },
    { "type": "Inference", "content": "string" },
    { "type": "Decision", "content": "string" },
    { "type": "ActionExecution", "content": "string" },
    { "type": "OutcomeEvaluation", "content": "string" }
  ],
  "diagnosis": {
    "disease": "string",
    "confidence": 0.0,
    "severity": "LOW|MEDIUM|HIGH",
    "complexity_tier": "basic|intermediate|complex",
    "trigger_community_alert": true
  },
  "matched_provider": { },
  "booking": { },
  "price_breakdown": { },
  "farm_state_transition": { "before": "Healthy", "after": "Treatment Assigned" }
}
```

---

## 7. Matching Engine — Scoring Formula

Ahmad's matching algorithm weights (7 factors):

```
Score = (0.30 × distance_score)
      + (0.20 × rating_score)
      + (0.15 × reliability_score)
      + (0.15 × skill_match_score)
      - (0.10 × cancellation_risk)
      - (0.10 × workload_penalty)
```

All inputs normalized to [0, 1] before scoring.

- **distance_score** = `1 - (haversine_km / max_search_radius_km)`
- **rating_score** = Bayesian average / 5.0
- **skill_match_score** = cosine similarity between farmer's issue embedding and provider's specialization embedding (model: `paraphrase-multilingual-MiniLM-L12-v2`)
- **workload_penalty** = `active_workload / capacity`

For **batch requests** (multiple farmers simultaneously), use `scipy.optimize.linear_sum_assignment` (Hungarian algorithm) instead of greedy.

---

## 8. Dynamic Pricing Formula

```
Final Price = visit_fee
            + (distance_km × km_rate)
            + surge_factor
            + complexity_premium
            - loyalty_discount
            - safety_net_subsidy
```

- **surge_factor** = `min(max(demand / supply, 1.0), 3.0) × urgency_factor × season_multiplier`
- **season_multiplier**: `kharif_harvest=1.4`, `rabi_sowing=1.25`, `off_season=0.85`
- **safety_net_subsidy**: Applied when farmer budget = PKR 0 → routes to philanthropist/NGO (fee = 0)
- **complexity_premium**: `basic=0`, `intermediate=+PKR 300`, `complex=+PKR 700`
- Receipt must display: `Base Fare`, `Travel Allowance`, `Severity Surcharge`, `Safety Net Subsidy`

---

## 9. Scheduling Matrix Rules

- Provider availability is a **7×14 boolean numpy array** (7 days × 14 hours from 6AM–8PM)
- Before any booking: query matrix, confirm slot is `True`
- After booking: set slot to `False`
- **Travel buffer injection:** After each booking, calculate travel time from that location to provider's next booking location using Haversine × road_factor (1.3 for Pakistan rural, 1.1 urban). Block the required buffer slots as `False`.
- **Cancellation webhook:** If provider cancels, restore their slot to `True`, find next highest-scoring available provider, auto-book, and notify both parties.
- **30-minute no-show rule:** If provider has not checked in 30 minutes after booking time, auto-cancel, restore slot, trigger rescheduling.

---

## 10. ML Models in Use

| Model | Purpose | Source | Format |
|---|---|---|---|
| MobileNetV3 Small | Crop disease classification from leaf photos | HuggingFace PlantVillage | TFLite (edge, offline-capable) |
| Whisper (small) | Roman Urdu / Urdu voice transcription | OpenAI Whisper | FastAPI endpoint |
| paraphrase-multilingual-MiniLM-L12-v2 | Skill match cosine similarity | HuggingFace sentence-transformers | Python inference |
| Random Forest Regressor | Dynamic price prediction | Trained on mock booking data | sklearn .pkl |

**Confidence gate:** Image classification confidence < 70% AND text confidence < 75% → return clarification dialog to Flutter UI before proceeding.

---

## 11. Tech Stack Reference

| Layer | Technology |
|---|---|
| Backend | Python 3.11+, FastAPI, Uvicorn |
| ML / AI | scikit-learn, scipy, numpy, pandas, TFLite, sentence-transformers |
| LLM Orchestration | Google Antigravity (Gemini 3 Pro primary, Claude Sonnet 4.6 fallback) |
| Frontend | Flutter (Dart), Bloc/Provider state management |
| Data Storage | Local JSON files (`providers.json`, `knowledge_base.json`), SQLite for bookings |
| Voice | Whisper small model via FastAPI |
| Tunneling (dev) | ngrok → `https://agrishield.ngrok-free.app` |
| CI/Testing | GitHub Actions (Usman's domain) |
| Mock APIs | Custom FastAPI routes simulating SMS, WhatsApp, geofence alerts |

---

## 12. Fallback & Robustness Rules

| Failure Scenario | Fallback Action |
|---|---|
| Maps API outage | Use cached bounding box geo-coordinates |
| No providers within radius | Expand radius by 10km increments up to 50km |
| No affordable provider | Route to Remote Agronomist Core (online consultant) |
| Image quality too low (night/blur) | Request retake; use text-only diagnosis |
| Language confidence < 75% | Return clarification dialog: "Do you mean yellow patches or white insects?" |
| Provider cancellation | Auto-reschedule from next ranked provider |
| Provider no-show (30 min) | Auto-cancel, refund, downgrade reliability score, reschedule |

---

## 13. Evaluation Rubric Mapping (What Judges Score)

| Criterion | Weight | How AgriShield Satisfies It |
|---|---|---|
| Google Antigravity Integration | 25% | Antigravity orchestrates ALL agent reasoning, workplan generation, tool calls, and trace logging |
| Agentic Reasoning & Workflow | 20% | 7-agent pipeline: Observe → Infer → Decide → Act → Evaluate. Full JSON trace exposed via API and "Agent's Mind" drawer |
| Matching Quality & Decision Logic | 20% | 7-factor weighted scoring + Hungarian batch algorithm + Urdu explanation of selection |
| Action Simulation & Execution | 15% | Mock SMS, geofenced alerts, farm state transitions, booking receipt PDF |
| Technical Implementation | 10% | FastAPI + Flutter clean architecture, TFLite edge inference, schema validation |
| Innovation & UX | 10% | Roman Urdu voice-first, glassmorphism UI, contagion spread map, "Agent's Mind" live trace |

---

## 14. Key Demo Scenario (Judges Will See This)

**Input:** Farmer uploads wheat leaf photo (yellow lesions) + voice memo: *"Bhai, paton pe peela powder agaya hai, koi sasta doctor batain."*

**Expected full pipeline output:**
1. Vision: `Wheat Yellow Rust (68% confidence)`
2. NLP: Extracted `{symptom: yellow_rust, constraint: low_budget, urgency: normal}`
3. Fusion: Combined confidence → `96%`, severity `HIGH`, contagion `TRIGGERED`
4. Matching: Philanthropist Dr. Tariq Mahmood (3.2km, fee: PKR 0, score: 0.91)
5. Scheduling: 11:30 AM tomorrow, travel buffer injected for Dr. Tariq's prior booking
6. Price: PKR 0 (safety net applied) + PKR 0 travel (philanthropist covers)
7. Simulation: SMS to doctor ✓, geofenced warning to 5 neighboring farms ✓, farm status → `Treatment Assigned` ✓
8. Urdu explanation: *"ڈاکٹر طارق صاحب آپ سے صرف 3.2 کلومیٹر دور ہیں، گندم کے امراض کے ماہر ہیں، اور مفت خدمات فراہم کرتے ہیں۔"*

---

## 15. File Structure Reference

```
AgriShield/
├── data/
│   ├── knowledge_base.json          ← 10 crop diseases
│   └── providers.json               ← 50 providers
├── docs/
│   ├── AgriShield_Project_Execution_Document.md
│   ├── AgriShield_Project_Execution_Document.docx
│   └── Google_Antigravity_Hackathon_Challenges.pdf
├── src/
│   ├── agent_core.py                ← Antigravity orchestrator (Samad)
│   ├── matching_engine.py           ← Weighted scorer + Hungarian (Ahmad)
│   ├── pricing_engine.py            ← Dynamic price calculator (Ahmad)
│   ├── scheduling_matrix.py         ← Availability + travel buffers (Ahmad)
│   ├── simulation_engine.py         ← Mock API triggers (Ahmad)
│   ├── nlp_pipeline.py              ← Roman Urdu normalizer (Haseeb)
│   ├── vision_pipeline.py           ← TFLite inference (Haseeb)
│   ├── main.py                      ← FastAPI app entry point (Ahmad)
│   └── scaffold_data.py             ← Dataset parser scaffold
├── models/
│   └── mobilenetv3_plantvillage.tflite
├── AGRISHIELD_CONTEXT.md            ← THIS FILE
├── AGRISHIELD_AGENTS.md             ← Agent definitions file
├── workspace_context.txt
└── README.md
```

---

*Last updated: 2026-05-17 | Always reload this file at the start of every Antigravity session.*
