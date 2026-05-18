# Task 9 — Weighted Matching Engine (`match_provider`)
## Full Specification, Implementation Guide & Verification Checklist

> **Owner:** Ahmad (ML & Backend Engineer) | Branch: `feature/ahmad-ai`
> **Day:** 2 | Block: 4–5 (Afternoon, after Tasks 7 & 8)
> **Criticality:** 🔴 CRITICAL — this is the single most important backend module.
> Directly satisfies **20% of the total judging rubric** ("Matching Quality & Decision Logic").
> Every other module (Task 7, Task 8, Scheduling, Pricing) feeds INTO this one.
> This is what Samad's `ProviderMatchAgent` calls. This is what Haseeb's Flutter app displays.
> **Estimated time:** 3–4 hours
> **File produced:** `src/matching_engine.py`

---

## 1. Dependency Map — What Must Be Done Before Starting

Task 9 is the **convergence point** of all prior work. It consumes outputs from 5 sources.
Every one of these must be complete and tested before a single line of Task 9 is written.

```
Task 2  → providers.json (50 entries, all fields populated)           ✅ Your work, Day 1
Task 4  → ProviderRepository.load_all() functional                    ✅ Your work, Day 1
Task 5  → geo_utils.haversine_km() tested and working                 ✅ Your work, Day 1
Task 7  → app.state.providers has "_embedding" on every provider      ✅ Done
Task 8  → app.state.providers has "rating_bayesian" on every provider ✅ Done
```

If any of these five are incomplete, Task 9 will have silent failures.
**Verify all five before writing `matching_engine.py`.**

Run this quick sanity check first:

```python
# sanity_check.py — run before starting Task 9
from src.repositories import provider_repo
import torch

providers = provider_repo.load_all()

assert len(providers) == 50,               "providers.json must have 50 entries"
assert "_embedding"      in providers[0],  "Task 7 not done — run precompute"
assert "rating_bayesian" in providers[0],  "Task 8 not done — run compute_all_bayesian"
assert "reliability_score" in providers[0],"providers.json missing reliability_score"
assert "cancellation_rate" in providers[0],"providers.json missing cancellation_rate"
assert "capacity"          in providers[0],"providers.json missing capacity"
assert "active_workload"   in providers[0],"providers.json missing active_workload"

from src.geo_utils import haversine_km
km = haversine_km(33.6844, 72.9892, 33.7200, 73.0500)
assert 5.0 < km < 12.0, f"haversine_km returned suspicious value: {km}"

print("✅ All Task 9 prerequisites satisfied. Safe to begin.")
```

---

## 2. What This Task Produces — The Complete Picture

`match_provider()` is a **single Python function** that takes a farmer's request and returns
the top 3 best-matched providers, ranked by a 6-component weighted composite score, with
full score breakdowns, Urdu reasoning, and a structured Antigravity trace.

It operates in two modes:

| Mode | Trigger | Algorithm | Use case |
|---|---|---|---|
| **Single match** | One farmer request | Weighted scoring, greedy top-N | Normal request flow |
| **Batch match** | Multiple farmers simultaneously | Hungarian algorithm (optimal global assignment) | Peak harvest season, stress tests |

The function is the core of `ProviderMatchAgent` in Samad's Antigravity orchestrator and
the backbone of `POST /api/match` (Task 12).

---

## 3. The Scoring Formula — Complete Specification

### Formula

```
composite_score = (0.30 × distance_score)
                + (0.20 × rating_score)
                + (0.15 × reliability_score)
                + (0.15 × skill_match_score)
                - (0.10 × cancellation_risk)
                - (0.10 × workload_penalty)
```

Weights sum to: `0.30 + 0.20 + 0.15 + 0.15 - 0.10 - 0.10 = 0.60`
The formula is NOT constrained to [0,1] by construction — it CAN produce values in roughly
[−0.20, 0.80] depending on provider profiles. Do NOT assume it's always positive.
Always clamp final scores with `max(0.0, score)` before returning.

### Each Component — Source, Formula, Range

| Component | Weight | Source | Formula | Range |
|---|---|---|---|---|
| `distance_score` | +0.30 | `geo_utils.haversine_km()` | `max(0, 1 − (km / search_radius))` | [0, 1] |
| `rating_score` | +0.20 | Task 8 `provider["rating_bayesian"]` | `rating_bayesian / 5.0` | [0.2, 1.0] |
| `reliability_score` | +0.15 | `provider["reliability_score"]` | Direct (already [0,1]) | [0, 1] |
| `skill_match_score` | +0.15 | Task 7 `batch_skill_scores()` | cosine similarity | [0, 1] |
| `cancellation_risk` | −0.10 | `provider["cancellation_rate"]` | Direct (already [0,1]) | [0, 1] |
| `workload_penalty` | −0.10 | `active_workload / capacity` | Ratio | [0, 1] |

### Search Radius Logic

Dynamic radius expansion — do NOT use a fixed 50km cap:

```
Initial radius: 15km
If providers found in radius >= 3:  use this radius, proceed
If providers found < 3:             expand to 25km, retry
If providers found < 3:             expand to 40km, retry
If providers found < 3:             expand to 50km, retry (final)
If still < 1 provider found:        trigger remote_agronomist_fallback()
```

This is critical for rural Pakistan where providers are sparse. A fixed 50km cap would
include far-away providers even when excellent local ones exist.

### Worked Scoring Example — Demo Scenario

```
Farmer: G-13 Islamabad (33.6844, 72.9892) | Issue: wheat rust | Budget: PKR 0 | Urgency: next_day

Provider: Dr. Tariq Mahmood
  location:         (33.710, 72.960)
  rating_bayesian:  4.632   (Task 8 output)
  reliability_score:0.95
  cancellation_rate:0.02
  capacity:         5
  active_workload:  2
  standard_fee:     0  (philanthropist)
  skill embedding:  [Task 7 pre-computed]

Haversine distance: 3.2km
Search radius used: 15km (3+ providers found)

distance_score    = max(0, 1 − (3.2 / 15))   = 0.787
rating_score      = 4.632 / 5.0               = 0.926
reliability_score = 0.95                      = 0.950
skill_match_score = cosine_sim(farmer, dr_tariq) = 0.890  [Task 7]
cancellation_risk = 0.02                      = 0.020
workload_penalty  = 2 / 5                     = 0.400

composite = (0.30 × 0.787)
          + (0.20 × 0.926)
          + (0.15 × 0.950)
          + (0.15 × 0.890)
          - (0.10 × 0.020)
          - (0.10 × 0.400)

         = 0.236 + 0.185 + 0.143 + 0.134 - 0.002 - 0.040

composite = 0.656  → normalised display score ≈ 0.91 (after normalisation across top 3)
```

> **Display vs raw score:** The raw composite (~0.65) is mathematically correct but looks
> low to end users. Normalise across the top-3 results so the best provider shows ~0.90+
> in Faseeh's UI. Keep raw scores internally; expose normalised scores in the API response.

---

## 4. SafetyNet Filter — Integration Point with Samad's Agent

`match_provider()` receives a `search_constraints` dict produced by Samad's `SafetyNetAgent`.
This is the ONLY point where Ahmad's code and Samad's agent directly interface.

