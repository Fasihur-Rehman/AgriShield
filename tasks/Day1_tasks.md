# AgriShield — Ahmad's Day 1 Task Breakdown
**Branch:** `feature/ahmad-ai`
**Timeline:** Block 1–2 · 09:00–18:00
**Goal:** Foundation — Server, Schemas & Geo Utils

> ⚠️ Everything on this day is a hard dependency for every other module.
> Do NOT start Day 2 (matching engine, pricing, scheduling) until all 6 tasks below are complete and tested.
> Haseeb cannot connect Flutter until `/api/providers` and `/api/knowledge-base` are live — these are your hard-blocking Day 1 deliverables.

---

## TASK 1 — Scaffold FastAPI Project Structure

**Status:** ✅ Done (confirmed)

**What to do:**
- Create a Python virtual environment inside the project root
- Install core dependencies: `fastapi`, `uvicorn`, `pydantic`
- Set up the folder layout exactly as follows:

```
AgriShield/
├── src/
│   └── main.py          ← FastAPI app entry point
├── data/
│   ├── providers.json
│   └── knowledge_base.json
├── models/
│   └── (TFLite model goes here — Haseeb's domain)
└── requirements.txt
```

- Write `main.py` with a basic FastAPI app instance and a health check route (`GET /`) that returns `{"status": "AgriShield backend is live"}`
- Start the server with `uvicorn src.main:app --reload --port 8000`
- Confirm it starts with zero errors and the health check responds

**Tools / Libraries:**
- `fastapi`
- `uvicorn`
- `pydantic`

**Output / Deliverable:**
- `main.py` running and accessible at `http://localhost:8000`

**Why it matters:**
Every other module — matching, pricing, scheduling, simulation — runs as a FastAPI route on top of this scaffold. Nothing can be built or tested without it.

........................................................................

## TASK 2 — Design and Populate `providers.json` (50 Entries)

**Status:** ✅ Done (confirmed — Ahmad has added additional key/value pairs)

**What to do:**
- Write 50 provider objects inside `data/providers.json`
- Every single object MUST contain all the following fields — missing fields will cause Pydantic validation to crash at startup (which is intentional):

```json
{
  "provider_id": "dr-tariq-001",
  "name": "Dr. Tariq Mahmood",
  "role": "Crop Doctor",
  "provider_type": "philanthropist",
  "skills": ["Wheat Rust", "Cereal Rust Specialization", "Yellow Rust"],
  "specialization_embedding": null,
  "location": {
    "latitude": 33.6844,
    "longitude": 72.9892
  },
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
  "availability_matrix": "[[1,1,0,1,1,1,1,1,1,1,0,0,0,0],[1,1,1,1,0,0,1,1,1,1,1,0,0,0],[1,0,1,1,1,1,0,1,1,0,1,1,0,0],[1,1,1,0,1,1,1,0,1,1,1,1,0,0],[0,1,1,1,1,0,1,1,0,1,1,1,0,0],[1,1,0,1,0,1,1,1,1,0,1,0,0,0],[1,1,1,1,1,1,0,0,1,1,0,1,0,0]]",
  "last_booking_location": {
    "latitude": 33.710,
    "longitude": 72.960
  },
  "last_booking_end_time": "10:00"
}
```

**Provider type mix required across all 50:**
- `"commercial"` — paid crop doctors, pesticide consultants
- `"ngo"` — NGO-affiliated subsidized agronomists
- `"philanthropist"` — volunteer doctors, fee = 0
- `"government"` — government agricultural extension officers

**Availability matrix format:**
- A JSON string (not a nested array directly) containing a 7×14 boolean matrix
- 7 rows = 7 days of the week (Mon–Sun)
- 14 columns = 14 hourly slots from 6:00 AM to 8:00 PM
- `1` = available, `0` = booked/blocked

**Tools / Libraries:**
- None — pure JSON authoring

**Output / Deliverable:**
- `data/providers.json` — valid, complete, 50 entries

**Blocks:**
- Step 9 (matching engine) cannot run without this file

........................................................................

## TASK 3 — Design and Populate `knowledge_base.json` (10 Diseases)

**Status:** ⬜ Not confirmed — verify this is done

**What to do:**
- Write 10 disease records inside `data/knowledge_base.json`
- The required 5 diseases are: Wheat Yellow Rust, Wheat Loose Smut, Cotton Leaf Curl Virus, Cotton Aphids, Rice Blast
- Add 5 more of your choice (e.g. Maize Blight, Sugarcane Red Rot, Tomato Early Blight, Potato Late Blight, Mango Malformation)
- Every object MUST contain all the following fields:

