# Task 8 — Bayesian Rating Calculator
## Full Specification, Implementation Guide & Verification Checklist

> **Owner:** Ahmad (ML & Backend Engineer) | Branch: `feature/ahmad-ai`
> **Day:** 2 | Block: 4 (Morning, after Task 7 — ~1 hour total)
> **Criticality:** 🟡 MEDIUM-HIGH — feeds `rating_score` into `match_provider()` as 20% of
> the composite weighted score. Without Bayesian correction, a new provider with 1 five-star
> rating scores higher than a veteran with 200 four-star ratings. That breaks ranking integrity
> and judges can spot it immediately in the trace.
> **Dependency Status:** ✅ FULLY INDEPENDENT — requires only `providers.json` (your own Task 2).
> No Haseeb input. No Faseeh input. No Samad input. No external API calls.
> **Estimated time:** 45–60 minutes

---

## 1. Dependency Confirmation — Why This Task Needs Nothing From Teammates

| Potential Dependency | Needed? | Reason |
|---|---|---|
| `roman_urdu_dict.json` (Haseeb) | ❌ No | Only consumed by Task 7 NLP pipeline |
| Flutter app (Faseeh) | ❌ No | Bayesian score is computed server-side, stored in memory |
| Antigravity agents (Samad) | ❌ No | Agents read the score output, they don't produce it |
| Whisper / TFLite (Haseeb) | ❌ No | Vision/audio pipeline is separate from provider scoring |
| `providers.json` (Ahmad Task 2) | ✅ Yes | Must exist with `rating` and `rating_count` fields |
| Any database / SQLite | ❌ No | Runs entirely in memory at startup |
| Any REST endpoint | ❌ No | Pure utility function — no route of its own |

**Conclusion:** Start this immediately after Task 7. Zero blockers.

---

## 2. The Problem — Why Simple Averages Break Provider Ranking

### The New Provider Gaming Problem

Imagine two providers in `providers.json`:

| Provider | Ratings received | Raw average | Reality |
|---|---|---|---|
| Dr. Tariq (veteran) | 200 ratings → avg 4.2 | 4.2 / 5 = **0.840** | Genuinely reliable |
| New Supplier X | 1 rating → avg 5.0 | 5.0 / 5 = **1.000** | Completely unknown |

With a raw average, `New Supplier X` scores **higher** than Dr. Tariq on the rating component.
The matching engine would recommend an unknown new provider over a proven veteran.
Judges will notice this in the score_breakdown trace — it makes the system look naive.

### The Bayesian Solution

Bayesian average "shrinks" a provider's score toward a global prior mean when their sample
size is small, and lets the true mean dominate as more ratings accumulate.

```
Bayesian Average = (W × Prior_Mean + N × Provider_Mean) / (W + N)

Where:
  Prior_Mean  = global average rating across all providers (computed at startup)
  W           = prior weight (confidence in the prior = "how many phantom ratings we add")
  N           = actual number of ratings this provider has received
  Provider_Mean = this provider's raw arithmetic mean rating
```

### Visual Intuition

```
                         Provider gets more real ratings
                         ──────────────────────────────────►
                    │
  Bayesian Score    │    New provider (N=1)          Veteran (N=200)
                    │    ← pulled hard toward        → converges to
                    │       prior mean                  true mean
                    │
  Prior Mean (3.5)  ├────────────────────────────────────────────────
                    │
                    │    High uncertainty             High certainty
                    │    → shrink toward prior        → trust the data
                    │
```

### Worked Example with AgriShield Numbers

```
Global prior mean across 50 providers: 3.86 (computed at startup)
Prior weight W = 5 (we trust the prior as strongly as 5 actual ratings)

Dr. Tariq:     N=200, mean=4.2  → (5×3.86 + 200×4.2) / (5+200) = 859.30/205 = 4.191
New Supplier:  N=1,   mean=5.0  → (5×3.86 + 1×5.0)   / (5+1)   = 24.30/6    = 4.050

Result: Dr. Tariq (4.191) now correctly ranks above New Supplier (4.050). ✅
The more ratings accumulate, the less the prior matters.
```

---

## 3. Architecture — Where This Module Lives

```
src/
├── scoring_utils.py          ← This task lives here
│   ├── bayesian_rating()     ← Core formula (single provider)
│   ├── compute_all_bayesian_ratings()  ← Batch processor (all 50 at startup)
│   ├── global_prior_mean()   ← Computes mean across all providers
│   └── format_rating_trace() ← Antigravity trace formatter
│
├── embeddings/
│   └── skill_matcher.py      ← Task 7 (already done)
│
├── main.py                   ← Calls compute_all_bayesian_ratings() at startup
│                                alongside precompute_provider_embeddings()
│
└── matching_engine.py        ← Task 9: reads provider["rating_bayesian"]
                                 as rating_score = provider["rating_bayesian"] / 5.0
```

**Data flow:**

```
providers.json loaded by ProviderRepository (Task 4)
         │
         ▼
compute_all_bayesian_ratings(providers)    ← This task
         │
         ├── global_prior_mean(providers)  → 3.86
         │
         ├── for each provider:
         │     bayesian_rating(ratings, prior_mean, prior_weight)
         │     → stored as provider["rating_bayesian"]
         │
         ▼
app.state.providers (in memory, all 50 providers enriched)
         │
         ▼
match_provider() in matching_engine.py (Task 9)
         │
         rating_score = provider["rating_bayesian"] / 5.0  ← used here
```

---

## 4. Prior Weight — How to Choose `W`

The prior weight `W` controls how aggressively we shrink new providers toward the mean.
This is the only tunable hyperparameter in the module.