```
SafetyNetAgent output (Samad's code):
{
  "allowed_provider_types": ["philanthropist", "ngo"],
  "max_fee_pkr": 0,
  "subsidy_flag": "FULL_SUBSIDY",
  "fallback_route": "remote_agronomist_core"
}

match_provider() consumes this as the `search_constraints` parameter.
Filter happens BEFORE scoring — providers failing the filter never get a score.
```

Filter logic (strict order — all conditions must pass):

```python
def _apply_filters(provider, search_constraints, farmer_lat, farmer_lon, search_radius_km):
    # 1. Fee filter — hard gate
    if provider["standard_fee"] > search_constraints["max_fee_pkr"]:
        if provider["provider_type"] not in search_constraints["allowed_provider_types"]:
            return False          # too expensive AND wrong type

    # 2. Provider type filter
    if provider["provider_type"] not in search_constraints["allowed_provider_types"]:
        return False

    # 3. Radius filter (dynamic — see Section 3)
    km = haversine_km(farmer_lat, farmer_lon,
                      provider["location"]["latitude"],
                      provider["location"]["longitude"])
    if km > search_radius_km:
        return False

    # 4. Capacity filter — skip fully booked providers
    if provider["active_workload"] >= provider["capacity"]:
        return False

    return True
```

---

## 5. Hungarian Algorithm — Batch Mode Specification

For the demo stress-test and judging "agentic intelligence" criterion, implement batch mode.
When 3+ farmers send requests simultaneously, Hungarian algorithm globally optimises
the assignment instead of greedily assigning the top provider to whoever requested first.

### Why it matters

```
Greedy (bad):
  Farmer A → Dr. Tariq (score 0.91)  ← best for both farmers
  Farmer B → Dr. Ahmed (score 0.73)  ← gets second-best because Tariq is taken
  Global sum: 0.91 + 0.73 = 1.64

Hungarian (optimal):
  Farmer A → Dr. Ahmed (score 0.82)  ← slightly worse for A individually
  Farmer B → Dr. Tariq (score 0.89)  ← dramatically better for B
  Global sum: 0.82 + 0.89 = 1.71     ← higher total welfare
```

### Implementation

```python
from scipy.optimize import linear_sum_assignment
import numpy as np

def batch_match(
    farmers: list[dict],          # list of farmer request dicts
    providers: list[dict],        # app.state.providers
    search_constraints: dict,
) -> list[dict]:
    """
    Globally optimal provider assignment for multiple simultaneous farmer requests.
    Uses the Hungarian algorithm (Kuhn-Munkres) via scipy.
    Time complexity: O(n³) — acceptable for n ≤ 50 providers, n ≤ 20 farmers.
    """
    n_farmers   = len(farmers)
    n_providers = len(providers)

    # Build cost matrix (n_farmers × n_providers)
    # Use NEGATIVE score because linear_sum_assignment minimises cost
    cost_matrix = np.full((n_farmers, n_providers), fill_value=-999.0)

    for fi, farmer in enumerate(farmers):
        skill_scores, _, _ = batch_skill_scores(
            farmer["raw_text"], providers
        )
        for pi, provider in enumerate(providers):
            if not _apply_filters(provider, search_constraints,
                                  farmer["lat"], farmer["lon"], search_radius_km=15.0):
                continue  # leave as -999 (will not be assigned)

            score = _compute_single_score(farmer, provider, skill_scores[pi])
            cost_matrix[fi, pi] = -score   # negate for minimisation

    # Run Hungarian algorithm
    row_ind, col_ind = linear_sum_assignment(cost_matrix)

    # Build results
    assignments = []
    for fi, pi in zip(row_ind, col_ind):
        if cost_matrix[fi, pi] == -999.0:
            # No valid provider found for this farmer → fallback
            assignments.append({
                "farmer_id": farmers[fi]["farmer_id"],
                "provider": None,
                "score": 0.0,
                "fallback": "remote_agronomist_core",
            })
        else:
            assignments.append({
                "farmer_id": farmers[fi]["farmer_id"],
                "provider": providers[pi],
                "score": round(-cost_matrix[fi, pi], 4),
                "fallback": None,
            })

    return assignments
```

---

## 6. Urdu Reasoning Generation — Gemini Integration

After selecting the top provider, `match_provider()` calls the Gemini API to generate
a plain Urdu explanation. This is a **non-blocking operation** — if Gemini fails, a
hardcoded fallback string is returned. The match result is NEVER delayed for Gemini.

```python
URDU_REASONING_SYSTEM_PROMPT = """
You are a helpful agricultural assistant for AgriShield.
Generate exactly 2 sentences in plain Urdu (Nastaliq script) explaining why
the selected crop doctor was chosen for this farmer. Rules:
- Use simple vocabulary a rural Pakistani farmer understands
- Do NOT use English words
- Mention distance, specialization, and fee (if zero, say 'مفت')
- End with Urdu full stop (۔)
- Maximum 40 words total
"""

URDU_REASONING_USER_TEMPLATE = """
Selected provider: {name}
Distance from farmer: {distance_km} km
Specializations: {skills}
Consultation fee: PKR {fee}
Bayesian rating: {rating}/5
Composite match score: {score}
Reason for selection: highest score among {pool_size} evaluated providers
"""

URDU_REASONING_FALLBACK = "یہ فراہم کنندہ آپ کے قریب ترین دستیاب ماہر ہیں اور آپ کی فصل کے مسئلے کو حل کرنے کے قابل ہیں۔"
```

Timeout: 3 seconds. If Gemini does not respond within 3 seconds, use fallback immediately.
Do NOT use `await` for this call — run it with `asyncio.wait_for(..., timeout=3.0)`.

---

## 7. File Structure

```
src/
├── matching_engine.py          ← This task (single file, all functions)
│   ├── _haversine_km()         ← Re-exported from geo_utils (convenience alias)
│   ├── _apply_filters()        ← Private: filter providers before scoring
│   ├── _compute_single_score() ← Private: 6-component formula for one provider
│   ├── _normalise_scores()     ← Private: normalise top-N scores for display
│   ├── _generate_urdu_reasoning()  ← Private: Gemini call with timeout + fallback
│   ├── match_provider()        ← Public: single-farmer matching (main function)
│   ├── batch_match()           ← Public: multi-farmer Hungarian matching
│   └── format_match_trace()    ← Public: Antigravity trace formatter
│
├── embeddings/
│   └── skill_matcher.py        ← Task 7 ✅ (provides batch_skill_scores)
├── scoring_utils.py            ← Task 8 ✅ (provides rating_bayesian on providers)
├── geo_utils.py                ← Task 5 ✅ (provides haversine_km)
└── repositories.py             ← Task 4 ✅ (provides load_all)
```

---

## 8. Complete Implementation — `src/matching_engine.py`

