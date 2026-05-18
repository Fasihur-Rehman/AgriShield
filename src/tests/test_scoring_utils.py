"""
Tests for Task 8 -- Bayesian Rating Calculator
Run: pytest src/tests/test_scoring_utils.py -v
"""

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).parent.parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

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


# --- Fixtures ---------------------------------------------------------------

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


# --- Core Formula Tests -----------------------------------------------------

class TestBayesianRating:

    def test_veteran_vs_newcomer_ordering(self):
        """
        Key correctness test: veteran (many ratings) must outrank newcomer
        (one perfect rating) when veteran's true mean is genuinely lower.
        """
        prior = 3.86
        veteran  = bayesian_rating(4.2, 200, prior, prior_weight=5)
        newcomer = bayesian_rating(5.0, 1,   prior, prior_weight=5)
        assert veteran > newcomer, (
            f"Veteran ({veteran}) should outrank newcomer ({newcomer}). "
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
            f"At N=1000, result should ~ raw mean {raw_mean}, got {result}"
        )

    def test_result_bounded_within_scale(self):
        """Result must always be within [1.0, 5.0] regardless of inputs."""
        cases = [
            (5.0, 1, 3.0),
            (1.0, 1, 5.0),
            (5.0, 0, 3.5),
            (3.0, 500, 3.0),
        ]
        for mean, count, prior in cases:
            result = bayesian_rating(mean, count, prior)
            assert RATING_SCALE_MIN <= result <= RATING_SCALE_MAX, (
                f"Out of range: mean={mean}, count={count}, prior={prior} -> {result}"
            )

    def test_prior_weight_effect(self):
        """
        Higher prior_weight must produce a result closer to the prior mean
        for the same provider data.
        """
        provider_mean, n, prior = 5.0, 3, 3.5
        low_w  = bayesian_rating(provider_mean, n, prior, prior_weight=1)
        high_w = bayesian_rating(provider_mean, n, prior, prior_weight=20)
        assert abs(high_w - prior) < abs(low_w - prior), (
            f"Higher prior_weight should shrink more toward prior. "
            f"low_w={low_w}, high_w={high_w}, prior={prior}"
        )

    def test_zero_prior_weight_returns_raw(self):
        """prior_weight=0 is a degenerate case -- should return raw mean."""
        result = bayesian_rating(4.5, 10, prior_mean=3.5, prior_weight=0)
        assert result == 4.5

    def test_symmetry(self):
        """
        Two providers with the same N and same distance from prior in opposite
        directions should have the same magnitude of adjustment.
        """
        prior = 3.0
        above = bayesian_rating(4.0, 5, prior, prior_weight=5)
        below = bayesian_rating(2.0, 5, prior, prior_weight=5)
        assert abs(above - prior) == pytest.approx(abs(below - prior), abs=0.001)

    def test_exact_formula_values(self):
        """
        Verify exact arithmetic for the AgriShield demo scenario.
        Dr. Tariq: N=23, mean=4.8, prior=3.86, W=5
        Expected: (5*3.86 + 23*4.8) / (5+23) = 129.7/28 = 4.632
        """
        result = bayesian_rating(4.8, 23, prior_mean=3.86, prior_weight=5)
        expected = (5 * 3.86 + 23 * 4.8) / (5 + 23)
        assert result == pytest.approx(expected, abs=0.001), (
            f"Formula mismatch. Expected {expected:.4f}, got {result}"
        )


# --- Global Prior Mean Tests ------------------------------------------------

class TestGlobalPriorMean:

    def test_excludes_unrated_providers(self):
        """Providers with rating_count=0 must not affect the prior mean."""
        providers = make_providers([
            ("Rated A",   4.0, 10),
            ("Rated B",   3.0, 5),
            ("Unrated C", 0.0, 0),
        ])
        prior = global_prior_mean(providers)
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


# --- Batch Processor Tests --------------------------------------------------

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
        Uses background providers to establish a realistic prior mean (~3.8-3.9)
        that the newcomer gets pulled toward.
        """
        # Background providers with ratings in the 3.5-3.9 range establish
        # a prior mean around ~3.85. The veteran (4.2, N=200) converges
        # to 4.2, while the newcomer (5.0, N=1) is pulled hard toward ~3.85.
        background = make_providers([
            ("Bg1", 3.5, 30), ("Bg2", 3.6, 25), ("Bg3", 3.7, 40),
            ("Bg4", 3.8, 35), ("Bg5", 3.9, 28), ("Bg6", 3.5, 32),
            ("Bg7", 3.6, 22), ("Bg8", 3.8, 30),
        ])
        foreground = make_providers([
            ("Veteran",  4.2, 200),
            ("Newcomer", 5.0, 1),
        ])
        providers = background + foreground
        result, _ = compute_all_bayesian_ratings(providers)
        veteran_score  = next(p["rating_bayesian"] for p in result if p["name"] == "Veteran")
        newcomer_score = next(p["rating_bayesian"] for p in result if p["name"] == "Newcomer")
        assert veteran_score > newcomer_score, (
            f"Veteran ({veteran_score}) should outrank newcomer ({newcomer_score}). "
            "Bayesian shrinkage is not working."
        )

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
        """Empty input must not crash -- returns empty list and fallback prior."""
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


# --- Live Update Tests ------------------------------------------------------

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
        """Ratings outside 1-5 must raise ValueError."""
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
        -> new_mean = (4.0*10 + 5) / 11 = 45/11 = 4.0909
        """
        provider = {"name": "T", "rating": 4.0, "rating_count": 10,
                    "rating_bayesian": 3.9}
        updated = update_provider_rating(provider, new_rating=5, prior_mean=3.86)
        expected_mean = (4.0 * 10 + 5) / 11
        assert updated["rating"] == pytest.approx(expected_mean, abs=0.001)


# --- Reliability Downgrade Tests --------------------------------------------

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


# --- Trace Formatter Tests --------------------------------------------------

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
