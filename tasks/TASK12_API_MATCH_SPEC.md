# Task 12 — `POST /api/match` REST Endpoint
## Full Specification, Implementation Guide & Verification Checklist

> **Owner:** Ahmad (ML & Backend Engineer) | Branch: `feature/ahmad-ai`
> **Day:** 2 — End of Day (after Task 9 is tested and passing)
> **Criticality:** 🔴 CRITICAL — this is the **first endpoint Haseeb integrates** on Day 2
> night sync. Without it live on ngrok, Flutter development is blocked. It is also the
> endpoint Samad's `ProviderMatchAgent` calls directly inside the Antigravity orchestration
> loop. Judges see every field in this response through Faseeh's provider card UI and the
> Agent's Mind drawer.
> **Estimated time:** 1–1.5 hours (Task 9 did the heavy lifting — this is the wire-up)
> **File produced:** `src/routes/match.py`

---

## 1. Dependency Map

### Hard Dependencies — All Must Be ✅ Before Starting

| Dependency | Source | Status |
|---|---|---|
| `match_provider()` fully tested | Ahmad Task 9 | Must be ✅ — this endpoint is purely a thin wrapper around it |
| `find_next_slot()` available | Ahmad Task 11 | Must be ✅ — populates `next_available_slot` in response |
| `app.state.providers` enriched | Ahmad Tasks 7, 8, 11 startup | Must run in startup event |
| `app.state.availability_matrix` set | Ahmad Task 11 startup | Must run in startup event |
| FastAPI app (`main.py`) running | Ahmad Task 1 | Server must start cleanly |

### Teammate Coordination (not blocking, but time-sensitive)

| Teammate | What they need from this task | When |
|---|---|---|
| **Haseeb** | Live ngrok URL + endpoint working | Day 2 night sync — non-negotiable |
| **Faseeh** | Final confirmed JSON field names | Day 2 night — schema frozen after this |
| **Samad** | Endpoint URL for `ProviderMatchAgent` tool call config | Day 3 morning |

### Zero Dependency On

| | Reason |
|---|---|
| Haseeb's Whisper / TFLite | NLP and vision run in a separate pipeline |
| Faseeh's Flutter widgets | Frontend consumes this; never produces inputs for it |
| Usman's CI pipeline | Tests are yours to write; CI runs them later |

---

## 2. What This Task Produces

Task 12 is a **thin FastAPI route layer** — it does NOT contain business logic.
All logic lives in Task 9 (`match_provider()`) and Task 11 (`find_next_slot()`).

```
POST /api/match
      │
      ├── Validates request via Pydantic (MatchRequest)
      ├── Builds search_constraints from SafetyNetAgent inputs
      ├── Calls match_provider()          ← Task 9
      ├── Populates next_available_slot   ← Task 11
      ├── Appends formatted trace         ← format_match_trace()
      └── Returns structured JSON response
```

This endpoint is consumed by **3 different callers** — each with slightly different needs:

| Caller | Mode | What they care about |
|---|---|---|
| Haseeb's Flutter app | Direct HTTP POST | `top_providers[]`, `urdu_reasoning`, `next_available_slot`, `fee_pkr` |
| Samad's ProviderMatchAgent | Antigravity tool call | Full response including `trace`, `status`, `matching_method` |
| Samad's agent/diagnose pipeline | Called internally | `top_providers[0]` passed to SchedulingAgent |

One endpoint, one response shape — all three callers read what they need.

---

## 3. Request Schema — Full Specification

```
POST /api/match
Content-Type: application/json
```

### Request Body — `MatchRequest`

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `farmer_lat` | `float` | ✅ Yes | — | Farmer GPS latitude |
| `farmer_lon` | `float` | ✅ Yes | — | Farmer GPS longitude |
| `raw_text` | `str` | ✅ Yes | — | Raw farmer input (Roman Urdu / Urdu / English) |
| `max_fee_pkr` | `int` | No | `999999` | Maximum consultation fee farmer can pay |
| `allowed_provider_types` | `list[str]` | No | all types | From SafetyNetAgent — filters provider pool |
| `urgency` | `str` | No | `"next_day"` | `"urgent"` \| `"next_day"` \| `"flexible"` |
| `farmer_id` | `str` | No | `"guest"` | Farmer identifier for booking records |
| `top_n` | `int` | No | `3` | Number of providers to return (max 5) |

### Validation Rules (Pydantic validators)

```python
farmer_lat:  must be in [-90.0, 90.0]
farmer_lon:  must be in [-180.0, 180.0]
raw_text:    must not be empty string, min length 3 chars
max_fee_pkr: must be >= 0, must be int (not float)
top_n:       must be in [1, 5]
urgency:     must be one of {"urgent", "next_day", "flexible"}
allowed_provider_types: each item must be in
    {"commercial", "ngo", "philanthropist", "government"}
```