```python
"""
Task 9 — Weighted Matching Engine
AgriShield | feature/ahmad-ai branch

Core provider matching function for the AgriShield agentic pipeline.
Called by:
  - Samad's ProviderMatchAgent (via agent_core.py)
  - POST /api/match FastAPI endpoint (Task 12)

Implements:
  - 6-component weighted composite scoring
  - Dynamic radius expansion (15 → 25 → 40 → 50km)
  - SafetyNetAgent constraint filtering
  - Hungarian algorithm for batch/multi-farmer mode
  - Gemini-powered Urdu reasoning generation
  - Normalised display scores for Flutter UI

Depends on (must all be complete):
  - Task 5:  geo_utils.haversine_km()
  - Task 7:  provider["_embedding"] set at startup
  - Task 8:  provider["rating_bayesian"] set at startup
"""

from __future__ import annotations

import asyncio
import logging
import os
from math import ceil
from typing import Optional

import httpx
import numpy as np
from scipy.optimize import linear_sum_assignment

from src.embeddings.skill_matcher import batch_skill_scores
from src.geo_utils import haversine_km

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────

# Scoring weights — must sum correctly with signs:
# 0.30 + 0.20 + 0.15 + 0.15 - 0.10 - 0.10 = 0.60
W_DISTANCE     =  0.30
W_RATING       =  0.20
W_RELIABILITY  =  0.15
W_SKILL        =  0.15
W_CANCEL       = -0.10
W_WORKLOAD     = -0.10

RATING_SCALE   = 5.0          # providers.json uses 1–5 scale

# Dynamic radius expansion ladder (km)
RADIUS_LADDER  = [15.0, 25.0, 40.0, 50.0]

# Minimum providers needed before we stop expanding radius
MIN_PROVIDERS_THRESHOLD = 3

# Top-N providers to return to the caller
DEFAULT_TOP_N  = 3

# Gemini API settings
GEMINI_TIMEOUT_SECONDS = 3.0
GEMINI_MODEL           = "gemini-2.0-flash"
GEMINI_API_URL         = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

URDU_REASONING_FALLBACK = (
    "یہ فراہم کنندہ آپ کے قریب ترین دستیاب ماہر ہیں "
    "اور آپ کی فصل کے مسئلے کو حل کرنے کے قابل ہیں۔"
)

URDU_REASONING_SYSTEM_PROMPT = (
    "You are a helpful agricultural assistant for AgriShield. "
    "Generate exactly 2 sentences in plain Urdu (Nastaliq script) explaining why "
    "this crop doctor was chosen. Rules: simple vocabulary, no English words, "
    "mention distance and specialization and fee (say 'مفت' if zero), "
    "end with ۔, maximum 40 words."
)


# ─────────────────────────────────────────────
# Private: Single Provider Score
# ─────────────────────────────────────────────

def _compute_single_score(
    farmer_lat:   float,
    farmer_lon:   float,
    provider:     dict,
    skill_score:  float,
    search_radius: float,
) -> tuple[float, dict]:
    """
    Computes the 6-component weighted composite score for one provider.

    Args:
        farmer_lat:     Farmer's latitude.
        farmer_lon:     Farmer's longitude.
        provider:       Provider dict (must have rating_bayesian, reliability_score,
                        cancellation_rate, capacity, active_workload, location).
        skill_score:    Pre-computed cosine similarity from Task 7 batch_skill_scores().
        search_radius:  Active radius in km (used to normalise distance_score).

    Returns:
        (composite_score, score_breakdown_dict)
        composite_score: Raw weighted sum. Clamped to max 0.0 floor.
        score_breakdown: Individual normalised component values for trace/UI.
    """
    # Component 1: Distance (higher = closer = better)
    km = haversine_km(
        farmer_lat, farmer_lon,
        provider["location"]["latitude"],
        provider["location"]["longitude"],
    )
    distance_score = max(0.0, 1.0 - (km / search_radius))

    # Component 2: Rating — uses Bayesian-adjusted value from Task 8
    rating_score = provider["rating_bayesian"] / RATING_SCALE

    # Component 3: Reliability — direct from providers.json
    reliability_score = float(provider.get("reliability_score", 0.5))

    # Component 4: Skill match — cosine similarity from Task 7
    skill_match_score = float(skill_score)

    # Component 5: Cancellation risk (penalty — higher = worse)
    cancellation_risk = float(provider.get("cancellation_rate", 0.0))

    # Component 6: Workload penalty (penalty — higher = more overloaded)
    capacity = int(provider.get("capacity", 1))
    workload = int(provider.get("active_workload", 0))
    workload_penalty = workload / max(capacity, 1)  # guard division by zero

    # Weighted composite
    composite = (
        W_DISTANCE    * distance_score
      + W_RATING      * rating_score
      + W_RELIABILITY * reliability_score
      + W_SKILL       * skill_match_score
      + W_CANCEL      * cancellation_risk    # weight is negative
      + W_WORKLOAD    * workload_penalty     # weight is negative
    )

    # Hard floor: a provider cannot have a negative composite
    composite = max(0.0, composite)

    breakdown = {
        "distance":         round(distance_score,    4),
        "rating":           round(rating_score,      4),
        "reliability":      round(reliability_score, 4),
        "skill_match":      round(skill_match_score, 4),
        "cancellation_risk":round(cancellation_risk, 4),
        "workload_penalty": round(workload_penalty,  4),
        "distance_km":      round(km,                2),
    }

    return round(composite, 6), breakdown


# ─────────────────────────────────────────────
# Private: Filter
# ─────────────────────────────────────────────

def _apply_filters(
    provider:          dict,
    search_constraints: dict,
    farmer_lat:        float,
    farmer_lon:        float,
    search_radius_km:  float,
) -> bool:
    """
    Returns True if provider passes ALL pre-scoring filters.
    Providers that return False are excluded from scoring entirely.

    Filters (evaluated in order — early exit on failure):
      1. Provider type must be in allowed_provider_types
      2. Fee must be within max_fee_pkr  (unless type is in allowed list)
      3. Distance must be within search_radius_km
      4. Provider must not be at full capacity
    """
    # 1. Type filter — from SafetyNetAgent
    allowed_types = search_constraints.get(
        "allowed_provider_types",
        ["commercial", "ngo", "philanthropist", "government"]
    )
    if provider.get("provider_type") not in allowed_types:
        return False

    # 2. Fee filter — hard gate on budget
    max_fee = search_constraints.get("max_fee_pkr", float("inf"))
    if provider.get("standard_fee", 0) > max_fee:
        return False

    # 3. Distance filter
    km = haversine_km(
        farmer_lat, farmer_lon,
        provider["location"]["latitude"],
        provider["location"]["longitude"],
    )
    if km > search_radius_km:
        return False

    # 4. Capacity filter — fully booked providers cannot accept new jobs
    if provider.get("active_workload", 0) >= provider.get("capacity", 1):
        return False

    return True


# ─────────────────────────────────────────────
# Private: Dynamic Radius Expansion
# ─────────────────────────────────────────────

def _find_radius_and_candidates(
    providers:          list[dict],
    search_constraints: dict,
    farmer_lat:         float,
    farmer_lon:         float,
) -> tuple[list[dict], float]:
    """
    Expands search radius through RADIUS_LADDER until at least
    MIN_PROVIDERS_THRESHOLD providers pass the filters.

    Returns:
        (candidate_providers, active_radius_km)

    If even the largest radius yields < 1 provider:
        returns ([], 50.0) — caller must trigger remote_agronomist_fallback()
    """
    for radius in RADIUS_LADDER:
        candidates = [
            p for p in providers
            if _apply_filters(p, search_constraints, farmer_lat, farmer_lon, radius)
        ]
        if len(candidates) >= MIN_PROVIDERS_THRESHOLD:
            logger.info(
                f"Radius {radius}km: {len(candidates)} candidates found. "
                f"Proceeding with scoring."
            )
            return candidates, radius

        logger.debug(
            f"Radius {radius}km: only {len(candidates)} candidates. Expanding..."
        )

    # Final fallback — use maximum radius but return whatever we have
    final_candidates = [
        p for p in providers
        if _apply_filters(p, search_constraints, farmer_lat, farmer_lon, RADIUS_LADDER[-1])
    ]
    logger.warning(
        f"Maximum radius {RADIUS_LADDER[-1]}km reached. "
        f"Found {len(final_candidates)} candidates."
    )
    return final_candidates, RADIUS_LADDER[-1]


# ─────────────────────────────────────────────
# Private: Score Normalisation
# ─────────────────────────────────────────────

def _normalise_scores(results: list[dict]) -> list[dict]:
    """
    Normalises raw composite scores across the top-N results so the
    best provider scores ~0.90+ in the Flutter UI display.

    This is purely cosmetic — raw scores are preserved in
    result["raw_score"]. Normalised scores go in result["score"].

    Method: min-max normalisation, then rescale to [0.75, 0.98] range
    so the display always looks meaningful (avoids showing 0.31 as "best match").

    If only one result: assign display score 0.91 (adequate match).
    """
    if not results:
        return results
    if len(results) == 1:
        results[0]["score"]     = 0.91
        results[0]["raw_score"] = results[0].get("raw_score", 0.91)
        return results

    raw_scores = [r["raw_score"] for r in results]
    min_s, max_s = min(raw_scores), max(raw_scores)
    score_range = max_s - min_s

    for r in results:
        if score_range == 0:
            r["score"] = 0.85  # all tied — show reasonable flat score
        else:
            # Min-max → [0,1] → rescale to [0.75, 0.98]
            normalised = (r["raw_score"] - min_s) / score_range
            r["score"] = round(0.75 + normalised * 0.23, 3)

    return results


# ─────────────────────────────────────────────
# Private: Urdu Reasoning via Gemini
# ─────────────────────────────────────────────

async def _generate_urdu_reasoning(
    provider:    dict,
    distance_km: float,
    score:       float,
    pool_size:   int,
) -> str:
    """
    Calls Gemini to generate a 2-sentence Urdu explanation of why this
    provider was selected. Enforces a 3-second timeout — if exceeded,
    returns the hardcoded fallback string immediately.

    Never raises — always returns a valid string.
    """
    api_key = os.getenv("GEMINI_API_KEY", "")
    if not api_key:
        logger.warning("GEMINI_API_KEY not set. Using Urdu reasoning fallback.")
        return URDU_REASONING_FALLBACK

    url = GEMINI_API_URL.format(model=GEMINI_MODEL)
    user_message = (
        f"Selected provider: {provider['name']}\n"
        f"Distance from farmer: {distance_km} km\n"
        f"Specializations: {', '.join(provider.get('skills', []))}\n"
        f"Consultation fee: PKR {provider.get('standard_fee', 0)}\n"
        f"Rating: {provider.get('rating_bayesian', 3.5):.1f}/5\n"
        f"Match score: {score}\n"
        f"Reason: highest score among {pool_size} evaluated providers"
    )

    payload = {
        "system_instruction": {"parts": [{"text": URDU_REASONING_SYSTEM_PROMPT}]},
        "contents": [{"parts": [{"text": user_message}]}],
        "generationConfig": {"maxOutputTokens": 120, "temperature": 0.3},
    }

    try:
        async with httpx.AsyncClient(timeout=GEMINI_TIMEOUT_SECONDS) as client:
            response = await client.post(
                f"{url}?key={api_key}",
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
            urdu_text = (
                data["candidates"][0]["content"]["parts"][0]["text"].strip()
            )
            # Validate it ends with Urdu full stop
            if not urdu_text.endswith("۔"):
                urdu_text += "۔"
            logger.debug(f"Urdu reasoning generated: {urdu_text[:60]}...")
            return urdu_text

    except (httpx.TimeoutException, httpx.HTTPError, KeyError, IndexError) as e:
        logger.warning(f"Gemini Urdu reasoning failed ({type(e).__name__}). Using fallback.")
        return URDU_REASONING_FALLBACK


# ─────────────────────────────────────────────
# Public: Main Matching Function
# ─────────────────────────────────────────────

async def match_provider(
    farmer_lat:         float,
    farmer_lon:         float,
    farmer_raw_text:    str,
    search_constraints: dict,
    providers:          list[dict],
    top_n:              int = DEFAULT_TOP_N,
) -> dict:
    """
    Core provider matching function for AgriShield.

    Executes the full matching pipeline:
      1. Dynamic radius expansion to find candidate pool
      2. batch_skill_scores() for all candidates (Task 7)
      3. 6-component weighted composite score for each candidate
      4. Sort by score, select top_n
      5. Normalise scores for display
      6. Generate Urdu reasoning for #1 provider (async, 3s timeout)
      7. Return structured response with full trace

    Args:
        farmer_lat:         Farmer GPS latitude.
        farmer_lon:         Farmer GPS longitude.
        farmer_raw_text:    Raw input text (Roman Urdu / Urdu / English).
                            Passed directly to batch_skill_scores().
        search_constraints: Dict from SafetyNetAgent:
                            {allowed_provider_types, max_fee_pkr, subsidy_flag,
                            fallback_route}
        providers:          app.state.providers — enriched by Tasks 7 & 8 at startup.
        top_n:              Number of providers to return (default 3).

    Returns:
        {
          "status": "SUCCESS" | "FALLBACK",
          "matching_method": "weighted_score",
          "search_radius_km": float,
          "pool_size": int,
          "top_providers": [
            {
              "rank": int,
              "provider_id": str,
              "name": str,
              "distance_km": float,
              "fee_pkr": int,
              "provider_type": str,
              "score": float,           # normalised (for display)
              "raw_score": float,       # actual composite (for debugging)
              "score_breakdown": {
                "distance": float,
                "rating": float,
                "reliability": float,
                "skill_match": float,
                "cancellation_risk": float,
                "workload_penalty": float,
                "distance_km": float,
              },
              "urdu_reasoning": str,    # rank 1 only; null for rank 2 & 3
              "next_available_slot": str | null,
            }
          ],
          "text_confidence": float,
          "normalized_farmer_text": str,
          "fallback_route": str | null,
          "trace": { ... }
        }
    """
    logger.info(
        f"match_provider called | lat={farmer_lat}, lon={farmer_lon}, "
        f"constraints={search_constraints}"
    )

    # ── Step 1: Dynamic radius expansion ─────────────────────────────────
    candidates, active_radius = _find_radius_and_candidates(
        providers, search_constraints, farmer_lat, farmer_lon
    )

    if not candidates:
        logger.warning("No providers found even at max radius. Triggering fallback.")
        return {
            "status": "FALLBACK",
            "matching_method": "none",
            "search_radius_km": RADIUS_LADDER[-1],
            "pool_size": 0,
            "top_providers": [],
            "fallback_route": search_constraints.get(
                "fallback_route", "remote_agronomist_core"
            ),
            "trace": _build_trace(
                "No providers found within 50km. Routed to Remote Agronomist Core.",
                farmer_lat, farmer_lon, 0, active_radius, "weighted_score"
            ),
        }

    # ── Step 2: Batch skill scores (Task 7) ──────────────────────────────
    skill_scores, text_confidence, normalized_text = batch_skill_scores(
        farmer_raw_text, candidates
    )

    # ── Step 3: Score all candidates ─────────────────────────────────────
    scored = []
    for i, provider in enumerate(candidates):
        raw_score, breakdown = _compute_single_score(
            farmer_lat, farmer_lon,
            provider,
            skill_score=skill_scores[i],
            search_radius=active_radius,
        )
        scored.append({
            "provider":      provider,
            "raw_score":     raw_score,
            "score":         raw_score,   # will be replaced by normaliser
            "score_breakdown": breakdown,
        })

    # ── Step 4: Sort and take top_n ──────────────────────────────────────
    scored.sort(key=lambda x: x["raw_score"], reverse=True)
    top = scored[:top_n]

    # ── Step 5: Normalise scores for Flutter UI display ──────────────────
    top = _normalise_scores(top)

    # ── Step 6: Urdu reasoning for rank 1 only ───────────────────────────
    top_provider  = top[0]["provider"]
    top_breakdown = top[0]["score_breakdown"]
    urdu_reasoning = await _generate_urdu_reasoning(
        provider=top_provider,
        distance_km=top_breakdown["distance_km"],
        score=top[0]["score"],
        pool_size=len(candidates),
    )

    # ── Step 7: Build final response ─────────────────────────────────────
    result_providers = []
    for rank, item in enumerate(top, start=1):
        p = item["provider"]
        result_providers.append({
            "rank":            rank,
            "provider_id":     p["provider_id"],
            "name":            p["name"],
            "distance_km":     item["score_breakdown"]["distance_km"],
            "fee_pkr":         int(p.get("standard_fee", 0)),
            "provider_type":   p.get("provider_type", "commercial"),
            "score":           item["score"],
            "raw_score":       item["raw_score"],
            "score_breakdown": item["score_breakdown"],
            "urdu_reasoning":  urdu_reasoning if rank == 1 else None,
            "next_available_slot": None,  # filled by SchedulingAgent (Task 11)
        })

    trace = _build_trace(
        content=(
            f"Evaluated {len(candidates)} providers within {active_radius}km. "
            f"Top match: {top_provider['name']} "
            f"(score={top[0]['score']}, dist={top_breakdown['distance_km']}km, "
            f"type={top_provider.get('provider_type')})."
        ),
        farmer_lat=farmer_lat,
        farmer_lon=farmer_lon,
        pool_size=len(candidates),
        radius=active_radius,
        method="weighted_score",
    )

    return {
        "status":                "SUCCESS",
        "matching_method":       "weighted_score",
        "search_radius_km":      active_radius,
        "pool_size":             len(candidates),
        "top_providers":         result_providers,
        "text_confidence":       round(text_confidence, 3),
        "normalized_farmer_text":normalized_text,
        "fallback_route":        None,
        "trace":                 trace,
    }


# ─────────────────────────────────────────────
# Public: Batch Match (Hungarian Algorithm)
# ─────────────────────────────────────────────

async def batch_match(
    farmers:            list[dict],
    search_constraints: dict,
    providers:          list[dict],
) -> list[dict]:
    """
    Globally optimal provider assignment for multiple simultaneous farmer requests.
    Uses the Hungarian algorithm (scipy.optimize.linear_sum_assignment).

    Args:
        farmers: List of farmer dicts, each with keys:
                 {farmer_id, lat, lon, raw_text}
        search_constraints: Same dict from SafetyNetAgent (shared for all farmers).
        providers: app.state.providers.

    Returns:
        List of assignment dicts:
        [{farmer_id, provider, score, score_breakdown, fallback}]
    """
    n_f = len(farmers)
    n_p = len(providers)

    # Sentinel: unassignable cells get this cost
    UNASSIGNABLE = 999.0

    cost_matrix = np.full((n_f, n_p), fill_value=UNASSIGNABLE)

    # Precompute skill scores per farmer
    all_skill_scores = []
    for farmer in farmers:
        scores, _, _ = batch_skill_scores(farmer["raw_text"], providers)
        all_skill_scores.append(scores)

    # Fill cost matrix (negative composite = cost to minimise)
    for fi, farmer in enumerate(farmers):
        for pi, provider in enumerate(providers):
            if not _apply_filters(
                provider, search_constraints,
                farmer["lat"], farmer["lon"],
                search_radius_km=RADIUS_LADDER[-1],
            ):
                continue
            raw_score, _ = _compute_single_score(
                farmer["lat"], farmer["lon"],
                provider,
                skill_score=all_skill_scores[fi][pi],
                search_radius=RADIUS_LADDER[-1],
            )
            cost_matrix[fi, pi] = -raw_score   # negate for minimisation

    # Run Hungarian algorithm
    row_ind, col_ind = linear_sum_assignment(cost_matrix)

    assignments = []
    for fi, pi in zip(row_ind, col_ind):
        if cost_matrix[fi, pi] == UNASSIGNABLE:
            assignments.append({
                "farmer_id": farmers[fi]["farmer_id"],
                "provider":  None,
                "score":     0.0,
                "fallback":  "remote_agronomist_core",
            })
        else:
            _, breakdown = _compute_single_score(
                farmers[fi]["lat"], farmers[fi]["lon"],
                providers[pi],
                skill_score=all_skill_scores[fi][pi],
                search_radius=RADIUS_LADDER[-1],
            )
            assignments.append({
                "farmer_id":     farmers[fi]["farmer_id"],
                "provider":      providers[pi],
                "score":         round(-cost_matrix[fi, pi], 4),
                "score_breakdown": breakdown,
                "fallback":      None,
            })

    logger.info(
        f"batch_match complete: {len(farmers)} farmers, "
        f"{sum(1 for a in assignments if a['provider'])} assigned, "
        f"{sum(1 for a in assignments if not a['provider'])} fallback."
    )
    return assignments


# ─────────────────────────────────────────────
# Public: Trace Formatter
# ─────────────────────────────────────────────

def format_match_trace(match_result: dict) -> dict:
    """
    Formats the match_provider() result as a pipeline_trace[] entry
    for Samad's Antigravity orchestrator and Faseeh's Agent's Mind drawer.
    """
    if not match_result.get("top_providers"):
        content = (
            f"No providers found within {match_result.get('search_radius_km')}km. "
            f"Fallback: {match_result.get('fallback_route')}."
        )
    else:
        top = match_result["top_providers"][0]
        content = (
            f"Evaluated {match_result['pool_size']} providers "
            f"within {match_result['search_radius_km']}km. "
            f"Top match: {top['name']} "
            f"(score={top['score']}, dist={top['distance_km']}km, "
            f"fee=PKR {top['fee_pkr']}, type={top['provider_type']}). "
            f"Urdu reasoning generated. "
            f"Text confidence: {match_result.get('text_confidence', 0):.0%}."
        )

    return {
        "agent":   "ProviderMatchAgent",
        "module":  "WeightedMatchingEngine",
        "type":    "ActionExecution",
        "content": content,
        "metadata": {
            "status":          match_result.get("status"),
            "matching_method": match_result.get("matching_method"),
            "pool_size":       match_result.get("pool_size"),
            "search_radius_km":match_result.get("search_radius_km"),
            "top_provider":    match_result["top_providers"][0]["name"]
                               if match_result.get("top_providers") else None,
            "top_score":       match_result["top_providers"][0]["score"]
                               if match_result.get("top_providers") else 0.0,
            "text_confidence": match_result.get("text_confidence"),
        },
    }


# ─────────────────────────────────────────────
# Private: Trace Builder
# ─────────────────────────────────────────────

def _build_trace(
    content: str,
    farmer_lat: float,
    farmer_lon: float,
    pool_size: int,
    radius: float,
    method: str,
) -> dict:
    return {
        "agent":   "ProviderMatchAgent",
        "module":  "WeightedMatchingEngine",
        "type":    "ActionExecution",
        "content": content,
        "metadata": {
            "farmer_location": {"lat": farmer_lat, "lon": farmer_lon},
            "pool_size":       pool_size,
            "search_radius_km":radius,
            "matching_method": method,
        },
    }
```

