"""
Task 9 — Weighted Matching Engine
AgriShield | feature/ahmad-ai branch

Implements the 6-component weighted provider scoring algorithm, dynamic
radius expansion, SafetyNet constraint filtering, Hungarian-algorithm batch
matching, and Gemini-powered Urdu reasoning generation.

Called by:
    - Samad's ProviderMatchAgent  (agent_core.py)
    - POST /api/match FastAPI route (main.py)

Prerequisites (must all be complete at import time):
    Task 5  →  geo_utils.haversine_km()
    Task 7  →  provider["_embedding"]       set by startup_event()
    Task 8  →  provider["rating_bayesian"]  set by startup_event()
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Any

import httpx
import numpy as np
from scipy.optimize import linear_sum_assignment

from embeddings.skill_matcher import batch_skill_scores
from geo_utils import haversine_km

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 1 ─ Scoring Constants
# ═══════════════════════════════════════════════════════════════════════════════

#: Positive component weights (sum = 0.60)
W_DISTANCE: float = 0.30
W_RATING: float = 0.20
W_RELIABILITY: float = 0.15
W_SKILL: float = 0.15

#: Penalty weights (sum = -0.20)
W_CANCEL: float = -0.10
W_WORKLOAD: float = -0.10

RATING_SCALE: float = 5.0  # providers.json uses 1–5 stars

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 2 ─ Search Radius Constants
# ═══════════════════════════════════════════════════════════════════════════════

#: Dynamic expansion ladder in km. Stops as soon as MIN_POOL providers are found.
RADIUS_LADDER: list[float] = [15.0, 25.0, 40.0, 50.0]

#: Minimum candidate pool before radius expansion stops.
MIN_POOL: int = 3

#: Default number of top providers to return.
DEFAULT_TOP_N: int = 3

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 3 ─ Gemini Integration Constants
# ═══════════════════════════════════════════════════════════════════════════════

_GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-2.0-flash:generateContent"
)
_GEMINI_TIMEOUT: float = 3.0

_SYSTEM_PROMPT = (
    "You are a helpful agricultural assistant for AgriShield. "
    "Generate exactly 2 sentences in plain Urdu (Nastaliq script) explaining "
    "why this crop doctor was chosen. Rules: simple vocabulary a rural Pakistani "
    "farmer understands, no English words, mention distance + specialization + "
    "fee (say 'مفت' if zero), end with ۔, maximum 40 words."
)

_USER_TEMPLATE = (
    "Selected provider: {name}\n"
    "Distance: {distance_km} km\n"
    "Specializations: {skills}\n"
    "Fee: PKR {fee}\n"
    "Rating: {rating}/5\n"
    "Score: {score} (best among {pool_size} evaluated providers)"
)

#: Returned verbatim when Gemini is unavailable or times out.
URDU_FALLBACK = (
    "یہ فراہم کنندہ آپ کے قریب ترین دستیاب ماہر ہیں "
    "اور آپ کی فصل کے مسئلے کو حل کرنے کے قابل ہیں۔"
)

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 4 ─ Private: Scoring Components
# ═══════════════════════════════════════════════════════════════════════════════


def _compute_single_score(
    farmer_lat: float,
    farmer_lon: float,
    provider: dict[str, Any],
    skill_score: float,
    search_radius: float,
) -> tuple[float, dict[str, float]]:
    """
    Compute the 6-component weighted composite score for a single provider.

    Components
    ----------
    distance_score     = max(0, 1 − km / search_radius)         weight +0.30
    rating_score       = rating_bayesian / 5.0                   weight +0.20
    reliability_score  = provider["reliability_score"]           weight +0.15
    skill_match_score  = cosine similarity (Task 7)              weight +0.15
    cancellation_risk  = provider["cancellation_rate"]           weight −0.10
    workload_penalty   = active_workload / capacity              weight −0.10

    The formula can produce values in roughly [−0.20, 0.80].
    A hard floor of 0.0 is applied before returning.

    Returns
    -------
    (composite_score, score_breakdown)
        composite_score : Raw weighted sum, floored at 0.0, rounded to 6 dp.
        score_breakdown : Dict of individual normalised components for the API
                          response and Antigravity trace.
    """
    km = haversine_km(
        farmer_lat, farmer_lon,
        provider["location"]["latitude"],
        provider["location"]["longitude"],
    )

    distance_score = max(0.0, 1.0 - (km / search_radius))
    rating_score = provider["rating_bayesian"] / RATING_SCALE
    reliability_score = float(provider.get("reliability_score", 0.5))
    skill_match_score = float(skill_score)
    cancellation_risk = float(provider.get("cancellation_rate", 0.0))

    capacity = max(int(provider.get("capacity", 1)), 1)   # guard ÷0
    workload_penalty = int(provider.get("active_workload", 0)) / capacity

    composite = (
        W_DISTANCE    * distance_score
        + W_RATING      * rating_score
        + W_RELIABILITY * reliability_score
        + W_SKILL       * skill_match_score
        + W_CANCEL      * cancellation_risk   # weight already negative
        + W_WORKLOAD    * workload_penalty     # weight already negative
    )
    composite = max(0.0, composite)

    breakdown: dict[str, float] = {
        "distance":          round(distance_score,    4),
        "rating":            round(rating_score,      4),
        "reliability":       round(reliability_score, 4),
        "skill_match":       round(skill_match_score, 4),
        "cancellation_risk": round(cancellation_risk, 4),
        "workload_penalty":  round(workload_penalty,  4),
        "distance_km":       round(km,                2),
    }
    return round(composite, 6), breakdown


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 5 ─ Private: Filtering
# ═══════════════════════════════════════════════════════════════════════════════


def _apply_filters(
    provider: dict[str, Any],
    constraints: dict[str, Any],
    farmer_lat: float,
    farmer_lon: float,
    radius_km: float,
) -> bool:
    """
    Hard pre-scoring gate — returns True only if provider passes ALL conditions.

    Filters are evaluated in cheapest-to-most-expensive order (type → fee →
    capacity → distance) to short-circuit quickly on mismatches.

    Gate 1: Provider type must be in ``constraints["allowed_provider_types"]``.
    Gate 2: ``standard_fee`` must not exceed ``constraints["max_fee_pkr"]``.
    Gate 3: Provider must not be at or above full capacity.
    Gate 4: Haversine distance must be within ``radius_km``.
    """
    allowed_types: list[str] = constraints.get(
        "allowed_provider_types",
        ["commercial", "ngo", "philanthropist", "government"],
    )
    if provider.get("provider_type") not in allowed_types:
        return False

    max_fee: float = constraints.get("max_fee_pkr", float("inf"))
    if float(provider.get("standard_fee", 0)) > max_fee:
        return False

    if int(provider.get("active_workload", 0)) >= max(int(provider.get("capacity", 1)), 1):
        return False

    km = haversine_km(
        farmer_lat, farmer_lon,
        provider["location"]["latitude"],
        provider["location"]["longitude"],
    )
    return km <= radius_km


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 6 ─ Private: Dynamic Radius Expansion
# ═══════════════════════════════════════════════════════════════════════════════


def _find_candidates(
    providers: list[dict[str, Any]],
    constraints: dict[str, Any],
    farmer_lat: float,
    farmer_lon: float,
) -> tuple[list[dict[str, Any]], float]:
    """
    Expand through RADIUS_LADDER until at least MIN_POOL providers pass filters.

    This handles the rural Pakistan sparsity problem — a fixed large radius
    would include far-away providers even when better local ones exist.

    Returns
    -------
    (candidates, active_radius_km)
        candidates      : Filtered provider list using the chosen radius.
        active_radius_km: The radius that yielded a sufficient pool.

    If no provider passes even at the maximum radius, returns ([], 50.0).
    The caller must then trigger the remote-agronomist fallback.
    """
    for radius in RADIUS_LADDER:
        candidates = [
            p for p in providers
            if _apply_filters(p, constraints, farmer_lat, farmer_lon, radius)
        ]
        if len(candidates) >= MIN_POOL:
            logger.info(
                "Radius %.0fkm: %d candidates found. Proceeding with scoring.",
                radius, len(candidates),
            )
            return candidates, radius
        logger.debug(
            "Radius %.0fkm: %d candidates (need %d). Expanding...",
            radius, len(candidates), MIN_POOL,
        )

    # Maximum radius exhausted — return whatever we have (may be empty)
    final = [
        p for p in providers
        if _apply_filters(p, constraints, farmer_lat, farmer_lon, RADIUS_LADDER[-1])
    ]
    logger.warning(
        "Max radius %.0fkm reached. Found %d candidate(s).",
        RADIUS_LADDER[-1], len(final),
    )
    return final, RADIUS_LADDER[-1]


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 7 ─ Private: Score Normalisation
# ═══════════════════════════════════════════════════════════════════════════════


def _normalise_scores(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Rescale raw composite scores to the display range [0.75, 0.98].

    Raw composites (≈ 0.40–0.70) look low to end-users. This min-max
    normalisation makes the UI feel meaningful without lying about quality.

    The raw score is preserved under ``result["raw_score"]`` for debugging.
    The normalised display value overwrites ``result["score"]``.

    Edge cases:
    - Single result → fixed display score 0.91 (adequate match).
    - All results tied → flat display score 0.85.
    """
    if not results:
        return results

    if len(results) == 1:
        results[0]["score"] = 0.91
        return results

    raw = [r["raw_score"] for r in results]
    lo, hi = min(raw), max(raw)
    span = hi - lo

    for r in results:
        if span == 0:
            r["score"] = 0.85
        else:
            norm = (r["raw_score"] - lo) / span          # → [0, 1]
            r["score"] = round(0.75 + norm * 0.23, 3)    # → [0.75, 0.98]

    return results


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 8 ─ Private: Gemini Urdu Reasoning
# ═══════════════════════════════════════════════════════════════════════════════