| W value | Effect | When to use |
|---|---|---|
| W = 1 | Very weak prior. Even 2–3 ratings escape the prior quickly. | Large platform, millions of ratings |
| **W = 5** | **Moderate prior. ~10 ratings needed to meaningfully trust provider.** | **AgriShield: 50 providers, hackathon scale ✅** |
| W = 10 | Strong prior. Provider needs ~20+ ratings to diverge meaningfully. | High-stakes medical/legal platforms |
| W = 20 | Very conservative. New providers stay near the mean for a long time. | Safety-critical applications |

**AgriShield uses W = 5.** Rationale: With 50 providers in a hackathon demo, most providers
will have between 0–30 mock ratings. W=5 gives meaningful differentiation without being so
weak that a single 5-star rating from a new provider can game the rankings.

---

## 5. Providers.json — Required Fields for This Task

Your `providers.json` (Task 2) must have these two fields on every provider object.
`rating_bayesian` does NOT need to exist in the file — it gets computed and added at runtime.

```json
{
  "provider_id": "dr-tariq-001",
  "name": "Dr. Tariq Mahmood",
  "rating": 4.8,
  "rating_count": 23,
  "rating_bayesian": null
}
```

| Field | Type | Required | Notes |
|---|---|---|---|
| `rating` | float | ✅ Yes | Raw average rating (1.0–5.0) |
| `rating_count` | int | ✅ Yes | Number of ratings received (0 = brand new) |
| `rating_bayesian` | float\|null | Auto-computed | Leave as null in JSON; overwritten at startup |

**For providers with 0 ratings** (brand new, never rated): set `rating = 0.0` and
`rating_count = 0`. The calculator handles this gracefully by returning exactly the
prior mean — a new provider starts at average, not at zero or five.

---

## 6. Complete Implementation — `src/scoring_utils.py`