### Example Request Bodies

**Budget farmer (zero fee, philanthropist only):**
```json
{
  "farmer_lat": 33.6844,
  "farmer_lon": 72.9892,
  "raw_text": "paton pe peela powder agaya hai, koi sasta doctor batain",
  "max_fee_pkr": 0,
  "allowed_provider_types": ["philanthropist", "ngo"],
  "urgency": "next_day",
  "farmer_id": "farmer-g13-001"
}
```

**Normal farmer (open budget, urgent):**
```json
{
  "farmer_lat": 30.1575,
  "farmer_lon": 71.5249,
  "raw_text": "cotton leaves are turning yellow and curling",
  "max_fee_pkr": 2000,
  "urgency": "urgent",
  "farmer_id": "farmer-multan-042"
}
```

**Batch demo (stress test):**
```json
{
  "farmer_lat": 31.4504,
  "farmer_lon": 73.1350,
  "raw_text": "chawal ki fasal mein kala dhundal agaya",
  "urgency": "flexible"
}
```

---

## 4. Response Schema — Complete Specification

Every field here is final. **Do not rename after Day 2 night sync** — Haseeb's Dart
`fromJson()` and Faseeh's widget tree depend on exact field names.

### Top-Level Response

```json
{
  "status":                 "SUCCESS | FALLBACK",
  "matching_method":        "weighted_score | none",
  "search_radius_km":       15.0,
  "pool_size":              12,
  "top_providers":          [ ... ],
  "text_confidence":        0.83,
  "normalized_farmer_text": "leaf yellow rust low_budget",
  "fallback_route":         null,
  "trace": { ... }
}
```

### `top_providers[]` — Each Provider Object

```json
{
  "rank":               1,
  "provider_id":        "dr-tariq-001",
  "name":               "Dr. Tariq Mahmood",
  "distance_km":        3.2,
  "fee_pkr":            0,
  "provider_type":      "philanthropist",
  "score":              0.91,
  "raw_score":          0.656,
  "score_breakdown": {
    "distance":         0.787,
    "rating":           0.926,
    "reliability":      0.950,
    "skill_match":      0.890,
    "cancellation_risk":0.020,
    "workload_penalty": 0.400,
    "distance_km":      3.2
  },
  "urdu_reasoning":     "ڈاکٹر طارق صاحب آپ سے صرف 3.2 کلومیٹر دور ہیں...",
  "next_available_slot":"11:00 AM",
  "next_available_date":"2026-05-19"
}
```

### Field Type Guarantees for Haseeb's Dart Model

| Field | Python type | Dart type | Notes |
|---|---|---|---|
| `rank` | `int` | `int` | Always 1, 2, or 3 |
| `provider_id` | `str` | `String` | Never null |
| `name` | `str` | `String` | Never null |
| `distance_km` | `float` | `double` | Rounded to 2dp |
| `fee_pkr` | `int` | `int` | NEVER float — use `int(round(...))` |
| `provider_type` | `str` | `String` | One of 4 valid types |
| `score` | `float` | `double` | Normalised display score [0.75, 0.98] |
| `raw_score` | `float` | `double` | Actual composite score |
| `score_breakdown` | `dict` | `ScoreBreakdown` | All fields always present |
| `urdu_reasoning` | `str \| null` | `String?` | Non-null rank 1 only |
| `next_available_slot` | `str \| null` | `String?` | e.g. `"11:00 AM"` or null |
| `next_available_date` | `str \| null` | `String?` | ISO date or null |

### `trace` Object

```json
{
  "agent":   "ProviderMatchAgent",
  "module":  "WeightedMatchingEngine",
  "type":    "ActionExecution",
  "content": "Evaluated 12 providers within 15.0km. Top match: Dr. Tariq Mahmood ...",
  "metadata": {
    "status":           "SUCCESS",
    "matching_method":  "weighted_score",
    "pool_size":        12,
    "search_radius_km": 15.0,
    "top_provider":     "Dr. Tariq Mahmood",
    "top_score":        0.91,
    "text_confidence":  0.83
  }
}
```

### FALLBACK Response (no provider found)

```json
{
  "status":          "FALLBACK",
  "matching_method": "none",
  "search_radius_km":50.0,
  "pool_size":       0,
  "top_providers":   [],
  "fallback_route":  "remote_agronomist_core",
  "trace": {
    "agent":   "ProviderMatchAgent",
    "type":    "Decision",
    "content": "No providers found within 50km. Routed to Remote Agronomist Core."
  }
}
```

---

## 5. Error Response Schema

FastAPI returns these for validation failures. Haseeb must handle all of them.