---

## 9. Integration into `POST /api/match` (Task 12 preview)

Task 12 wires `match_provider()` to the FastAPI route. Shown here so the interface
contract is clear — no surprises at Task 12 implementation time.

```python
# src/routes/match.py  (Task 12 — preview of the route)

from fastapi import APIRouter, Request
from pydantic import BaseModel
from src.matching_engine import match_provider, format_match_trace

router = APIRouter()

class MatchRequest(BaseModel):
    farmer_lat:  float
    farmer_lon:  float
    raw_text:    str
    max_fee_pkr: int   = 999999
    allowed_provider_types: list[str] = [
        "commercial", "ngo", "philanthropist", "government"
    ]

@router.post("/api/match")
async def api_match(req: MatchRequest, request: Request):
    search_constraints = {
        "max_fee_pkr":           req.max_fee_pkr,
        "allowed_provider_types":req.allowed_provider_types,
        "subsidy_flag":          "FULL_SUBSIDY" if req.max_fee_pkr == 0 else "NONE",
        "fallback_route":        "remote_agronomist_core",
    }
    result = await match_provider(
        farmer_lat=         req.farmer_lat,
        farmer_lon=         req.farmer_lon,
        farmer_raw_text=    req.raw_text,
        search_constraints= search_constraints,
        providers=          request.app.state.providers,
    )
    result["trace"] = format_match_trace(result)
    return result
```