```python
"""
Task 8 — Bayesian Rating Calculator
AgriShield | feature/ahmad-ai branch

Computes Bayesian-adjusted ratings for all 50 providers at server startup.
Prevents new providers with few ratings from gaming the matching score.

Formula:
    bayesian_avg = (W × prior_mean + N × provider_mean) / (W + N)

    W           = prior weight (default: 5 for AgriShield's scale)
    prior_mean  = global mean rating across all providers with ≥1 rating
    N           = number of ratings this provider has received
    provider_mean = provider's raw average rating

This module is consumed by:
    - main.py              → startup event (alongside Task 7 precompute)
    - matching_engine.py   → rating_score = provider["rating_bayesian"] / 5.0
    - AGRISHIELD_AGENTS.md → ProviderMatchAgent score_breakdown["rating"]
"""

from __future__ import annotations

import logging
import statistics
from typing import Optional

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────

# Prior weight: how many "phantom ratings" we add to shrink toward the global mean.
# W=5 is calibrated for AgriShield's 50-provider, hackathon-scale dataset.
# Increase to 10+ for production deployments with higher-stakes decisions.
DEFAULT_PRIOR_WEIGHT: int = 5

# Rating scale. All raw ratings in providers.json are on a 1.0–5.0 scale.
RATING_SCALE_MAX: float = 5.0
RATING_SCALE_MIN: float = 1.0

# Fallback prior mean if ALL providers have 0 ratings (edge case in fresh datasets).
FALLBACK_PRIOR_MEAN: float = 3.5


# ─────────────────────────────────────────────
# Global Prior Mean
# ─────────────────────────────────────────────

def global_prior_mean(providers: list[dict]) -> float:
    """
    Computes the global mean rating across all providers that have at least
    one actual rating. Providers with rating_count = 0 are excluded because
    their rating = 0.0 is a placeholder, not a real data point.

    This value anchors the Bayesian shrinkage — all new providers start here.

    Args:
        providers: List of provider dicts loaded from providers.json.
                   Each must have 'rating' (float) and 'rating_count' (int).

    Returns:
        float: Global prior mean, rounded to 4 decimal places.
               Falls back to FALLBACK_PRIOR_MEAN (3.5) if no rated providers exist.

    Example:
        providers with ratings [4.8, 4.2, 3.9, 4.5, 3.7, ...] → prior ≈ 3.86
    """
    rated_providers = [
        p for p in providers
        if p.get("rating_count", 0) > 0
        and p.get("rating", 0.0) > 0.0
    ]

    if not rated_providers:
        logger.warning(
            "No providers with ratings found. "
            f"Using fallback prior mean: {FALLBACK_PRIOR_MEAN}"
        )
        return FALLBACK_PRIOR_MEAN

    raw_ratings = [p["rating"] for p in rated_providers]
    mean = statistics.mean(raw_ratings)
    logger.info(
        f"Global prior mean computed from {len(rated_providers)} rated providers: "
        f"{mean:.4f}"
    )
    return round(mean, 4)


# ─────────────────────────────────────────────
# Core Bayesian Formula
# ─────────────────────────────────────────────

def bayesian_rating(
    provider_mean: float,
    rating_count: int,
    prior_mean: float,
    prior_weight: int = DEFAULT_PRIOR_WEIGHT,
) -> float:
    """
    Computes the Bayesian-adjusted rating for a single provider.

    The formula shrinks the provider's observed mean toward the global prior
    when sample size (rating_count) is small, and converges to the true mean
    as rating_count grows large.

    Args:
        provider_mean:  Provider's raw average rating (0.0–5.0).
                        Use 0.0 for brand-new unrated providers.
        rating_count:   Number of actual ratings the provider has received.
                        Use 0 for brand-new providers.
        prior_mean:     Global mean rating across all providers (from global_prior_mean()).
        prior_weight:   W — confidence in the prior (default: 5).
                        Higher W = stronger pull toward the global mean for new providers.

    Returns:
        float: Bayesian-adjusted rating in [RATING_SCALE_MIN, RATING_SCALE_MAX],
               rounded to 4 decimal places.

    Edge cases handled:
        - rating_count = 0: returns exactly prior_mean (new provider starts at average)
        - provider_mean = 0.0: treated as unrated, returns prior_mean
        - prior_weight = 0: degenerate case, returns raw provider_mean (no shrinkage)

    Mathematical properties:
        - As rating_count → ∞: result → provider_mean  (data dominates)
        - As rating_count → 0:  result → prior_mean    (prior dominates)
        - Always in [1.0, 5.0]: clamped to valid rating range

    Example:
        bayesian_rating(5.0, 1, prior_mean=3.86, prior_weight=5) → 4.050
        bayesian_rating(4.2, 200, prior_mean=3.86, prior_weight=5) → 4.191
        bayesian_rating(0.0, 0, prior_mean=3.86, prior_weight=5) → 3.860
    """
    # New/unrated provider: return prior mean directly
    if rating_count == 0 or provider_mean == 0.0:
        logger.debug(
            f"Unrated provider (count={rating_count}, mean={provider_mean}). "
            f"Returning prior mean: {prior_mean:.4f}"
        )
        return round(prior_mean, 4)

    # Degenerate edge case: zero prior weight means no shrinkage
    if prior_weight == 0:
        logger.warning("prior_weight=0 disables Bayesian shrinkage. Returning raw mean.")
        return round(
            max(RATING_SCALE_MIN, min(RATING_SCALE_MAX, provider_mean)), 4
        )

    # Bayesian weighted average
    numerator = (prior_weight * prior_mean) + (rating_count * provider_mean)
    denominator = prior_weight + rating_count
    adjusted = numerator / denominator

    # Clamp to valid scale range (floating point arithmetic can produce tiny violations)
    adjusted = max(RATING_SCALE_MIN, min(RATING_SCALE_MAX, adjusted))

    return round(adjusted, 4)


# ─────────────────────────────────────────────
# Batch Processor (called at startup)
# ─────────────────────────────────────────────

def compute_all_bayesian_ratings(
    providers: list[dict],
    prior_weight: int = DEFAULT_PRIOR_WEIGHT,
) -> tuple[list[dict], float]:
    """
    Computes and attaches Bayesian-adjusted ratings to all 50 providers.
    Mutates each provider dict in-place by setting/overwriting "rating_bayesian".

    MUST be called in FastAPI's @app.on_event("startup") BEFORE any request is served,
    alongside precompute_provider_embeddings() from Task 7.

    Args:
        providers:     List of provider dicts from providers.json.
                       Each must have 'rating' (float) and 'rating_count' (int).
        prior_weight:  W value. Default 5 is correct for AgriShield's scale.

    Returns:
        (providers, prior_mean)
        providers:    Same list with "rating_bayesian" attached to every provider.
        prior_mean:   The global prior mean that was used (useful for trace logging).

    Example (in main.py startup event):
        providers, prior_mean = compute_all_bayesian_ratings(providers)
        app.state.providers = providers
        app.state.rating_prior_mean = prior_mean

    Performance:
        50 providers × O(1) per provider = O(n) total, ~0.1ms.
        Completely negligible compared to Task 7's 1.5s embedding precompute.
    """
    # Step 1: compute the global prior once for all providers
    prior_mean = global_prior_mean(providers)
    logger.info(
        f"Starting Bayesian rating computation | "
        f"providers={len(providers)}, prior_mean={prior_mean:.4f}, "
        f"prior_weight={prior_weight}"
    )

    # Step 2: compute and attach rating_bayesian for each provider
    stats = {"zero_rated": 0, "low_rated": 0, "well_rated": 0}

    for provider in providers:
        raw_mean = float(provider.get("rating", 0.0))
        count = int(provider.get("rating_count", 0))

        adjusted = bayesian_rating(
            provider_mean=raw_mean,
            rating_count=count,
            prior_mean=prior_mean,
            prior_weight=prior_weight,
        )

        provider["rating_bayesian"] = adjusted

        # Collect stats for the startup log
        if count == 0:
            stats["zero_rated"] += 1
        elif count < 10:
            stats["low_rated"] += 1
        else:
            stats["well_rated"] += 1

        logger.debug(
            f"  {provider.get('name', provider.get('provider_id'))} | "
            f"raw={raw_mean} (N={count}) → bayesian={adjusted}"
        )

    logger.info(
        f"Bayesian ratings computed: "
        f"{stats['zero_rated']} unrated (→ {prior_mean:.3f}), "
        f"{stats['low_rated']} low-sample (<10), "
        f"{stats['well_rated']} well-rated (≥10). "
        f"All providers enriched with 'rating_bayesian' field."
    )

    return providers, prior_mean


# ─────────────────────────────────────────────
# Live Rating Update (called after feedback)
# ─────────────────────────────────────────────

def update_provider_rating(
    provider: dict,
    new_rating: int,
    prior_mean: float,
    prior_weight: int = DEFAULT_PRIOR_WEIGHT,
) -> dict:
    """
    Updates a single provider's rating after a new farmer feedback submission.
    Called by the FollowUpAgent feedback loop and the dispute resolution flow.

    Recalculates the raw mean incrementally (no need to store all historical ratings),
    then recomputes the Bayesian adjustment.

    Args:
        provider:     Provider dict (must have 'rating', 'rating_count', 'rating_bayesian').
        new_rating:   Integer rating from farmer (1–5 only).
        prior_mean:   Global prior mean (app.state.rating_prior_mean).
        prior_weight: W value (should match startup value — default 5).

    Returns:
        Updated provider dict with new 'rating', 'rating_count', 'rating_bayesian'.

    Mathematical note:
        Incremental mean update: new_mean = (old_mean × old_count + new_rating) / (old_count + 1)
        This avoids storing the full ratings history.

    Raises:
        ValueError: if new_rating is not in [1, 5].

    Example:
        Dr. Tariq had: rating=4.2, rating_count=23
        Farmer gives: 5 stars
        → new raw mean = (4.2×23 + 5) / 24 = 101.6/24 = 4.233
        → new bayesian = (5×3.86 + 24×4.233) / 29 = 120.9/29 = 4.169
    """
    if not (1 <= new_rating <= 5):
        raise ValueError(
            f"new_rating must be 1–5, got {new_rating}. "
            "Only integer star ratings (1, 2, 3, 4, 5) are accepted."
        )

    old_mean = float(provider.get("rating", 0.0))
    old_count = int(provider.get("rating_count", 0))
    new_count = old_count + 1

    # Incremental mean: avoids needing to store full ratings history
    if old_count == 0:
        new_mean = float(new_rating)
    else:
        new_mean = (old_mean * old_count + new_rating) / new_count

    new_mean = round(new_mean, 4)
    new_bayesian = bayesian_rating(
        provider_mean=new_mean,
        rating_count=new_count,
        prior_mean=prior_mean,
        prior_weight=prior_weight,
    )

    provider["rating"] = new_mean
    provider["rating_count"] = new_count
    provider["rating_bayesian"] = new_bayesian

    logger.info(
        f"Rating updated for {provider.get('name', provider.get('provider_id'))}: "
        f"raw {old_mean} (N={old_count}) → {new_mean} (N={new_count}) | "
        f"bayesian → {new_bayesian}"
    )

    return provider


# ─────────────────────────────────────────────
# Reliability Score Downgrade (dispute flow)
# ─────────────────────────────────────────────

def downgrade_reliability_score(
    provider: dict,
    delta: float = 0.05,
) -> dict:
    """
    Decrements a provider's reliability_score after a no-show or quality complaint.
    Called by the Dispute & Escalation agent (Samad's agent_core.py).

    Although this is not strictly a "Bayesian" calculation, it lives here alongside
    the rating utilities because both feed into the same matching score components.

    Args:
        provider:  Provider dict (must have 'reliability_score').
        delta:     Amount to subtract (default 0.05 = 5 percentage points).
                   Hard floor at 0.0 — reliability never goes negative.

    Returns:
        Updated provider dict.

    Example:
        provider["reliability_score"] = 0.95
        downgrade_reliability_score(provider, delta=0.05)
        → provider["reliability_score"] = 0.90
    """
    old_score = float(provider.get("reliability_score", 1.0))
    new_score = round(max(0.0, old_score - delta), 4)
    provider["reliability_score"] = new_score

    logger.info(
        f"Reliability downgraded for {provider.get('name', provider.get('provider_id'))}: "
        f"{old_score:.3f} → {new_score:.3f} (delta={delta})"
    )

    return provider


# ─────────────────────────────────────────────
# Trace Formatter (for Antigravity Agent's Mind)
# ─────────────────────────────────────────────

def format_rating_trace(
    provider_name: str,
    raw_rating: float,
    rating_count: int,
    bayesian_rating_val: float,
    prior_mean: float,
    prior_weight: int = DEFAULT_PRIOR_WEIGHT,
) -> dict:
    """
    Formats the Bayesian rating result as a structured trace entry for the
    Antigravity pipeline_trace[] and Faseeh's "Agent's Mind" drawer.

    Args:
        provider_name:     Provider's display name.
        raw_rating:        Original raw average from providers.json.
        rating_count:      Number of ratings received.
        bayesian_rating_val: Computed bayesian output.
        prior_mean:        Global prior used in computation.
        prior_weight:      W value used.

    Returns:
        dict conforming to AgriShield pipeline_trace[] schema.
    """
    adjustment_direction = (
        "increased" if bayesian_rating_val > raw_rating
        else "decreased" if bayesian_rating_val < raw_rating
        else "unchanged"
    )

    return {
        "agent": "ProviderMatchAgent",
        "module": "BayesianRatingCalculator",
        "type": "ActionExecution",
        "content": (
            f"{provider_name}: raw rating {raw_rating}/5 from {rating_count} reviews. "
            f"Bayesian adjustment (W={prior_weight}, prior={prior_mean:.2f}): "
            f"{raw_rating} → {bayesian_rating_val} ({adjustment_direction}). "
            f"{'Low sample size — shrunk toward prior.' if rating_count < prior_weight * 2 else 'Sufficient data — minimal shrinkage.'}"
        ),
        "metadata": {
            "provider": provider_name,
            "raw_rating": raw_rating,
            "rating_count": rating_count,
            "prior_mean": prior_mean,
            "prior_weight": prior_weight,
            "bayesian_rating": bayesian_rating_val,
            "adjustment_direction": adjustment_direction,
        },
    }
```