| HTTP Status | Condition | Response body |
|---|---|---|
| `422 Unprocessable Entity` | Pydantic validation failed | Standard FastAPI validation error JSON |
| `400 Bad Request` | `raw_text` is empty / whitespace only | `{"detail": "raw_text cannot be empty"}` |
| `400 Bad Request` | `max_fee_pkr` is negative | `{"detail": "max_fee_pkr must be >= 0"}` |
| `500 Internal Server Error` | Startup not complete (no `app.state.providers`) | `{"detail": "Server not ready. Try again in a moment."}` |
| `200 OK` with `status: FALLBACK` | No providers in radius | Normal response — NOT a 404 |

**Important:** No provider in radius is NOT a 500. It returns HTTP 200 with
`status: "FALLBACK"`. Haseeb checks `response["status"]`, not HTTP status code,
to decide whether to show the provider card or the fallback screen.

---

## 6. Complete Implementation — `src/routes/match.py`

```python
"""
Task 12 — POST /api/match FastAPI Route
AgriShield | feature/ahmad-ai branch

Thin HTTP wrapper around match_provider() (Task 9) and find_next_slot() (Task 11).
Contains no business logic — all scoring, filtering, and matching lives in Task 9.

Consumed by:
  - Haseeb's Flutter app (direct HTTP)
  - Samad's ProviderMatchAgent (Antigravity tool call)
  - POST /api/agent/diagnose pipeline (internal call)
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from src.matching_engine import match_provider, format_match_trace
from src.scheduling_matrix import find_next_slot

logger = logging.getLogger(__name__)
router = APIRouter(tags=["matching"])

# ─────────────────────────────────────────────
# Request Schema
# ─────────────────────────────────────────────

VALID_PROVIDER_TYPES = {"commercial", "ngo", "philanthropist", "government"}
VALID_URGENCIES      = {"urgent", "next_day", "flexible"}
DEFAULT_PROVIDER_TYPES = ["commercial", "ngo", "philanthropist", "government"]


class MatchRequest(BaseModel):
    """
    Request body for POST /api/match.
    All fields documented in Task 12 spec Section 3.
    """
    farmer_lat:  float = Field(..., ge=-90.0,  le=90.0,
                               description="Farmer GPS latitude")
    farmer_lon:  float = Field(..., ge=-180.0, le=180.0,
                               description="Farmer GPS longitude")
    raw_text:    str   = Field(..., min_length=3,
                               description="Raw farmer input in any language/script")
    max_fee_pkr: int   = Field(default=999999, ge=0,
                               description="Maximum fee farmer can pay (PKR)")
    allowed_provider_types: list[str] = Field(
        default=DEFAULT_PROVIDER_TYPES,
        description="Provider types to include in matching pool"
    )
    urgency:     str   = Field(default="next_day",
                               description="urgent | next_day | flexible")
    farmer_id:   str   = Field(default="guest",
                               description="Farmer identifier for booking records")
    top_n:       int   = Field(default=3, ge=1, le=5,
                               description="Number of providers to return")

    @field_validator("raw_text")
    @classmethod
    def text_not_whitespace(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("raw_text cannot be empty or whitespace only")
        return v.strip()

    @field_validator("urgency")
    @classmethod
    def urgency_valid(cls, v: str) -> str:
        if v not in VALID_URGENCIES:
            raise ValueError(
                f"urgency must be one of {VALID_URGENCIES}, got '{v}'"
            )
        return v

    @field_validator("allowed_provider_types")
    @classmethod
    def types_valid(cls, v: list[str]) -> list[str]:
        invalid = set(v) - VALID_PROVIDER_TYPES
        if invalid:
            raise ValueError(
                f"Invalid provider types: {invalid}. "
                f"Must be subset of {VALID_PROVIDER_TYPES}"
            )
        if not v:
            raise ValueError("allowed_provider_types cannot be empty")
        return v

    model_config = {
        "json_schema_extra": {
            "example": {
                "farmer_lat": 33.6844,
                "farmer_lon": 72.9892,
                "raw_text": "paton pe peela powder agaya hai, koi sasta doctor batain",
                "max_fee_pkr": 0,
                "allowed_provider_types": ["philanthropist", "ngo"],
                "urgency": "next_day",
                "farmer_id": "farmer-g13-001"
            }
        }
    }


# ─────────────────────────────────────────────
# Route Handler
# ─────────────────────────────────────────────

@router.post(
    "/api/match",
    summary="Match farmer request to best available crop doctor",
    description=(
        "Runs the 6-component weighted matching algorithm against all registered "
        "providers, applies SafetyNet budget filtering, generates Urdu reasoning "
        "for the top match, and returns the top-N ranked providers with full "
        "score breakdowns and next available slots."
    ),
    response_description="Top N matched providers with scores, Urdu reasoning, and agent trace",
)
async def api_match(req: MatchRequest, request: Request) -> dict:
    """
    POST /api/match — Core provider matching endpoint.

    Processing steps:
      1. Guard: verify server is ready (providers loaded)
      2. Build search_constraints from request fields
      3. Call match_provider() (Task 9) — async, ~50ms
      4. Populate next_available_slot for each top provider (Task 11)
      5. Append formatted trace for Antigravity Agent's Mind
      6. Return complete response
    """

    # ── Step 1: Server readiness guard ───────────────────────────────────
    if not hasattr(request.app.state, "providers"):
        logger.error("POST /api/match called before startup completed.")
        raise HTTPException(
            status_code=500,
            detail="Server not ready. Startup still in progress. Try again in a moment."
        )

    providers = request.app.state.providers

    # ── Step 2: Build search_constraints ─────────────────────────────────
    #    This is the dict that SafetyNetAgent would produce.
    #    When called directly (not via agent pipeline), we construct it from request.
    search_constraints = {
        "allowed_provider_types": req.allowed_provider_types,
        "max_fee_pkr":            req.max_fee_pkr,
        "subsidy_flag":           "FULL_SUBSIDY" if req.max_fee_pkr == 0 else "NONE",
        "fallback_route":         "remote_agronomist_core",
    }

    logger.info(
        f"POST /api/match | farmer=({req.farmer_lat:.4f},{req.farmer_lon:.4f}) | "
        f"text='{req.raw_text[:50]}' | max_fee={req.max_fee_pkr} | "
        f"urgency={req.urgency} | types={req.allowed_provider_types}"
    )

    # ── Step 3: Run matching engine (Task 9) ──────────────────────────────
    match_result = await match_provider(
        farmer_lat=         req.farmer_lat,
        farmer_lon=         req.farmer_lon,
        farmer_raw_text=    req.raw_text,
        search_constraints= search_constraints,
        providers=          providers,
        top_n=              req.top_n,
    )

    # ── Step 4: Populate next_available_slot (Task 11) ────────────────────
    #    find_next_slot is sync — no await needed
    for provider_result in match_result.get("top_providers", []):
        pid = provider_result["provider_id"]
        slot = find_next_slot(
            provider_id=pid,
            urgency=    req.urgency,
            farmer_lat= req.farmer_lat,
            farmer_lon= req.farmer_lon,
        )
        provider_result["next_available_slot"] = slot[3] if slot else None  # time string
        provider_result["next_available_date"] = slot[2] if slot else None  # date string

    # ── Step 5: Format and attach trace ──────────────────────────────────
    match_result["trace"] = format_match_trace(match_result)

    logger.info(
        f"POST /api/match | status={match_result['status']} | "
        f"pool={match_result.get('pool_size', 0)} | "
        f"top={'None' if not match_result['top_providers'] else match_result['top_providers'][0]['name']}"
    )

    # ── Step 6: Return ────────────────────────────────────────────────────
    return match_result
```