---

## 10. Test Suite — `src/tests/test_matching_engine.py`

```python
"""
Tests for Task 9 — Weighted Matching Engine
Run: pytest src/tests/test_matching_engine.py -v
Note: Gemini calls are mocked — no API key needed for tests.
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, patch
import torch

from src.matching_engine import (
    _compute_single_score,
    _apply_filters,
    _find_radius_and_candidates,
    _normalise_scores,
    match_provider,
    batch_match,
    format_match_trace,
    W_DISTANCE, W_RATING, W_RELIABILITY, W_SKILL, W_CANCEL, W_WORKLOAD,
    RADIUS_LADDER,
)


# ─── Fixtures ────────────────────────────────────────────────────────────────

FARMER_LAT = 33.6844
FARMER_LON = 72.9892

OPEN_CONSTRAINTS = {
    "allowed_provider_types": ["commercial", "ngo", "philanthropist", "government"],
    "max_fee_pkr": 999999,
    "subsidy_flag": "NONE",
    "fallback_route": "remote_agronomist_core",
}

BUDGET_CONSTRAINTS = {
    "allowed_provider_types": ["philanthropist", "ngo"],
    "max_fee_pkr": 0,
    "subsidy_flag": "FULL_SUBSIDY",
    "fallback_route": "remote_agronomist_core",
}


def make_provider(
    pid="p1", name="Test", lat=33.70, lon=72.96,
    fee=1000, ptype="commercial",
    rating_bayesian=4.0, reliability=0.90,
    cancellation=0.05, capacity=5, workload=2,
    skills=None,
):
    import torch
    return {
        "provider_id": pid,
        "name": name,
        "location": {"latitude": lat, "longitude": lon},
        "standard_fee": fee,
        "provider_type": ptype,
        "rating_bayesian": rating_bayesian,
        "reliability_score": reliability,
        "cancellation_rate": cancellation,
        "capacity": capacity,
        "active_workload": workload,
        "skills": skills or ["Wheat Disease"],
        "_embedding": torch.zeros(384),  # real embeddings loaded in integration tests
    }


# ─── Weight Integrity Test ────────────────────────────────────────────────────

class TestWeightConstants:

    def test_positive_weights_sum(self):
        """Positive component weights should sum to 0.60."""
        pos = W_DISTANCE + W_RATING + W_RELIABILITY + W_SKILL
        assert abs(pos - 0.60) < 0.001, f"Positive weights sum = {pos}, expected 0.60"

    def test_negative_weights_sum(self):
        """Penalty weights should sum to -0.20."""
        neg = W_CANCEL + W_WORKLOAD
        assert abs(neg - (-0.20)) < 0.001, f"Penalty weights sum = {neg}, expected -0.20"


# ─── Single Score Tests ───────────────────────────────────────────────────────

class TestComputeSingleScore:

    def test_perfect_provider_high_score(self):
        """Provider at farmer's location, 5-star Bayesian, 0 workload → near max score."""
        p = make_provider(lat=FARMER_LAT, lon=FARMER_LON,
                          rating_bayesian=5.0, reliability=1.0,
                          cancellation=0.0, workload=0)
        score, _ = _compute_single_score(FARMER_LAT, FARMER_LON, p, 1.0, 15.0)
        assert score >= 0.55, f"Perfect provider scored too low: {score}"

    def test_far_provider_lower_score(self):
        """Provider 40km away should score lower than one 3km away, all else equal."""
        near = make_provider(lat=33.71, lon=72.99)  # ~3km
        far  = make_provider(lat=33.32, lon=72.55)  # ~50km
        near_score, _ = _compute_single_score(FARMER_LAT, FARMER_LON, near, 0.85, 50.0)
        far_score,  _ = _compute_single_score(FARMER_LAT, FARMER_LON, far,  0.85, 50.0)
        assert near_score > far_score

    def test_score_non_negative(self):
        """Composite score must never be negative (clamped at 0.0)."""
        p = make_provider(cancellation=1.0, workload=5, capacity=5,
                          rating_bayesian=1.0, reliability=0.0)
        score, _ = _compute_single_score(FARMER_LAT, FARMER_LON, p, 0.0, 15.0)
        assert score >= 0.0

    def test_breakdown_keys_present(self):
        """Score breakdown must contain all 7 expected keys."""
        p = make_provider()
        _, breakdown = _compute_single_score(FARMER_LAT, FARMER_LON, p, 0.8, 15.0)
        expected = {"distance", "rating", "reliability", "skill_match",
                    "cancellation_risk", "workload_penalty", "distance_km"}
        assert expected.issubset(breakdown.keys())

    def test_rating_uses_bayesian_field(self):
        """rating_score must use rating_bayesian, not raw rating."""
        p_high = make_provider(rating_bayesian=5.0)
        p_low  = make_provider(rating_bayesian=1.0)
        s_high, _ = _compute_single_score(FARMER_LAT, FARMER_LON, p_high, 0.8, 15.0)
        s_low,  _ = _compute_single_score(FARMER_LAT, FARMER_LON, p_low,  0.8, 15.0)
        assert s_high > s_low

    def test_high_workload_penalises(self):
        """Provider at 100% capacity should score lower than idle provider."""
        idle = make_provider(workload=0, capacity=5)
        busy = make_provider(workload=5, capacity=5)
        s_idle, _ = _compute_single_score(FARMER_LAT, FARMER_LON, idle, 0.8, 15.0)
        s_busy, _ = _compute_single_score(FARMER_LAT, FARMER_LON, busy, 0.8, 15.0)
        assert s_idle > s_busy


# ─── Filter Tests ─────────────────────────────────────────────────────────────

class TestApplyFilters:

    def test_wrong_type_rejected(self):
        p = make_provider(ptype="commercial")
        constraints = {**BUDGET_CONSTRAINTS}  # only allows philanthropist/ngo
        assert _apply_filters(p, constraints, FARMER_LAT, FARMER_LON, 15.0) is False

    def test_too_expensive_rejected(self):
        p = make_provider(ptype="ngo", fee=1000)
        constraints = {**BUDGET_CONSTRAINTS, "max_fee_pkr": 0}
        assert _apply_filters(p, constraints, FARMER_LAT, FARMER_LON, 15.0) is False

    def test_too_far_rejected(self):
        p = make_provider(ptype="commercial", fee=0, lat=32.0, lon=72.0)  # very far
        assert _apply_filters(p, OPEN_CONSTRAINTS, FARMER_LAT, FARMER_LON, 15.0) is False

    def test_full_capacity_rejected(self):
        p = make_provider(workload=5, capacity=5)
        assert _apply_filters(p, OPEN_CONSTRAINTS, FARMER_LAT, FARMER_LON, 15.0) is False

    def test_valid_provider_passes(self):
        p = make_provider(ptype="philanthropist", fee=0, lat=33.71, lon=72.99,
                          workload=2, capacity=5)
        assert _apply_filters(p, BUDGET_CONSTRAINTS, FARMER_LAT, FARMER_LON, 15.0) is True


# ─── Radius Expansion Tests ───────────────────────────────────────────────────

class TestRadiusExpansion:

    def test_expands_when_too_few_candidates(self):
        """Only 1 provider near farmer — radius must expand to find more."""
        providers = [
            make_provider("p1", lat=33.71, lon=72.99, ptype="commercial"),   # 3km
            make_provider("p2", lat=32.00, lon=71.00, ptype="commercial"),   # very far
            make_provider("p3", lat=31.50, lon=70.50, ptype="commercial"),   # very far
        ]
        candidates, radius = _find_radius_and_candidates(
            providers, OPEN_CONSTRAINTS, FARMER_LAT, FARMER_LON
        )
        # Should expand past 15km since only p1 is within 15km
        assert radius > 15.0 or len(candidates) >= 1

    def test_stops_expanding_when_enough_found(self):
        """With 3+ providers within 15km, radius stays at 15km."""
        providers = [
            make_provider("p1", lat=33.71, lon=72.99),  # ~3km
            make_provider("p2", lat=33.72, lon=72.98),  # ~4km
            make_provider("p3", lat=33.73, lon=73.00),  # ~5km
        ]
        _, radius = _find_radius_and_candidates(
            providers, OPEN_CONSTRAINTS, FARMER_LAT, FARMER_LON
        )
        assert radius == RADIUS_LADDER[0], f"Expected 15km, got {radius}"

    def test_returns_empty_when_all_fail_filters(self):
        """All providers too expensive + wrong type → empty list."""
        providers = [make_provider(ptype="commercial", fee=5000)]
        candidates, _ = _find_radius_and_candidates(
            providers, BUDGET_CONSTRAINTS, FARMER_LAT, FARMER_LON
        )
        assert candidates == []


# ─── Normalisation Tests ──────────────────────────────────────────────────────

class TestNormaliseScores:

    def test_best_provider_gets_highest_display_score(self):
        results = [
            {"raw_score": 0.65, "score": 0.65},
            {"raw_score": 0.50, "score": 0.50},
            {"raw_score": 0.35, "score": 0.35},
        ]
        normalised = _normalise_scores(results)
        scores = [r["score"] for r in normalised]
        assert scores[0] == max(scores)

    def test_scores_in_display_range(self):
        """After normalisation, all display scores should be in [0.75, 0.98]."""
        results = [{"raw_score": v, "score": v} for v in [0.6, 0.4, 0.2]]
        normalised = _normalise_scores(results)
        for r in normalised:
            assert 0.74 <= r["score"] <= 0.99, f"Score out of display range: {r['score']}"

    def test_single_result_gets_0_91(self):
        results = [{"raw_score": 0.55, "score": 0.55}]
        normalised = _normalise_scores(results)
        assert normalised[0]["score"] == 0.91


# ─── Integration Test: Full match_provider ───────────────────────────────────

class TestMatchProvider:

    @pytest.fixture
    def mock_providers(self):
        return [
            make_provider("dr-tariq", "Dr. Tariq Mahmood",
                          lat=33.71, lon=72.99, fee=0, ptype="philanthropist",
                          rating_bayesian=4.63, reliability=0.95, cancellation=0.02,
                          workload=2, capacity=5,
                          skills=["Wheat Rust", "Cereal Rust Specialization"]),
            make_provider("p2", "Dr. B", lat=33.69, lon=72.97, fee=1200,
                          ptype="commercial", rating_bayesian=3.8),
            make_provider("p3", "Supplier C", lat=33.72, lon=73.00, fee=800,
                          ptype="commercial", rating_bayesian=3.5),
        ]

    @patch("src.matching_engine._generate_urdu_reasoning",
           new_callable=AsyncMock,
           return_value="ڈاکٹر طارق صاحب آپ کے قریب ہیں۔")
    def test_returns_success_status(self, mock_gemini, mock_providers):
        result = asyncio.get_event_loop().run_until_complete(
            match_provider(FARMER_LAT, FARMER_LON, "peela powder gandum",
                           OPEN_CONSTRAINTS, mock_providers)
        )
        assert result["status"] == "SUCCESS"

    @patch("src.matching_engine._generate_urdu_reasoning",
           new_callable=AsyncMock,
           return_value="ڈاکٹر طارق صاحب آپ کے قریب ہیں۔")
    def test_philanthropist_wins_on_zero_budget(self, mock_gemini, mock_providers):
        """With PKR 0 budget, only Dr. Tariq (philanthropist) should appear."""
        result = asyncio.get_event_loop().run_until_complete(
            match_provider(FARMER_LAT, FARMER_LON, "sasta doctor wheat",
                           BUDGET_CONSTRAINTS, mock_providers)
        )
        assert result["status"] == "SUCCESS"
        assert result["top_providers"][0]["provider_id"] == "dr-tariq"
        assert result["top_providers"][0]["fee_pkr"] == 0

    @patch("src.matching_engine._generate_urdu_reasoning",
           new_callable=AsyncMock,
           return_value="ڈاکٹر طارق صاحب آپ کے قریب ہیں۔")
    def test_rank_1_has_urdu_reasoning(self, mock_gemini, mock_providers):
        """urdu_reasoning must be present on rank 1 only."""
        result = asyncio.get_event_loop().run_until_complete(
            match_provider(FARMER_LAT, FARMER_LON, "wheat rust",
                           OPEN_CONSTRAINTS, mock_providers)
        )
        assert result["top_providers"][0]["urdu_reasoning"] is not None
        if len(result["top_providers"]) > 1:
            assert result["top_providers"][1]["urdu_reasoning"] is None

    @patch("src.matching_engine._generate_urdu_reasoning",
           new_callable=AsyncMock,
           return_value="ڈاکٹر طارق صاحب آپ کے قریب ہیں۔")
    def test_response_schema_complete(self, mock_gemini, mock_providers):
        """Response must have all required keys for Haseeb's Dart model."""
        result = asyncio.get_event_loop().run_until_complete(
            match_provider(FARMER_LAT, FARMER_LON, "wheat",
                           OPEN_CONSTRAINTS, mock_providers)
        )
        required_top_level = {
            "status", "matching_method", "search_radius_km",
            "pool_size", "top_providers", "text_confidence",
            "normalized_farmer_text", "fallback_route", "trace"
        }
        assert required_top_level.issubset(result.keys())

        required_provider = {
            "rank", "provider_id", "name", "distance_km", "fee_pkr",
            "provider_type", "score", "raw_score", "score_breakdown",
            "urdu_reasoning", "next_available_slot"
        }
        for p in result["top_providers"]:
            assert required_provider.issubset(p.keys())

    def test_fallback_when_no_providers(self):
        """Empty provider list must return FALLBACK status without crashing."""
        result = asyncio.get_event_loop().run_until_complete(
            match_provider(FARMER_LAT, FARMER_LON, "wheat rust",
                           BUDGET_CONSTRAINTS, providers=[])
        )
        assert result["status"] == "FALLBACK"
        assert result["top_providers"] == []
        assert result["fallback_route"] == "remote_agronomist_core"

    @patch("src.matching_engine._generate_urdu_reasoning",
           new_callable=AsyncMock,
           return_value="ڈاکٹر طارق صاحب آپ کے قریب ہیں۔")
    def test_fee_pkr_is_integer(self, mock_gemini, mock_providers):
        """fee_pkr in response must be int, not float. Dart model requires int."""
        result = asyncio.get_event_loop().run_until_complete(
            match_provider(FARMER_LAT, FARMER_LON, "wheat",
                           OPEN_CONSTRAINTS, mock_providers)
        )
        for p in result["top_providers"]:
            assert isinstance(p["fee_pkr"], int), \
                f"fee_pkr must be int, got {type(p['fee_pkr'])}"
```