```json
{
  "disease_id": "wheat-rust-001",
  "common_name": "Wheat Yellow Rust",
  "urdu_name": "گندم کا زنگ",
  "roman_urdu_markers": [
    "peela powder",
    "peela rang",
    "zard dhabbay",
    "zang",
    "peeli dhool"
  ],
  "model_class_label": "Wheat___Yellow_Rust",
  "severity": "HIGH",
  "contagion_rate": 0.85,
  "complexity_tier": "complex",
  "required_specialization": "Cereal Rust Specialization",
  "recommended_treatment": "Apply Propiconazole fungicide. Remove infected plants immediately. Do not irrigate for 48 hours.",
  "contagion_radius_km": 2.5,
  "trigger_community_alert": true,
  "source_crops": ["wheat", "barley"]
}
```

**Field rules:**
- `severity` must be one of: `"LOW"`, `"MEDIUM"`, `"HIGH"`
- `complexity_tier` must be one of: `"basic"`, `"intermediate"`, `"complex"`
- `contagion_rate` is a float between 0.0 and 1.0
- `trigger_community_alert` must be `true` if `contagion_rate > 0.60`
- `roman_urdu_markers` must have at least 3 entries — these are what the NLP pipeline matches against farmer voice input

**Tools / Libraries:**
- None — pure JSON authoring

**Output / Deliverable:**
- `data/knowledge_base.json` — valid, complete, 10 entries

**Blocks:**
- Step 7 (DiagnosticAgent disease lookup) cannot run without this file

........................................................................

## TASK 4 — Write Repository Loader Classes (`repositories.py`)

**Status:** ⬜ Not done — START HERE NEXT

**What to do:**
- Create `src/repositories.py`
- This file is the single data access layer for both JSON files
- No other module should ever call `json.load()` directly — they all go through these classes

**Two classes to build:**

### `ProviderRepository`
```
load_all()                              → list[Provider]
get_by_id(provider_id: str)             → Provider | None
filter_by_type(provider_type: str)      → list[Provider]
filter_by_radius(lat, lon, radius_km)   → list[Provider]
```

### `KnowledgeBaseRepository`
```
load_all()                              → list[Disease]
get_by_id(disease_id: str)              → Disease | None
get_by_model_label(label: str)          → Disease | None
match_by_symptoms(symptom_keywords)     → Disease | None
```

**Pydantic models required:**
- `Provider` — maps the full provider object schema from Task 2
- `Disease` — maps the full disease object schema from Task 3
- `availability_matrix` field on Provider should be parsed from its JSON string into `list[list[int]]` on load

**Critical rule — startup validation:**
- Both repositories load their JSON files ONCE at instantiation and cache in memory
- If either JSON file is missing → raise `RuntimeError` with a clear message
- If any single object fails Pydantic validation → raise `RuntimeError` naming which object failed
- This means bad data crashes the server at boot, not silently at runtime during a live demo

**Haversine for `filter_by_radius`:**
Use this formula inline (no external library needed):
```python
import math

def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
```

**Tools / Libraries:**
- `pydantic` (v2)
- `json`, `math`, `pathlib` — stdlib only, no extra installs

**Output / Deliverable:**
- `src/repositories.py` — fully working, with docstrings on every class and method

**Blocks:**
- Step 9 (matching engine) depends on `ProviderRepository`
- Step 10 (pricing engine) depends on `ProviderRepository`
- Step 11 (scheduling matrix) depends on `ProviderRepository`

> 💡 Use the Claude Opus prompt provided separately to generate this file. Feed the output directly into `src/repositories.py`.

........................................................................

## TASK 5 — Build Haversine + Travel Buffer Utility Module (`geo_utils.py`)

**Status:** ⬜ Not done

**What to do:**
- Create `src/geo_utils.py`
- This is a pure utility module — no FastAPI routes, no classes, just three standalone functions
- It will be imported by the matching engine, scheduling matrix, and the SpreadPreventionAgent

**Three functions to write:**

### `haversine_km(lat1, lon1, lat2, lon2) → float`
- Returns straight-line distance in kilometers between two GPS coordinates
- Use the Haversine formula (see Task 4 above for the formula)

### `travel_time_min(distance_km, road_factor=1.3, avg_speed_kmh=35) → float`
- `road_factor` accounts for Pakistan's rural road conditions (1.3 = roads are 30% longer than straight line)
- `avg_speed_kmh` = 35 for rural, can pass 50 for urban
- Formula: `(distance_km × road_factor / avg_speed_kmh) × 60`
- Returns travel time in minutes

### `travel_buffer_slots(travel_min) → int`
- Each scheduling slot = 1 hour (60 minutes)
- Returns how many full 1-hour slots to block as buffer
- Formula: `math.ceil(travel_min / 60)`
- Example: 75 minutes travel → 2 slots blocked