---

## 7. Integration into `main.py`

Add Bayesian computation alongside Task 7's embedding precompute in the startup event.
Both run at server start, both enrich `app.state.providers`.

```python
# main.py — startup event (shows Task 7 + Task 8 together)

from src.embeddings.skill_matcher import precompute_provider_embeddings, get_model
from src.scoring_utils import compute_all_bayesian_ratings

@app.on_event("startup")
async def startup_event():
    """
    Startup sequence — order matters:
      1. Load sentence-transformer model (Task 7)
      2. Load providers from JSON
      3. Compute Bayesian ratings (Task 8) — fast, no deps
      4. Compute skill embeddings (Task 7) — slower, ~1.5s
      5. Store enriched providers in app.state
    """
    # 1. Force model into memory to avoid cold-start on first request
    get_model()

    # 2. Load providers
    providers = provider_repo.load_all()

    # 3. ── TASK 8: Bayesian ratings ────────────────────────────────────────
    providers, prior_mean = compute_all_bayesian_ratings(providers)
    app.state.rating_prior_mean = prior_mean     # stored for live updates
    # ──────────────────────────────────────────────────────────────────────

    # 4. ── TASK 7: Skill embeddings ───────────────────────────────────────
    providers = precompute_provider_embeddings(providers)
    # ──────────────────────────────────────────────────────────────────────

    # 5. Store enriched providers
    app.state.providers = providers

    print(
        f"✅ AgriShield backend ready. "
        f"Bayesian ratings computed (prior={prior_mean:.3f}). "
        f"Skill embeddings cached for {len(providers)} providers."
    )
```