---

## 7. Registering the Router in `main.py`

```python
# main.py — add these lines (do not replace existing content)

from src.routes.match import router as match_router

app.include_router(match_router)
```

That's it. FastAPI auto-discovers all routes registered on `match_router`.
The endpoint becomes live at `POST http://localhost:8000/api/match` immediately.

---

## 8. Haseeb's Dart Integration Contract

This section is the exact handoff document for Haseeb.
Send this to him directly alongside the ngrok URL on Day 2 night sync.

### Dart Model Classes

```dart
// models/match_models.dart

class MatchRequest {
  final double farmerLat;
  final double farmerLon;
  final String rawText;
  final int maxFeePkr;
  final List<String> allowedProviderTypes;
  final String urgency;
  final String farmerId;

  MatchRequest({
    required this.farmerLat,
    required this.farmerLon,
    required this.rawText,
    this.maxFeePkr = 999999,
    this.allowedProviderTypes = const [
      'commercial', 'ngo', 'philanthropist', 'government'
    ],
    this.urgency = 'next_day',
    this.farmerId = 'guest',
  });

  Map<String, dynamic> toJson() => {
    'farmer_lat':             farmerLat,
    'farmer_lon':             farmerLon,
    'raw_text':               rawText,
    'max_fee_pkr':            maxFeePkr,
    'allowed_provider_types': allowedProviderTypes,
    'urgency':                urgency,
    'farmer_id':              farmerId,
  };
}

class ScoreBreakdown {
  final double distance;
  final double rating;
  final double reliability;
  final double skillMatch;
  final double cancellationRisk;
  final double workloadPenalty;
  final double distanceKm;

  ScoreBreakdown.fromJson(Map<String, dynamic> j)
      : distance         = (j['distance']          as num).toDouble(),
        rating           = (j['rating']             as num).toDouble(),
        reliability      = (j['reliability']        as num).toDouble(),
        skillMatch       = (j['skill_match']        as num).toDouble(),
        cancellationRisk = (j['cancellation_risk']  as num).toDouble(),
        workloadPenalty  = (j['workload_penalty']   as num).toDouble(),
        distanceKm       = (j['distance_km']        as num).toDouble();
}

class ProviderResult {
  final int rank;
  final String providerId;
  final String name;
  final double distanceKm;
  final int feePkr;
  final String providerType;
  final double score;
  final double rawScore;
  final ScoreBreakdown scoreBreakdown;
  final String? urduReasoning;
  final String? nextAvailableSlot;
  final String? nextAvailableDate;

  ProviderResult.fromJson(Map<String, dynamic> j)
      : rank              = j['rank']               as int,
        providerId        = j['provider_id']        as String,
        name              = j['name']               as String,
        distanceKm        = (j['distance_km']       as num).toDouble(),
        feePkr            = j['fee_pkr']            as int,
        providerType      = j['provider_type']      as String,
        score             = (j['score']             as num).toDouble(),
        rawScore          = (j['raw_score']         as num).toDouble(),
        scoreBreakdown    = ScoreBreakdown.fromJson(
                              j['score_breakdown'] as Map<String, dynamic>),
        urduReasoning     = j['urdu_reasoning']     as String?,
        nextAvailableSlot = j['next_available_slot'] as String?,
        nextAvailableDate = j['next_available_date'] as String?;
}

class MatchResponse {
  final String status;
  final String matchingMethod;
  final double searchRadiusKm;
  final int poolSize;
  final List<ProviderResult> topProviders;
  final double textConfidence;
  final String normalizedFarmerText;
  final String? fallbackRoute;

  MatchResponse.fromJson(Map<String, dynamic> j)
      : status              = j['status']               as String,
        matchingMethod      = j['matching_method']      as String,
        searchRadiusKm      = (j['search_radius_km']   as num).toDouble(),
        poolSize            = j['pool_size']            as int,
        topProviders        = (j['top_providers'] as List)
                                .map((e) => ProviderResult.fromJson(
                                    e as Map<String, dynamic>))
                                .toList(),
        textConfidence      = (j['text_confidence']    as num).toDouble(),
        normalizedFarmerText= j['normalized_farmer_text'] as String,
        fallbackRoute       = j['fallback_route']      as String?;

  bool get isSuccess  => status == 'SUCCESS';
  bool get isFallback => status == 'FALLBACK';
}
```