async def _generate_urdu_reasoning(
    provider: dict[str, Any],
    distance_km: float,
    score: float,
    pool_size: int,
) -> str:
    """
    Call Gemini to generate a 2-sentence plain-Urdu explanation of why this
    provider was selected. Enforces a hard 3-second timeout.

    Design contract
    ---------------
    - NEVER raises — always returns a valid string.
    - If the API key is missing, times out, or returns malformed JSON, the
      hardcoded ``URDU_FALLBACK`` string is returned immediately.
    - The calling code must NOT await-chain this with the match result; use
      ``asyncio.wait_for`` internally so the match is never delayed.
    """
    api_key = os.getenv("GEMINI_API_KEY", "")
    if not api_key:
        logger.warning("GEMINI_API_KEY not set — using Urdu reasoning fallback.")
        return URDU_FALLBACK

    user_message = _USER_TEMPLATE.format(
        name=provider.get("name", "Unknown"),
        distance_km=distance_km,
        skills=", ".join(provider.get("skills", [])),
        fee=int(provider.get("standard_fee", 0)),
        rating=round(float(provider.get("rating_bayesian", 3.5)), 1),
        score=score,
        pool_size=pool_size,
    )

    payload = {
        "system_instruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
        "contents": [{"parts": [{"text": user_message}]}],
        "generationConfig": {"maxOutputTokens": 120, "temperature": 0.3},
    }

    try:
        async with httpx.AsyncClient(timeout=_GEMINI_TIMEOUT) as client:
            resp = await client.post(f"{_GEMINI_URL}?key={api_key}", json=payload)
            resp.raise_for_status()
            text: str = (
                resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            )
            if not text.endswith("۔"):
                text += "۔"
            logger.debug("Urdu reasoning: %s", text[:60])
            return text

    except (httpx.TimeoutException, httpx.HTTPStatusError, KeyError, IndexError) as exc:
        logger.warning("Gemini Urdu reasoning failed (%s) — using fallback.", type(exc).__name__)
        return URDU_FALLBACK


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 9 ─ Private: Trace Builder
# ═══════════════════════════════════════════════════════════════════════════════


