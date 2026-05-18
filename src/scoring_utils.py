"""
Task 8 — Bayesian Rating Calculator
AgriShield | feature/ahmad-ai branch

Computes Bayesian-adjusted ratings for all 50 providers at server startup.
Prevents new providers with few ratings from gaming the matching score.

Formula:
    bayesian_avg = (W x prior_mean + N x provider_mean) / (W + N)

    W           = prior weight (default: 5 for AgriShield's scale)
    prior_mean  = global mean rating across all providers with >=1 rating
    N           = number of ratings this provider has received
    provider_mean = provider's raw average rating

This module is consumed by:
    - main.py              -> startup event (alongside Task 7 precompute)
    - matching_engine.py   -> rating_score = provider["rating_bayesian"] / 5.0
    - AGRISHIELD_AGENTS.md -> ProviderMatchAgent score_breakdown["rating"]
"""

from __future__ import annotations

import logging
import statistics
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Prior weight: how many "phantom ratings" we add to shrink toward the global mean.
# W=5 is calibrated for AgriShield's 50-provider, hackathon-scale dataset.
DEFAULT_PRIOR_WEIGHT: int = 5

# Rating scale. All raw ratings in providers.json are on a 1.0-5.0 scale.
RATING_SCALE_MAX: float = 5.0
RATING_SCALE_MIN: float = 1.0

# Fallback prior mean if ALL providers have 0 ratings (edge case in fresh datasets).
FALLBACK_PRIOR_MEAN: float = 3.5


# ---------------------------------------------------------------------------
# Global Prior Mean
# ---------------------------------------------------------------------------

def global_prior_mean(providers: list[dict]) -> float:
    """
    Computes the global mean rating across all providers that have at least
    one actual rating. Providers with rating_count = 0 are excluded because
    their rating = 0.0 is a placeholder, not a real data point.

    This value anchors the Bayesian shrinkage -- all new providers start here.

    Args:
        providers: List of provider dicts loaded from providers.json.
                   Each must have 'rating' (float) and 'rating_count' (int).

    Returns:
        float: Global prior mean, rounded to 4 decimal places.
               Falls back to FALLBACK_PRIOR_MEAN (3.5) if no rated providers exist.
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


# ---------------------------------------------------------------------------
# Core Bayesian Formula
# ---------------------------------------------------------------------------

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
        provider_mean:  Provider's raw average rating (0.0-5.0).
                        Use 0.0 for brand-new unrated providers.
        rating_count:   Number of actual ratings the provider has received.
                        Use 0 for brand-new providers.
        prior_mean:     Global mean rating across all providers (from global_prior_mean()).
        prior_weight:   W -- confidence in the prior (default: 5).
                        Higher W = stronger pull toward the global mean for new providers.

    Returns:
        float: Bayesian-adjusted rating in [RATING_SCALE_MIN, RATING_SCALE_MAX],
               rounded to 4 decimal places.

    Edge cases handled:
        - rating_count = 0: returns exactly prior_mean
        - provider_mean = 0.0: treated as unrated, returns prior_mean
        - prior_weight = 0: degenerate case, returns raw provider_mean

    Mathematical properties:
        - As rating_count -> infinity: result -> provider_mean
        - As rating_count -> 0:  result -> prior_mean
        - Always in [1.0, 5.0]: clamped to valid rating range
    """
    if rating_count == 0 or provider_mean == 0.0:
        logger.debug(
            f"Unrated provider (count={rating_count}, mean={provider_mean}). "
            f"Returning prior mean: {prior_mean:.4f}"
        )
        return round(prior_mean, 4)

    if prior_weight == 0:
        logger.warning("prior_weight=0 disables Bayesian shrinkage. Returning raw mean.")
        return round(
            max(RATING_SCALE_MIN, min(RATING_SCALE_MAX, provider_mean)), 4
        )

    numerator = (prior_weight * prior_mean) + (rating_count * provider_mean)
    denominator = prior_weight + rating_count
    adjusted = numerator / denominator

    adjusted = max(RATING_SCALE_MIN, min(RATING_SCALE_MAX, adjusted))

    return round(adjusted, 4)


# ---------------------------------------------------------------------------
# Batch Processor (called at startup)
# ---------------------------------------------------------------------------

def compute_all_bayesian_ratings(
    providers: list[dict],
    prior_weight: int = DEFAULT_PRIOR_WEIGHT,
) -> tuple[list[dict], float]:
    """
    Computes and attaches Bayesian-adjusted ratings to all providers.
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
    """
    prior_mean = global_prior_mean(providers)
    logger.info(
        f"Starting Bayesian rating computation | "
        f"providers={len(providers)}, prior_mean={prior_mean:.4f}, "
        f"prior_weight={prior_weight}"
    )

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

        if count == 0:
            stats["zero_rated"] += 1
        elif count < 10:
            stats["low_rated"] += 1
        else:
            stats["well_rated"] += 1

        logger.debug(
            f"  {provider.get('name', provider.get('provider_id'))} | "
            f"raw={raw_mean} (N={count}) -> bayesian={adjusted}"
        )

    logger.info(
        f"Bayesian ratings computed: "
        f"{stats['zero_rated']} unrated (-> {prior_mean:.3f}), "
        f"{stats['low_rated']} low-sample (<10), "
        f"{stats['well_rated']} well-rated (>=10). "
        f"All providers enriched with 'rating_bayesian' field."
    )

    return providers, prior_mean


# ---------------------------------------------------------------------------
# Live Rating Update (called after feedback)
# ---------------------------------------------------------------------------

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
        new_rating:   Integer rating from farmer (1-5 only).
        prior_mean:   Global prior mean (app.state.rating_prior_mean).
        prior_weight: W value (should match startup value -- default 5).

    Returns:
        Updated provider dict with new 'rating', 'rating_count', 'rating_bayesian'.

    Raises:
        ValueError: if new_rating is not in [1, 5].
    """
    if not (1 <= new_rating <= 5):
        raise ValueError(
            f"new_rating must be 1-5, got {new_rating}. "
            "Only integer star ratings (1, 2, 3, 4, 5) are accepted."
        )

    old_mean = float(provider.get("rating", 0.0))
    old_count = int(provider.get("rating_count", 0))
    new_count = old_count + 1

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
        f"raw {old_mean} (N={old_count}) -> {new_mean} (N={new_count}) | "
        f"bayesian -> {new_bayesian}"
    )

    return provider


# ---------------------------------------------------------------------------
# Reliability Score Downgrade (dispute flow)
# ---------------------------------------------------------------------------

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
                   Hard floor at 0.0 -- reliability never goes negative.

    Returns:
        Updated provider dict.
    """
    old_score = float(provider.get("reliability_score", 1.0))
    new_score = round(max(0.0, old_score - delta), 4)
    provider["reliability_score"] = new_score

    logger.info(
        f"Reliability downgraded for {provider.get('name', provider.get('provider_id'))}: "
        f"{old_score:.3f} -> {new_score:.3f} (delta={delta})"
    )

    return provider


# ---------------------------------------------------------------------------
# Trace Formatter (for Antigravity Agent's Mind)
# ---------------------------------------------------------------------------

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
            f"{raw_rating} -> {bayesian_rating_val} ({adjustment_direction}). "
            f"{'Low sample size -- shrunk toward prior.' if rating_count < prior_weight * 2 else 'Sufficient data -- minimal shrinkage.'}"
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