### API Call (Haseeb's service layer)

```dart
// services/match_service.dart

Future<MatchResponse> matchProvider(MatchRequest req) async {
  final response = await http.post(
    Uri.parse('$BASE_URL/api/match'),
    headers: {'Content-Type': 'application/json'},
    body: jsonEncode(req.toJson()),
  );

  if (response.statusCode == 200) {
    return MatchResponse.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>
    );
  } else if (response.statusCode == 422) {
    final err = jsonDecode(response.body);
    throw Exception('Validation error: ${err['detail']}');
  } else {
    throw Exception('Match API error: ${response.statusCode}');
  }
}
```

---

## 9. Samad's ProviderMatchAgent Tool Call Config

Samad configures this endpoint as a tool call inside Antigravity.
Pass this to Samad verbatim — it's the exact config he needs.

```json
{
  "tool_name": "match_provider_api",
  "description": "Calls AgriShield's weighted matching engine to find the best crop doctor for a farmer based on location, budget, issue description, and provider availability.",
  "method": "POST",
  "url": "https://agrishield.ngrok-free.app/api/match",
  "request_body_schema": {
    "farmer_lat":             "number (required)",
    "farmer_lon":             "number (required)",
    "raw_text":               "string (required) — farmer's description of crop issue",
    "max_fee_pkr":            "integer — from SafetyNetAgent.max_fee_filter",
    "allowed_provider_types": "array[string] — from SafetyNetAgent.allowed_provider_types",
    "urgency":                "string — from IntentExtractionAgent.urgency_level",
    "farmer_id":              "string — farmer identifier"
  },
  "response_fields_to_extract": [
    "status",
    "top_providers[0].provider_id",
    "top_providers[0].name",
    "top_providers[0].score",
    "top_providers[0].urdu_reasoning",
    "top_providers[0].next_available_slot",
    "top_providers[0].next_available_date",
    "top_providers[0].fee_pkr",
    "top_providers",
    "trace"
  ]
}
```

---

## 10. Auto-Generated OpenAPI Docs

FastAPI auto-generates Swagger UI at `http://localhost:8000/docs`.
After registering the router, verify these fields appear correctly:

- **Endpoint:** `POST /api/match`
- **Tags:** `matching`
- **Request body:** `MatchRequest` with all fields and defaults shown
- **Example:** The `json_schema_extra` example appears in Swagger UI
- **Response:** 200 with full response schema

Share the Swagger URL with Samad for Antigravity tool configuration.

---

## 11. Test Suite — `src/tests/test_route_match.py`