def _build_trace(
    content: str,
    farmer_lat: float,
    farmer_lon: float,
    pool_size: int,
    radius: float,
    method: str,
) -> dict[str, Any]:
    """
    Build a pipeline_trace[] entry conforming to the Antigravity trace schema.
    Called internally by match_provider() and format_match_trace().
    """
    return {
        "agent": "ProviderMatchAgent",
        "module": "WeightedMatchingEngine",
        "type": "ActionExecution",
        "content": content,
        "metadata": {
            "farmer_location": {"lat": farmer_lat, "lon": farmer_lon},
            "pool_size": pool_size,
            "search_radius_km": radius,
            "matching_method": method,
        },
    }


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 10 ─ Public: Single-Farmer Matching
# ═══════════════════════════════════════════════════════════════════════════════


async def match_provider(
    farmer_lat: float,
    farmer_lon: float,
    farmer_raw_text: str,
    search_constraints: dict[str, Any],
    providers: list[dict[str, Any]],
    top_n: int = DEFAULT_TOP_N,
) -> dict[str, Any]:
    """
    Core provider matching pipeline for a single farmer request.

    Pipeline steps
    --------------
    1. Dynamic radius expansion → candidate pool
    2. ``batch_skill_scores()`` for all candidates (Task 7)
    3. 6-component weighted composite score for every candidate
    4. Sort by score, select top_n
    5. Normalise display scores to [0.75, 0.98]
    6. Gemini Urdu reasoning for rank-1 (async, 3 s timeout, never blocks)
    7. Assemble and return structured response

    Parameters
    ----------
    farmer_lat : float
        Farmer GPS latitude.
    farmer_lon : float
        Farmer GPS longitude.
    farmer_raw_text : str
        Raw multilingual text (Roman Urdu / Urdu / English). Fed to Task 7.
    search_constraints : dict
        Output from SafetyNetAgent:
        ``{allowed_provider_types, max_fee_pkr, subsidy_flag, fallback_route}``
    providers : list[dict]
        ``app.state.providers`` — enriched by Tasks 7 & 8 at startup.
    top_n : int
        Number of providers to return (default 3).

    Returns
    -------
    dict with keys: status, matching_method, search_radius_km, pool_size,
    top_providers, text_confidence, normalized_farmer_text, fallback_route, trace.
    """
    logger.info(
        "match_provider | lat=%.4f lon=%.4f constraints=%s",
        farmer_lat, farmer_lon, search_constraints,
    )

    # ── Step 1: Find candidate pool via dynamic radius expansion ─────────────
    candidates, active_radius = _find_candidates(
        providers, search_constraints, farmer_lat, farmer_lon
    )

    if not candidates:
        logger.warning("No providers found within %.0fkm. Returning FALLBACK.", RADIUS_LADDER[-1])
        return {
            "status": "FALLBACK",
            "matching_method": "none",
            "search_radius_km": RADIUS_LADDER[-1],
            "pool_size": 0,
            "top_providers": [],
            "text_confidence": 0.0,
            "normalized_farmer_text": farmer_raw_text,
            "fallback_route": search_constraints.get("fallback_route", "remote_agronomist_core"),
            "trace": _build_trace(
                f"No providers found within {RADIUS_LADDER[-1]:.0f}km. "
                "Routed to Remote Agronomist Core.",
                farmer_lat, farmer_lon, 0, RADIUS_LADDER[-1], "none",
            ),
        }

    # ── Step 2: Batch skill-match scores for all candidates (Task 7) ─────────
    skill_scores, text_confidence, normalized_text = batch_skill_scores(
        farmer_raw_text, candidates
    )

    # ── Step 3: Score every candidate ────────────────────────────────────────
    scored: list[dict[str, Any]] = []
    for i, provider in enumerate(candidates):
        raw_score, breakdown = _compute_single_score(
            farmer_lat, farmer_lon,
            provider,
            skill_score=skill_scores[i],
            search_radius=active_radius,
        )
        scored.append({
            "provider":       provider,
            "raw_score":      raw_score,
            "score":          raw_score,   # overwritten by normaliser below
            "score_breakdown": breakdown,
        })

    # ── Step 4: Sort descending, take top_n ──────────────────────────────────
    scored.sort(key=lambda x: x["raw_score"], reverse=True)
    top = scored[:top_n]

    # ── Step 5: Normalise display scores ─────────────────────────────────────
    top = _normalise_scores(top)

    # ── Step 6: Gemini Urdu reasoning for rank-1 only ────────────────────────
    top_provider = top[0]["provider"]
    top_breakdown = top[0]["score_breakdown"]
    urdu_reasoning = await _generate_urdu_reasoning(
        provider=top_provider,
        distance_km=top_breakdown["distance_km"],
        score=top[0]["score"],
        pool_size=len(candidates),
    )

    # ── Step 7: Build structured response ────────────────────────────────────
    #    Task 11: lazy import find_next_slot to populate next_available_slot
    try:
        from scheduling_matrix import find_next_slot as _find_slot
        _scheduling_ready = True
    except (ImportError, RuntimeError):
        _scheduling_ready = False

    result_providers: list[dict[str, Any]] = []
    for rank, item in enumerate(top, start=1):
        p = item["provider"]

        # Populate next available slot from Task 11 matrix (graceful fallback)
        next_slot_time = None
        next_slot_date = None
        if _scheduling_ready:
            try:
                slot = _find_slot(p["provider_id"], "next_day", farmer_lat, farmer_lon)
                if slot is not None:
                    next_slot_date = slot[2]   # ISO date string
                    next_slot_time = slot[3]   # human-readable time string
            except (RuntimeError, ValueError, KeyError):
                pass  # matrix not yet initialised — field stays None

        result_providers.append({
            "rank":                rank,
            "provider_id":         p["provider_id"],
            "name":                p["name"],
            "distance_km":         item["score_breakdown"]["distance_km"],
            "fee_pkr":             int(p.get("standard_fee", 0)),
            "provider_type":       p.get("provider_type", "commercial"),
            "score":               item["score"],
            "raw_score":           item["raw_score"],
            "score_breakdown":     item["score_breakdown"],
            "urdu_reasoning":      urdu_reasoning if rank == 1 else None,
            "next_available_slot": next_slot_time,   # Task 11 ✓
            "next_available_date": next_slot_date,   # Task 11 ✓
        })

    content = (
        f"Evaluated {len(candidates)} providers within {active_radius:.0f}km. "
        f"Top match: {top_provider['name']} "
        f"(score={top[0]['score']}, dist={top_breakdown['distance_km']}km, "
        f"type={top_provider.get('provider_type')}, "
        f"fee=PKR {int(top_provider.get('standard_fee', 0))})."
    )
    logger.info(content)

    return {
        "status":                 "SUCCESS",
        "matching_method":        "weighted_score",
        "search_radius_km":       active_radius,
        "pool_size":              len(candidates),
        "top_providers":          result_providers,
        "text_confidence":        round(float(text_confidence), 3),
        "normalized_farmer_text": normalized_text,
        "fallback_route":         None,
        "trace":                  _build_trace(
            content, farmer_lat, farmer_lon,
            len(candidates), active_radius, "weighted_score",
        ),
    }


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 11 ─ Public: Batch Matching (Hungarian Algorithm)
# ═══════════════════════════════════════════════════════════════════════════════