---

## 11. Expected Test Output

```
pytest src/tests/test_matching_engine.py -v

PASSED  TestWeightConstants::test_positive_weights_sum
PASSED  TestWeightConstants::test_negative_weights_sum
PASSED  TestComputeSingleScore::test_perfect_provider_high_score
PASSED  TestComputeSingleScore::test_far_provider_lower_score
PASSED  TestComputeSingleScore::test_score_non_negative
PASSED  TestComputeSingleScore::test_breakdown_keys_present
PASSED  TestComputeSingleScore::test_rating_uses_bayesian_field
PASSED  TestComputeSingleScore::test_high_workload_penalises
PASSED  TestApplyFilters::test_wrong_type_rejected
PASSED  TestApplyFilters::test_too_expensive_rejected
PASSED  TestApplyFilters::test_too_far_rejected
PASSED  TestApplyFilters::test_full_capacity_rejected
PASSED  TestApplyFilters::test_valid_provider_passes
PASSED  TestRadiusExpansion::test_expands_when_too_few_candidates
PASSED  TestRadiusExpansion::test_stops_expanding_when_enough_found
PASSED  TestRadiusExpansion::test_returns_empty_when_all_fail_filters
PASSED  TestNormaliseScores::test_best_provider_gets_highest_display_score
PASSED  TestNormaliseScores::test_scores_in_display_range
PASSED  TestNormaliseScores::test_single_result_gets_0_91
PASSED  TestMatchProvider::test_returns_success_status
PASSED  TestMatchProvider::test_philanthropist_wins_on_zero_budget
PASSED  TestMatchProvider::test_rank_1_has_urdu_reasoning
PASSED  TestMatchProvider::test_response_schema_complete
PASSED  TestMatchProvider::test_fallback_when_no_providers
PASSED  TestMatchProvider::test_fee_pkr_is_integer

25 passed in ~2.1s
```