```python
"""
Tests for Task 12 — POST /api/match route
Run: pytest src/tests/test_route_match.py -v

Uses FastAPI TestClient — no real HTTP connections.
Mocks match_provider and find_next_slot to isolate route logic.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

from main import app   # your FastAPI app instance


# ─── Mock Fixtures ────────────────────────────────────────────────────────────

MOCK_MATCH_SUCCESS = {
    "status": "SUCCESS",
    "matching_method": "weighted_score",
    "search_radius_km": 15.0,
    "pool_size": 12,
    "top_providers": [
        {
            "rank": 1,
            "provider_id": "dr-tariq-001",
            "name": "Dr. Tariq Mahmood",
            "distance_km": 3.2,
            "fee_pkr": 0,
            "provider_type": "philanthropist",
            "score": 0.91,
            "raw_score": 0.656,
            "score_breakdown": {
                "distance": 0.787, "rating": 0.926, "reliability": 0.95,
                "skill_match": 0.89, "cancellation_risk": 0.02,
                "workload_penalty": 0.40, "distance_km": 3.2
            },
            "urdu_reasoning": "ڈاکٹر طارق صاحب آپ کے قریب ہیں۔",
            "next_available_slot": None,
            "next_available_date": None,
        }
    ],
    "text_confidence": 0.83,
    "normalized_farmer_text": "leaf yellow rust low_budget",
    "fallback_route": None,
    "trace": {"agent": "ProviderMatchAgent", "type": "ActionExecution", "content": "..."},
}

MOCK_MATCH_FALLBACK = {
    "status": "FALLBACK",
    "matching_method": "none",
    "search_radius_km": 50.0,
    "pool_size": 0,
    "top_providers": [],
    "text_confidence": 0.80,
    "normalized_farmer_text": "wheat disease",
    "fallback_route": "remote_agronomist_core",
    "trace": {"agent": "ProviderMatchAgent", "type": "Decision", "content": "..."},
}

MOCK_SLOT = (1, 5, "2026-05-19", "11:00 AM")


@pytest.fixture
def client():
    """TestClient with mocked app.state.providers."""
    app.state.providers = [{"provider_id": "dr-tariq-001"}]
    return TestClient(app)


# ─── HTTP Status Tests ────────────────────────────────────────────────────────

class TestHTTPStatus:

    @patch("src.routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("src.routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_valid_request_returns_200(self, mock_slot, mock_match, client):
        response = client.post("/api/match", json={
            "farmer_lat": 33.6844,
            "farmer_lon": 72.9892,
            "raw_text":   "peela powder gandum ke paton pe"
        })
        assert response.status_code == 200

    def test_missing_required_fields_returns_422(self, client):
        response = client.post("/api/match", json={"farmer_lat": 33.68})
        assert response.status_code == 422

    def test_empty_raw_text_returns_422(self, client):
        response = client.post("/api/match", json={
            "farmer_lat": 33.68, "farmer_lon": 72.98, "raw_text": "  "
        })
        assert response.status_code == 422

    def test_invalid_urgency_returns_422(self, client):
        response = client.post("/api/match", json={
            "farmer_lat": 33.68, "farmer_lon": 72.98,
            "raw_text": "wheat disease", "urgency": "ASAP"
        })
        assert response.status_code == 422

    def test_negative_fee_returns_422(self, client):
        response = client.post("/api/match", json={
            "farmer_lat": 33.68, "farmer_lon": 72.98,
            "raw_text": "wheat disease", "max_fee_pkr": -100
        })
        assert response.status_code == 422

    def test_invalid_lat_returns_422(self, client):
        response = client.post("/api/match", json={
            "farmer_lat": 999.0, "farmer_lon": 72.98,
            "raw_text": "wheat disease"
        })
        assert response.status_code == 422

    def test_fallback_returns_200_not_404(self, client):
        """No providers found must still return 200 — not 404 or 500."""
        with patch("src.routes.match.match_provider",
                   new_callable=AsyncMock, return_value=MOCK_MATCH_FALLBACK):
            with patch("src.routes.match.find_next_slot", return_value=None):
                response = client.post("/api/match", json={
                    "farmer_lat": 33.68, "farmer_lon": 72.98,
                    "raw_text": "remote area wheat issue"
                })
        assert response.status_code == 200
        assert response.json()["status"] == "FALLBACK"

    def test_server_not_ready_returns_500(self, client):
        """If app.state.providers not set, must return 500."""
        del app.state.providers
        response = client.post("/api/match", json={
            "farmer_lat": 33.68, "farmer_lon": 72.98, "raw_text": "wheat issue"
        })
        assert response.status_code == 500
        app.state.providers = [{"provider_id": "dr-tariq-001"}]  # restore


# ─── Response Schema Tests ────────────────────────────────────────────────────

class TestResponseSchema:

    @patch("src.routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("src.routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_top_level_keys_present(self, mock_slot, mock_match, client):
        response = client.post("/api/match", json={
            "farmer_lat": 33.68, "farmer_lon": 72.98,
            "raw_text": "wheat rust issue"
        })
        data = response.json()
        required = {"status", "matching_method", "search_radius_km",
                    "pool_size", "top_providers", "text_confidence",
                    "normalized_farmer_text", "fallback_route", "trace"}
        assert required.issubset(data.keys())

    @patch("src.routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("src.routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_provider_has_all_required_fields(self, mock_slot, mock_match, client):
        response = client.post("/api/match", json={
            "farmer_lat": 33.68, "farmer_lon": 72.98,
            "raw_text": "wheat issue"
        })
        provider = response.json()["top_providers"][0]
        required = {"rank", "provider_id", "name", "distance_km", "fee_pkr",
                    "provider_type", "score", "raw_score", "score_breakdown",
                    "urdu_reasoning", "next_available_slot", "next_available_date"}
        assert required.issubset(provider.keys())

    @patch("src.routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("src.routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_fee_pkr_is_integer(self, mock_slot, mock_match, client):
        """fee_pkr must be int — Dart parser will fail on float."""
        response = client.post("/api/match", json={
            "farmer_lat": 33.68, "farmer_lon": 72.98,
            "raw_text": "wheat issue"
        })
        fee = response.json()["top_providers"][0]["fee_pkr"]
        assert isinstance(fee, int), f"fee_pkr must be int, got {type(fee)}"

    @patch("src.routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("src.routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_next_available_slot_populated(self, mock_slot, mock_match, client):
        """find_next_slot result must appear in response."""
        response = client.post("/api/match", json={
            "farmer_lat": 33.68, "farmer_lon": 72.98,
            "raw_text": "wheat issue"
        })
        provider = response.json()["top_providers"][0]
        assert provider["next_available_slot"] == "11:00 AM"
        assert provider["next_available_date"] == "2026-05-19"

    @patch("src.routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("src.routes.match.find_next_slot", return_value=None)
    def test_next_available_slot_null_when_none(self, mock_slot, mock_match, client):
        """If no slot found, next_available_slot must be null — not crash."""
        response = client.post("/api/match", json={
            "farmer_lat": 33.68, "farmer_lon": 72.98,
            "raw_text": "wheat issue"
        })
        provider = response.json()["top_providers"][0]
        assert provider["next_available_slot"] is None
        assert provider["next_available_date"] is None

    @patch("src.routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("src.routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_trace_has_correct_type(self, mock_slot, mock_match, client):
        """trace.type must be 'ActionExecution' — Faseeh's drawer maps this."""
        response = client.post("/api/match", json={
            "farmer_lat": 33.68, "farmer_lon": 72.98,
            "raw_text": "wheat issue"
        })
        trace = response.json()["trace"]
        assert trace["type"] == "ActionExecution"
        assert trace["agent"] == "ProviderMatchAgent"

    @patch("src.routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("src.routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_zero_fee_sets_full_subsidy(self, mock_slot, mock_match, client):
        """max_fee_pkr=0 must result in FULL_SUBSIDY in search_constraints."""
        client.post("/api/match", json={
            "farmer_lat": 33.68, "farmer_lon": 72.98,
            "raw_text": "sasta doctor chahiye", "max_fee_pkr": 0
        })
        call_kwargs = mock_match.call_args.kwargs
        assert call_kwargs["search_constraints"]["subsidy_flag"] == "FULL_SUBSIDY"

    @patch("src.routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("src.routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_score_breakdown_has_all_keys(self, mock_slot, mock_match, client):
        response = client.post("/api/match", json={
            "farmer_lat": 33.68, "farmer_lon": 72.98,
            "raw_text": "wheat issue"
        })
        breakdown = response.json()["top_providers"][0]["score_breakdown"]
        required = {"distance", "rating", "reliability", "skill_match",
                    "cancellation_risk", "workload_penalty", "distance_km"}
        assert required.issubset(breakdown.keys())


# ─── Defaults Test ────────────────────────────────────────────────────────────

class TestDefaults:

    @patch("src.routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("src.routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_default_urgency_is_next_day(self, mock_slot, mock_match, client):
        client.post("/api/match", json={
            "farmer_lat": 33.68, "farmer_lon": 72.98,
            "raw_text": "wheat rust"
        })
        # find_next_slot should be called with urgency="next_day"
        call_args = mock_slot.call_args
        assert call_args.kwargs.get("urgency") == "next_day" or \
               (call_args.args and call_args.args[1] == "next_day")

    @patch("src.routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("src.routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_default_top_n_is_3(self, mock_slot, mock_match, client):
        client.post("/api/match", json={
            "farmer_lat": 33.68, "farmer_lon": 72.98,
            "raw_text": "wheat rust"
        })
        call_kwargs = mock_match.call_args.kwargs
        assert call_kwargs["top_n"] == 3
```