---

## 8. Integration into `matching_engine.py`

Task 9 reads `rating_bayesian` as a normalized score component.
The conversion is a single line — shown here so Task 9 has a clear contract.

```python
# matching_engine.py (Task 9 — shows how Task 8's output is consumed)

def match_provider(farmer_lat, farmer_lon, farmer_raw_text,
                   max_fee, allowed_types, providers, top_n=3):

    skill_scores, text_confidence, normalized_text = batch_skill_scores(
        farmer_raw_text, providers
    )

    results = []
    for i, provider in enumerate(providers):

        # ── TASK 8 contribution ──────────────────────────────────────────
        # rating_bayesian is already computed and stored on the provider dict.
        # Normalize to [0, 1] by dividing by the 5.0 scale max.
        rating_score = provider["rating_bayesian"] / 5.0
        # ─────────────────────────────────────────────────────────────────

        # All 6 components
        distance_score  = max(0.0, 1 - (haversine_km(...) / MAX_RADIUS))
        reliability     = provider["reliability_score"]
        skill_match     = skill_scores[i]
        cancel_risk     = provider["cancellation_rate"]
        workload_pen    = provider["active_workload"] / provider["capacity"]

        composite = (
            0.30 * distance_score
          + 0.20 * rating_score    # ← Task 8 feeds here (20% weight)
          + 0.15 * reliability
          + 0.15 * skill_match
          - 0.10 * cancel_risk
          - 0.10 * workload_pen
        )

        results.append({
            "provider": provider,
            "score": round(composite, 4),
            "score_breakdown": {
                "distance":      round(distance_score, 3),
                "rating":        round(rating_score, 3),    # ← Task 8
                "reliability":   round(reliability, 3),
                "skill_match":   round(skill_match, 3),
                "cancel_risk":   round(cancel_risk, 3),
                "workload_pen":  round(workload_pen, 3),
            },
        })

    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:top_n]
```

---

## 9. Test Suite — `src/tests/test_scoring_utils.py`