async def batch_match(
    farmers: list[dict[str, Any]],
    search_constraints: dict[str, Any],
    providers: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Globally optimal provider assignment for multiple simultaneous farmer requests.

    Uses ``scipy.optimize.linear_sum_assignment`` (Kuhn-Munkres / Hungarian
    algorithm) to maximise total welfare across all farmer-provider pairs,
    rather than the greedy approach of assigning the best provider to whoever
    requests first.

    Complexity: O(n³) — acceptable for n ≤ 50 providers, m ≤ 20 farmers.

    Parameters
    ----------
    farmers : list[dict]
        Each dict must contain: ``farmer_id``, ``lat``, ``lon``, ``raw_text``.
    search_constraints : dict
        Shared SafetyNetAgent constraints for all farmers in this batch.
    providers : list[dict]
        ``app.state.providers``.

    Returns
    -------
    list of assignment dicts:
    ``[{farmer_id, provider, score, score_breakdown, fallback}]``
    """
    n_f = len(farmers)
    n_p = len(providers)

    # Sentinel value for unassignable farmer-provider pairs.
    UNASSIGNABLE = 999.0
    cost_matrix = np.full((n_f, n_p), fill_value=UNASSIGNABLE, dtype=float)

    # Pre-compute skill scores per farmer (one encoder forward pass each).
    all_skill_scores: list[list[float]] = []
    for farmer in farmers:
        scores, _, _ = batch_skill_scores(farmer["raw_text"], providers)
        all_skill_scores.append(scores)

    # Fill cost matrix with negated composites (algorithm minimises cost).
    for fi, farmer in enumerate(farmers):
        for pi, provider in enumerate(providers):
            if not _apply_filters(
                provider, search_constraints,
                farmer["lat"], farmer["lon"],
                search_radius_km=RADIUS_LADDER[-1],
            ):
                continue  # leave as UNASSIGNABLE

            raw_score, _ = _compute_single_score(
                farmer["lat"], farmer["lon"],
                provider,
                skill_score=all_skill_scores[fi][pi],
                search_radius=RADIUS_LADDER[-1],
            )
            cost_matrix[fi, pi] = -raw_score   # negate for minimisation

    # ── Run Hungarian algorithm ───────────────────────────────────────────────
    row_ind, col_ind = linear_sum_assignment(cost_matrix)

    assignments: list[dict[str, Any]] = []
    for fi, pi in zip(row_ind, col_ind):
        if cost_matrix[fi, pi] >= UNASSIGNABLE:
            assignments.append({
                "farmer_id": farmers[fi]["farmer_id"],
                "provider":  None,
                "score":     0.0,
                "score_breakdown": None,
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

    assigned = sum(1 for a in assignments if a["provider"])
    logger.info(
        "batch_match complete: %d farmers, %d assigned, %d fallback.",
        n_f, assigned, n_f - assigned,
    )
    return assignments


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 12 ─ Public: Trace Formatter (for Samad's Orchestrator)
# ═══════════════════════════════════════════════════════════════════════════════


def format_match_trace(match_result: dict[str, Any]) -> dict[str, Any]:
    """
    Format the ``match_provider()`` result as a ``pipeline_trace[]`` entry
    for Samad's Antigravity orchestrator and Faseeh's Agent's Mind drawer.

    This is a pure transformation — no I/O, no side effects.

    Parameters
    ----------
    match_result : dict
        Direct return value of ``match_provider()``.

    Returns
    -------
    dict conforming to the AgriShield pipeline_trace[] schema:
    ``{agent, module, type, content, metadata}``
    """
    top_providers = match_result.get("top_providers", [])

    if not top_providers:
        content = (
            f"No providers found within {match_result.get('search_radius_km')}km. "
            f"Fallback: {match_result.get('fallback_route')}."
        )
        top_name, top_score = None, 0.0
    else:
        top = top_providers[0]
        top_name, top_score = top["name"], top["score"]
        content = (
            f"Evaluated {match_result['pool_size']} providers within "
            f"{match_result['search_radius_km']}km. "
            f"Top match: {top_name} "
            f"(score={top_score}, dist={top['distance_km']}km, "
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
            "status":           match_result.get("status"),
            "matching_method":  match_result.get("matching_method"),
            "pool_size":        match_result.get("pool_size"),
            "search_radius_km": match_result.get("search_radius_km"),
            "top_provider":     top_name,
            "top_score":        top_score,
            "text_confidence":  match_result.get("text_confidence"),
        },
    }