---

## 12. Expected Test Output

```
pytest src/tests/test_route_match.py -v

PASSED  TestHTTPStatus::test_valid_request_returns_200
PASSED  TestHTTPStatus::test_missing_required_fields_returns_422
PASSED  TestHTTPStatus::test_empty_raw_text_returns_422
PASSED  TestHTTPStatus::test_invalid_urgency_returns_422
PASSED  TestHTTPStatus::test_negative_fee_returns_422
PASSED  TestHTTPStatus::test_invalid_lat_returns_422
PASSED  TestHTTPStatus::test_fallback_returns_200_not_404
PASSED  TestHTTPStatus::test_server_not_ready_returns_500
PASSED  TestResponseSchema::test_top_level_keys_present
PASSED  TestResponseSchema::test_provider_has_all_required_fields
PASSED  TestResponseSchema::test_fee_pkr_is_integer
PASSED  TestResponseSchema::test_next_available_slot_populated
PASSED  TestResponseSchema::test_next_available_slot_null_when_none
PASSED  TestResponseSchema::test_trace_has_correct_type
PASSED  TestResponseSchema::test_zero_fee_sets_full_subsidy
PASSED  TestResponseSchema::test_score_breakdown_has_all_keys
PASSED  TestDefaults::test_default_urgency_is_next_day
PASSED  TestDefaults::test_default_top_n_is_3

18 passed in ~1.2s
```