```python
"""
Tests for Task 8 — Bayesian Rating Calculator
Run: pytest src/tests/test_scoring_utils.py -v
"""

import pytest
from src.scoring_utils import (
    bayesian_rating,
    global_prior_mean,
    compute_all_bayesian_ratings,
    update_provider_rating,
    downgrade_reliability_score,
    format_rating_trace,
    DEFAULT_PRIOR_WEIGHT,
    RATING_SCALE_MIN,
    RATING_SCALE_MAX,
    FALLBACK_PRIOR_MEAN,
)


# ─── Fixtures ───────────────────────────────────────────────────────────────

def make_providers(specs: list[tuple]) -> list[dict]:
    """
    Helper: create a list of minimal provider dicts.
    specs: list of (name, rating, rating_count) tuples.
    """
    return [
        {
            "provider_id": f"p{i}",
            "name": name,
            "rating": float(rating),
            "rating_count": count,
            "reliability_score": 0.90,
        }
        for i, (name, rating, count) in enumerate(specs)
    ]


# ─── Core Formula Tests ──────────────────────────────────────────────────────

class TestBayesianRating:

    def test_veteran_vs_newcomer_ordering(self):
        """
        Key correctness test: veteran (many ratings) must outrank newcomer
        (one perfect rating) when veteran's true mean is genuinely lower.
        This is the exact problem the module solves.
        """
        prior = 3.86
        veteran  = bayesian_rating(4.2, 200, prior, prior_weight=5)
        newcomer = bayesian_rating(5.0, 1,   prior, prior_weight=5)
        assert veteran > newcomer, (
            f"Veteran (4.191) should outrank newcomer (4.050). "
            f"Got veteran={veteran}, newcomer={newcomer}. "
            "Bayesian shrinkage is not working."
        )

    def test_unrated_provider_returns_prior(self):
        """New provider with 0 ratings must score exactly at prior mean."""
        prior = 3.86
        result = bayesian_rating(0.0, 0, prior, prior_weight=5)
        assert result == round(prior, 4), (
            f"Unrated provider should return prior {prior}, got {result}"
        )

    def test_zero_count_returns_prior(self):
        """rating_count=0 must return prior regardless of the rating value."""
        result = bayesian_rating(5.0, 0, prior_mean=3.5, prior_weight=5)
        assert result == 3.5

    def test_convergence_at_large_n(self):
        """
        With many ratings, Bayesian result must converge very close to raw mean.
        Tolerance: within 0.05 at N=1000.
        """
        raw_mean = 4.7
        result = bayesian_rating(raw_mean, 1000, prior_mean=3.5, prior_weight=5)
        assert abs(result - raw_mean) < 0.05, (
            f"At N=1000, result should ≈ raw mean {raw_mean}, got {result}"
        )

    def test_result_bounded_within_scale(self):
        """Result must always be within [1.0, 5.0] regardless of inputs."""
        cases = [
            (5.0, 1, 3.0),   # high rating, low count
            (1.0, 1, 5.0),   # low rating, low count
            (5.0, 0, 3.5),   # unrated
            (3.0, 500, 3.0), # large count at midpoint
        ]
        for mean, count, prior in cases:
            result = bayesian_rating(mean, count, prior)
            assert RATING_SCALE_MIN <= result <= RATING_SCALE_MAX, (
                f"Out of range: mean={mean}, count={count}, prior={prior} → {result}"
            )

    def test_prior_weight_effect(self):
        """
        Higher prior_weight must produce a result closer to the prior mean
        for the same provider data.
        """
        provider_mean, n, prior = 5.0, 3, 3.5
        low_w  = bayesian_rating(provider_mean, n, prior, prior_weight=1)
        high_w = bayesian_rating(provider_mean, n, prior, prior_weight=20)
        # high_w should be closer to prior (3.5) than low_w
        assert abs(high_w - prior) < abs(low_w - prior), (
            f"Higher prior_weight should shrink more toward prior. "
            f"low_w={low_w}, high_w={high_w}, prior={prior}"
        )

    def test_zero_prior_weight_returns_raw(self):
        """prior_weight=0 is a degenerate case — should return raw mean."""
        result = bayesian_rating(4.5, 10, prior_mean=3.5, prior_weight=0)
        assert result == 4.5

    def test_symmetry(self):
        """
        Two providers with the same N and same distance from prior in opposite
        directions should have the same magnitude of adjustment.
        """
        prior = 3.0
        above = bayesian_rating(4.0, 5, prior, prior_weight=5)  # 1.0 above prior
        below = bayesian_rating(2.0, 5, prior, prior_weight=5)  # 1.0 below prior
        # Both should be equidistant from prior
        assert abs(above - prior) == pytest.approx(abs(below - prior), abs=0.001)

    def test_exact_formula_values(self):
        """
        Verify exact arithmetic for the AgriShield demo scenario.
        Dr. Tariq: N=23, mean=4.8, prior=3.86, W=5
        Expected: (5×3.86 + 23×4.8) / (5+23) = 129.7/28 = 4.632
        """
        result = bayesian_rating(4.8, 23, prior_mean=3.86, prior_weight=5)
        expected = (5 * 3.86 + 23 * 4.8) / (5 + 23)
        assert result == pytest.approx(expected, abs=0.001), (
            f"Formula mismatch. Expected {expected:.4f}, got {result}"
        )


# ─── Global Prior Mean Tests ──────────────────────────────────────────────────

class TestGlobalPriorMean:

    def test_excludes_unrated_providers(self):
        """Providers with rating_count=0 must not affect the prior mean."""
        providers = make_providers([
            ("Rated A",   4.0, 10),
            ("Rated B",   3.0, 5),
            ("Unrated C", 0.0, 0),  # should be excluded
        ])
        prior = global_prior_mean(providers)
        # Mean of [4.0, 3.0] = 3.5, NOT mean of [4.0, 3.0, 0.0] = 2.333
        assert prior == pytest.approx(3.5, abs=0.001)

    def test_fallback_when_no_rated_providers(self):
        """All unrated: must return FALLBACK_PRIOR_MEAN (3.5)."""
        providers = make_providers([("A", 0.0, 0), ("B", 0.0, 0)])
        prior = global_prior_mean(providers)
        assert prior == FALLBACK_PRIOR_MEAN

    def test_single_provider(self):
        """Single provider: prior equals that provider's rating exactly."""
        providers = make_providers([("Solo", 4.2, 5)])
        prior = global_prior_mean(providers)
        assert prior == pytest.approx(4.2, abs=0.001)

    def test_returns_float(self):
        """Prior mean must be a float, not int."""
        providers = make_providers([("A", 4.0, 5), ("B", 3.0, 5)])
        prior = global_prior_mean(providers)
        assert isinstance(prior, float)


# ─── Batch Processor Tests ────────────────────────────────────────────────────

class TestComputeAllBayesianRatings:

    def test_all_providers_get_rating_bayesian(self):
        """Every provider must have rating_bayesian after batch processing."""
        providers = make_providers([
            ("Dr. Tariq", 4.8, 23),
            ("New Supplier", 5.0, 1),
            ("Unrated NGO", 0.0, 0),
        ])
        result, prior = compute_all_bayesian_ratings(providers)
        for p in result:
            assert "rating_bayesian" in p, f"{p['name']} missing rating_bayesian"
            assert isinstance(p["rating_bayesian"], float)

    def test_returns_prior_mean(self):
        """Second return value must be the global prior mean."""
        providers = make_providers([("A", 4.0, 10), ("B", 3.5, 8)])
        _, prior = compute_all_bayesian_ratings(providers)
        assert isinstance(prior, float)
        assert 1.0 <= prior <= 5.0

    def test_veteran_ranks_higher_than_newcomer_after_batch(self):
        """
        After batch processing, veteran with lower raw score should beat
        newcomer with perfect score.
        """
        providers = make_providers([
            ("Veteran",  4.2, 200),
            ("Newcomer", 5.0, 1),
        ])
        result, _ = compute_all_bayesian_ratings(providers)
        veteran_score  = next(p["rating_bayesian"] for p in result if p["name"] == "Veteran")
        newcomer_score = next(p["rating_bayesian"] for p in result if p["name"] == "Newcomer")
        assert veteran_score > newcomer_score

    def test_unrated_provider_gets_prior(self):
        """Unrated provider must receive exactly the prior mean."""
        providers = make_providers([
            ("Rated A",   4.0, 10),
            ("Rated B",   3.0, 10),
            ("Unrated C", 0.0, 0),
        ])
        result, prior = compute_all_bayesian_ratings(providers)
        unrated = next(p for p in result if p["name"] == "Unrated C")
        assert unrated["rating_bayesian"] == pytest.approx(prior, abs=0.001)

    def test_empty_providers_list(self):
        """Empty input must not crash — returns empty list and fallback prior."""
        result, prior = compute_all_bayesian_ratings([])
        assert result == []
        assert prior == FALLBACK_PRIOR_MEAN

    def test_all_scores_in_valid_range(self):
        """All bayesian ratings must be within [1.0, 5.0]."""
        providers = make_providers([
            ("High",   5.0, 500),
            ("Low",    1.0, 500),
            ("Mid",    3.0, 10),
            ("New",    0.0, 0),
        ])
        result, _ = compute_all_bayesian_ratings(providers)
        for p in result:
            score = p["rating_bayesian"]
            assert RATING_SCALE_MIN <= score <= RATING_SCALE_MAX, (
                f"{p['name']}: rating_bayesian={score} out of range"
            )


# ─── Live Update Tests ────────────────────────────────────────────────────────

class TestUpdateProviderRating:

    def test_rating_increases_after_5_star(self):
        """5-star review should increase raw mean for a 4.0-rated provider."""
        provider = {"name": "Test", "rating": 4.0, "rating_count": 10,
                    "rating_bayesian": 3.9}
        updated = update_provider_rating(provider, new_rating=5, prior_mean=3.86)
        assert updated["rating"] > 4.0
        assert updated["rating_count"] == 11

    def test_rating_decreases_after_1_star(self):
        """1-star review should decrease raw mean for a 4.5-rated provider."""
        provider = {"name": "Test", "rating": 4.5, "rating_count": 20,
                    "rating_bayesian": 4.3}
        updated = update_provider_rating(provider, new_rating=1, prior_mean=3.86)
        assert updated["rating"] < 4.5
        assert updated["rating_count"] == 21

    def test_first_rating_on_new_provider(self):
        """First ever review on unrated provider should set rating = that review."""
        provider = {"name": "New", "rating": 0.0, "rating_count": 0,
                    "rating_bayesian": 3.86}
        updated = update_provider_rating(provider, new_rating=4, prior_mean=3.86)
        assert updated["rating"] == 4.0
        assert updated["rating_count"] == 1
        assert "rating_bayesian" in updated

    def test_invalid_rating_raises(self):
        """Ratings outside 1–5 must raise ValueError."""
        provider = {"name": "T", "rating": 4.0, "rating_count": 5,
                    "rating_bayesian": 3.9}
        with pytest.raises(ValueError):
            update_provider_rating(provider, new_rating=6, prior_mean=3.86)
        with pytest.raises(ValueError):
            update_provider_rating(provider, new_rating=0, prior_mean=3.86)

    def test_incremental_mean_is_correct(self):
        """
        Verify incremental mean formula:
        old_mean=4.0, old_count=10, new_rating=5
        → new_mean = (4.0*10 + 5) / 11 = 45/11 = 4.0909
        """
        provider = {"name": "T", "rating": 4.0, "rating_count": 10,
                    "rating_bayesian": 3.9}
        updated = update_provider_rating(provider, new_rating=5, prior_mean=3.86)
        expected_mean = (4.0 * 10 + 5) / 11
        assert updated["rating"] == pytest.approx(expected_mean, abs=0.001)


# ─── Reliability Downgrade Tests ──────────────────────────────────────────────

class TestDowngradeReliabilityScore:

    def test_standard_downgrade(self):
        """Default delta=0.05 subtracts 5 points from reliability score."""
        provider = {"name": "T", "reliability_score": 0.95}
        updated = downgrade_reliability_score(provider)
        assert updated["reliability_score"] == pytest.approx(0.90, abs=0.001)

    def test_floor_at_zero(self):
        """Score must never go below 0.0."""
        provider = {"name": "T", "reliability_score": 0.03}
        updated = downgrade_reliability_score(provider, delta=0.05)
        assert updated["reliability_score"] == 0.0

    def test_custom_delta(self):
        """Custom delta values must be applied correctly."""
        provider = {"name": "T", "reliability_score": 0.80}
        updated = downgrade_reliability_score(provider, delta=0.10)
        assert updated["reliability_score"] == pytest.approx(0.70, abs=0.001)


# ─── Trace Formatter Tests ────────────────────────────────────────────────────

class TestFormatRatingTrace:

    def test_trace_schema_fields(self):
        """Trace must have all required pipeline_trace fields."""
        trace = format_rating_trace(
            provider_name="Dr. Tariq",
            raw_rating=4.8,
            rating_count=23,
            bayesian_rating_val=4.632,
            prior_mean=3.86,
        )
        assert trace["agent"] == "ProviderMatchAgent"
        assert trace["module"] == "BayesianRatingCalculator"
        assert trace["type"] == "ActionExecution"
        assert "content" in trace
        assert "metadata" in trace

    def test_adjustment_direction_increased(self):
        """If bayesian > raw, direction must be 'increased'."""
        trace = format_rating_trace("X", 3.0, 2, 3.5, prior_mean=3.86)
        assert trace["metadata"]["adjustment_direction"] == "increased"

    def test_adjustment_direction_decreased(self):
        """If bayesian < raw, direction must be 'decreased'."""
        trace = format_rating_trace("X", 5.0, 1, 4.1, prior_mean=3.86)
        assert trace["metadata"]["adjustment_direction"] == "decreased"
```