**Test it with this known case before moving on:**
```python
# G-11, Islamabad to G-13, Islamabad
dist = haversine_km(33.6938, 73.0090, 33.6844, 72.9892)
# Expected: ~2.1 km
time = travel_time_min(dist)
# Expected: ~4.7 minutes
slots = travel_buffer_slots(time)
# Expected: 1 slot
print(dist, time, slots)
```

**Tools / Libraries:**
- `math` — stdlib only, zero external dependencies

**Output / Deliverable:**
- `src/geo_utils.py` — three functions, all with docstrings, passes the test above

**Blocks:**
- Step 9 (matching engine — distance score calculation)
- Step 11 (scheduling matrix — travel buffer injection)
- Step 14 (simulation engine — contagion radius neighbor lookup)

........................................................................

## TASK 6 — Expose Base REST Endpoints: `GET /api/providers` and `GET /api/knowledge-base`

**Status:** ⬜ Not done

**What to do:**
- Wire the two repository classes from Task 4 into FastAPI routes in `main.py` (or a separate `src/routes/data_routes.py` file)
- Both endpoints must be live, tested, and accessible via ngrok before Day 1 ends

### `GET /api/providers`

Query parameters (all optional):
- `lat` — farmer latitude (float)
- `lon` — farmer longitude (float)
- `radius_km` — search radius in km (float, default 50)
- `type` — filter by provider_type (string: `commercial | ngo | philanthropist | government`)

Behavior:
- If `lat` + `lon` + `radius_km` are provided → call `filter_by_radius()` first, then optionally `filter_by_type()` on the result
- If only `type` is provided → call `filter_by_type()`
- If no params → return all 50 providers

Response shape:
```json
{
  "count": 12,
  "providers": [ ...provider objects... ]
}
```

### `GET /api/knowledge-base`

No query parameters needed for now. Returns all 10 disease records.

Response shape:
```json
{
  "count": 10,
  "diseases": [ ...disease objects... ]
}
```

**After both endpoints are confirmed working:**
- Start ngrok: `ngrok http 8000`
- Copy the tunnel URL (e.g. `https://agrishield.ngrok-free.app`)
- Send it to **Haseeb immediately** — he needs it for his Day 1 night integration sync with Flutter
- Also send to **Samad** so he can verify the schema matches his orchestrator expectations

**Test commands (run these before sharing the URL):**
```bash
# All providers
curl http://localhost:8000/api/providers

# Providers within 10km of G-13, Islamabad
curl "http://localhost:8000/api/providers?lat=33.6844&lon=72.9892&radius_km=10"

# NGO providers only
curl "http://localhost:8000/api/providers?type=ngo"

# All diseases
curl http://localhost:8000/api/knowledge-base
```

**Tools / Libraries:**
- `ngrok` (for tunneling)
- `fastapi` routing

**Output / Deliverable:**
- 2 endpoints live and responding with correct JSON
- ngrok URL shared with Haseeb and Samad

**Blocks:**
- Haseeb cannot begin Flutter API integration until this is done
- Samad cannot validate his orchestrator schema against real data until this is done

........................................................................

## Day 1 Completion Checklist

Before calling Day 1 done and moving to Day 2 (matching engine), verify every item:

- [ ] `uvicorn src.main:app --reload` starts with zero errors
- [ ] `GET /` returns `{"status": "AgriShield backend is live"}`
- [ ] `data/providers.json` has exactly 50 valid entries, all fields present
- [ ] `data/knowledge_base.json` has exactly 10 valid entries, all fields present
- [ ] `src/repositories.py` exists, both classes load without errors on startup
- [ ] `src/geo_utils.py` exists, G-11 to G-13 test passes
- [ ] `GET /api/providers` responds with all 50 providers
- [ ] `GET /api/providers?lat=33.6844&lon=72.9892&radius_km=10` returns filtered list
- [ ] `GET /api/providers?type=ngo` returns only NGO providers
- [ ] `GET /api/knowledge-base` responds with all 10 diseases
- [ ] ngrok tunnel is running and URL has been shared with Haseeb and Samad

........................................................................

## What Day 2 Depends On (Do Not Skip Day 1 Tasks)

| Day 2 Task | Requires from Day 1 |
|---|---|
| Skill-match embeddings (Step 7) | `providers.json` (skills field) |
| Bayesian rating calculator (Step 8) | `providers.json` (rating, rating_count) |
| Matching engine (Step 9) | `repositories.py`, `geo_utils.py`, `providers.json` |
| Pricing engine (Step 10) | `repositories.py`, `knowledge_base.json` |
| Scheduling matrix (Step 11) | `repositories.py`, `geo_utils.py`, `providers.json` |
| POST /api/match endpoint (Step 12) | All of the above |

*Last updated: 2026-05-17 | Branch: feature/ahmad-ai | AgriShield Hackathon*