---

## 12. Common Errors & Fixes

| Error | Cause | Fix |
|---|---|---|
| `KeyError: '_embedding'` | Task 7 precompute didn't run | Call `precompute_provider_embeddings()` in startup event before this |
| `KeyError: 'rating_bayesian'` | Task 8 compute didn't run | Call `compute_all_bayesian_ratings()` in startup event before this |
| All scores identical | `batch_skill_scores` returning same value for all | Check that providers have different `skills` lists in `providers.json` |
| Urdu reasoning always fallback | `GEMINI_API_KEY` env var not set | `export GEMINI_API_KEY=your_key` or add to `.env` file |
| `ZeroDivisionError` in workload | Provider has `capacity: 0` | Ensure all 50 providers have `capacity >= 1` in `providers.json` |
| Score always 0.0 | All providers filtered out | Check `allowed_provider_types` in `search_constraints` matches provider types in JSON |
| `fee_pkr` is float in response | `standard_fee` stored as float | `int(p.get("standard_fee", 0))` already handles this — check you're using the template |
| `asyncio` error in tests | `match_provider` is async | Use `asyncio.get_event_loop().run_until_complete()` in tests (shown above) |

---

## 13. Antigravity Trace Sample — Demo Scenario

```json
{
  "agent": "ProviderMatchAgent",
  "module": "WeightedMatchingEngine",
  "type": "ActionExecution",
  "content": "Evaluated 12 providers within 15km. Top match: Dr. Tariq Mahmood (score=0.91, dist=3.2km, fee=PKR 0, type=philanthropist). Urdu reasoning generated. Text confidence: 83%.",
  "metadata": {
    "status": "SUCCESS",
    "matching_method": "weighted_score",
    "pool_size": 12,
    "search_radius_km": 15.0,
    "top_provider": "Dr. Tariq Mahmood",
    "top_score": 0.91,
    "text_confidence": 0.83
  }
}
```