---

## 10. Expected Test Output (All Passing)

```
pytest src/tests/test_scoring_utils.py -v

PASSED  TestBayesianRating::test_veteran_vs_newcomer_ordering
PASSED  TestBayesianRating::test_unrated_provider_returns_prior
PASSED  TestBayesianRating::test_zero_count_returns_prior
PASSED  TestBayesianRating::test_convergence_at_large_n
PASSED  TestBayesianRating::test_result_bounded_within_scale
PASSED  TestBayesianRating::test_prior_weight_effect
PASSED  TestBayesianRating::test_zero_prior_weight_returns_raw
PASSED  TestBayesianRating::test_symmetry
PASSED  TestBayesianRating::test_exact_formula_values
PASSED  TestGlobalPriorMean::test_excludes_unrated_providers
PASSED  TestGlobalPriorMean::test_fallback_when_no_rated_providers
PASSED  TestGlobalPriorMean::test_single_provider
PASSED  TestGlobalPriorMean::test_returns_float
PASSED  TestComputeAllBayesianRatings::test_all_providers_get_rating_bayesian
PASSED  TestComputeAllBayesianRatings::test_returns_prior_mean
PASSED  TestComputeAllBayesianRatings::test_veteran_ranks_higher_than_newcomer_after_batch
PASSED  TestComputeAllBayesianRatings::test_unrated_provider_gets_prior
PASSED  TestComputeAllBayesianRatings::test_empty_providers_list
PASSED  TestComputeAllBayesianRatings::test_all_scores_in_valid_range
PASSED  TestUpdateProviderRating::test_rating_increases_after_5_star
PASSED  TestUpdateProviderRating::test_rating_decreases_after_1_star
PASSED  TestUpdateProviderRating::test_first_rating_on_new_provider
PASSED  TestUpdateProviderRating::test_invalid_rating_raises
PASSED  TestUpdateProviderRating::test_incremental_mean_is_correct
PASSED  TestDowngradeReliabilityScore::test_standard_downgrade
PASSED  TestDowngradeReliabilityScore::test_floor_at_zero
PASSED  TestDowngradeReliabilityScore::test_custom_delta
PASSED  TestFormatRatingTrace::test_trace_schema_fields
PASSED  TestFormatRatingTrace::test_adjustment_direction_increased
PASSED  TestFormatRatingTrace::test_adjustment_direction_decreased

30 passed in ~0.4s  (no model load — pure Python math)
```