---

## 13. Day 2 Night Sync Checklist (Ahmad + Haseeb)

This sync is **non-negotiable**. Everything on this list must be confirmed before
Haseeb begins building Flutter widgets against this endpoint.

- [ ] ngrok tunnel live: `ngrok http 8000` → share URL in team chat
- [ ] `GET http://ngrok-url/docs` opens FastAPI Swagger UI
- [ ] `POST /api/match` visible in Swagger with correct schema
- [ ] Demo request from Swagger UI returns valid JSON (not 500)
- [ ] Haseeb confirms `fee_pkr` parses as `int` in Dart (not double)
- [ ] Haseeb confirms `urdu_reasoning` is `String?` (nullable) in Dart
- [ ] Haseeb confirms `next_available_slot` is `String?` (nullable) in Dart
- [ ] Faseeh confirms `score_breakdown` field names match his widget keys
- [ ] Fallback scenario tested: budget=0, no philanthropists → `status: FALLBACK`
- [ ] Schema frozen — no field renames after this sync

---

## 14. Common Errors & Fixes

| Error | Cause | Fix |
|---|---|---|
| `AttributeError: 'State' has no attribute 'providers'` | Route called before startup event completed | Hit `/api/match` after server fully starts — watch for `✅ AgriShield ready` log line |
| `422` on valid request | `max_fee_pkr` sent as float from Flutter (`0.0` instead of `0`) | Haseeb: use `int` in Dart, never `double` for this field |
| `next_available_slot` always `null` | `initialize_matrix()` not called at startup | Add `initialize_matrix()` to startup event (Task 11) |
| `urdu_reasoning` always fallback string | `GEMINI_API_KEY` not set | `export GEMINI_API_KEY=your_key` — required for Urdu reasoning generation |
| Router not found (404 on `/api/match`) | Router not included in `main.py` | Add `app.include_router(match_router)` to `main.py` |
| `"urgency": "ASAP"` returns 422 | Validator rejects unknown urgency values | Use only `"urgent"`, `"next_day"`, or `"flexible"` |
| Swagger shows no example | `json_schema_extra` not in model config | Verify `model_config` block exists in `MatchRequest` |

---

## 15. Completion Checklist

Before marking done and pushing to `feature/ahmad-ai`:

- [ ] `src/routes/match.py` written with route handler + Pydantic models
- [ ] Router registered in `main.py` via `app.include_router(match_router)`
- [ ] `src/tests/test_route_match.py` written
- [ ] All 18 pytest tests pass: `pytest src/tests/test_route_match.py -v`
- [ ] Server starts cleanly with `uvicorn main:app --reload`
- [ ] `http://localhost:8000/docs` shows `POST /api/match` with correct schema
- [ ] Demo request tested in Swagger UI — G-13 wheat rust, budget 0
- [ ] ngrok started and URL shared in team chat
- [ ] Day 2 night sync completed with Haseeb (all items above ticked)
- [ ] Samad given ngrok URL + tool call config (Section 9)
- [ ] Schema frozen — no field name changes after tonight
- [ ] Git commit: `git commit -m "feat(task12): POST /api/match endpoint with Pydantic validation"`
- [ ] PR: `feature/ahmad-ai` → `dev`

---

*Task 12 unblocks: Haseeb's Flutter provider card (feature/haseeb-dev),*
*Faseeh's score breakdown widget (feature/faseeh-design),*
*and Samad's ProviderMatchAgent tool call (feature/samad-lead).*
*Owner: Ahmad | Reviewer: Samad | Last updated: 2026-05-18*