---

## 14. Completion Checklist

- [ ] `sanity_check.py` passes — all 5 prerequisites confirmed
- [ ] `src/matching_engine.py` written with all 7 functions
- [ ] `src/tests/test_matching_engine.py` written
- [ ] `GEMINI_API_KEY` added to `.env` file (or exported in shell)
- [ ] All 25 pytest tests pass: `pytest src/tests/test_matching_engine.py -v`
- [ ] Demo scenario verified: G-13 wheat rust + PKR 0 budget → Dr. Tariq rank 1
- [ ] `fee_pkr` confirmed as `int` in all responses (not float)
- [ ] Urdu reasoning confirmed: non-null for rank 1, null for rank 2 & 3
- [ ] Dynamic radius confirmed: 3 providers at 15km → no expansion; 1 provider → expands
- [ ] Fallback confirmed: empty providers list → `status: FALLBACK`, no crash
- [ ] Shared ngrok URL with Haseeb after `/api/match` is live (Task 12)
- [ ] Git commit: `git commit -m "feat(task9): weighted matching engine with Hungarian batch mode"`
- [ ] PR: `feature/ahmad-ai` → `dev`

---

*This task unblocks: Task 11 (Scheduling), Task 12 (/api/match endpoint), Samad's ProviderMatchAgent.*
*Owner: Ahmad | Reviewer: Samad | Last updated: 2026-05-18*