---

## 11. Antigravity Trace Sample Output

What judges see in the "Agent's Mind" drawer for Dr. Tariq in the demo scenario:

```json
{
  "agent": "ProviderMatchAgent",
  "module": "BayesianRatingCalculator",
  "type": "ActionExecution",
  "content": "Dr. Tariq Mahmood: raw rating 4.8/5 from 23 reviews. Bayesian adjustment (W=5, prior=3.86): 4.8 → 4.632 (decreased). Sufficient data — minimal shrinkage.",
  "metadata": {
    "provider": "Dr. Tariq Mahmood",
    "raw_rating": 4.8,
    "rating_count": 23,
    "prior_mean": 3.86,
    "prior_weight": 5,
    "bayesian_rating": 4.632,
    "adjustment_direction": "decreased"
  }
}
```

---

## 12. Common Errors & Fixes

| Error | Cause | Fix |
|---|---|---|
| All providers get same `rating_bayesian` | `global_prior_mean()` returning 0.0 | Check `providers.json` has non-zero `rating` values and `rating_count > 0` on rated providers |
| `KeyError: 'rating_count'` | `providers.json` missing the field | Add `"rating_count": N` to every provider in Task 2 |
| `rating_bayesian` not in `score_breakdown` | Task 9's `match_provider()` reading wrong field name | Confirm field is `"rating_bayesian"` not `"bayesian_rating"` |
| New providers score 0.0 instead of prior | `rating = 0.0` but `rating_count` is missing | Ensure brand-new providers have `"rating_count": 0` explicitly |
| `statistics.mean([])` error | All providers filtered out by `rated_providers` check | Check at least some providers have `rating_count > 0` in JSON |

---

## 13. Startup Console Output (What You Should See)

```
INFO: Global prior mean computed from 47 rated providers: 3.8621
INFO: Starting Bayesian rating computation | providers=50, prior_mean=3.8621, prior_weight=5
INFO: Bayesian ratings computed: 3 unrated (→ 3.862), 8 low-sample (<10), 39 well-rated (≥10). All providers enriched with 'rating_bayesian' field.
✅ AgriShield backend ready. Bayesian ratings computed (prior=3.862). Skill embeddings cached for 50 providers.
```

---

## 14. Completion Checklist

Before marking done and pushing to `feature/ahmad-ai`:

- [ ] `src/scoring_utils.py` written with all 6 functions
- [ ] `src/tests/test_scoring_utils.py` written
- [ ] No new dependencies added — uses only Python stdlib (`statistics`, `logging`)
- [ ] `providers.json` confirmed to have `rating` and `rating_count` on all 50 entries
- [ ] All 30 pytest tests pass: `pytest src/tests/test_scoring_utils.py -v`
- [ ] `main.py` startup event updated: `compute_all_bayesian_ratings()` called before requests
- [ ] `app.state.rating_prior_mean` stored for live rating updates
- [ ] `matching_engine.py` Task 9 stub confirmed to read `provider["rating_bayesian"] / 5.0`
- [ ] Startup log confirms prior mean printed and all 50 providers enriched
- [ ] Git commit: `git commit -m "feat(task8): bayesian rating calculator with live update support"`
- [ ] PR created: `feature/ahmad-ai` → `dev`

---

*Task 8 feeds into Task 9 (matching_engine.py). This task has zero external dependencies.*
*`scoring_utils.py` also houses `downgrade_reliability_score()` used by Samad's dispute agent.*
*Owner: Ahmad | Reviewer: Samad | Last updated: 2026-05-18*
