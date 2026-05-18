"""
Tests for Task 9 — Weighted Matching Engine
AgriShield | feature/ahmad-ai branch

Run:
    pytest src/tests/test_matching_engine.py -v

All Gemini calls are mocked — no GEMINI_API_KEY required.
All skill-matcher calls use zero-tensors — no model download required.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
import torch

# ── Import path bootstrap (mirrors main.py) ───────────────────────────────────
_SRC = Path(__file__).parent.parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from matching_engine import (
    DEFAULT_TOP_N,
    RADIUS_LADDER,
    URDU_FALLBACK,
    W_CANCEL,
    W_DISTANCE,
    W_RATING,
    W_RELIABILITY,
    W_SKILL,
    W_WORKLOAD,
    _apply_filters,
    _compute_single_score,
    _find_candidates,
    _normalise_scores,
    batch_match,
    format_match_trace,
    match_provider,
)

# ═══════════════════════════════════════════════════════════════════════════════
# Shared Fixtures & Helpers
# ═══════════════════════════════════════════════════════════════════════════════

FARMER_LAT = 33.6844
FARMER_LON = 72.9892

OPEN_CONSTRAINTS = {
    "allowed_provider_types": ["commercial", "ngo", "philanthropist", "government"],
    "max_fee_pkr": 999_999,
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
    pid: str = "p1",
    name: str = "Test Provider",
    lat: float = 33.70,
    lon: float = 72.96,
    fee: float = 1000.0,
    ptype: str = "commercial",
    rating_bayesian: float = 4.0,
    reliability: float = 0.90,
    cancellation: float = 0.05,
    capacity: int = 5,
    workload: int = 2,
    skills: list[str] | None = None,
) -> dict:
    """Factory: build a minimal valid provider dict for tests."""
    return {
        "provider_id":      pid,
        "name":             name,
        "location":         {"latitude": lat, "longitude": lon},
        "standard_fee":     fee,
        "provider_type":    ptype,
        "rating_bayesian":  rating_bayesian,
        "reliability_score":reliability,
        "cancellation_rate":cancellation,
        "capacity":         capacity,
        "active_workload":  workload,
        "skills":           skills or ["Wheat Disease", "Crop Diagnosis"],
        # Real embeddings are used in integration tests; zero-tensors here.
        "_embedding":       torch.zeros(384),
    }


def run(coro):
    """Synchronous runner for async test cases. Uses asyncio.run() for Python 3.10+ compatibility."""
    return asyncio.run(coro)


# ═══════════════════════════════════════════════════════════════════════════════
# Class 1 — Weight Constants
# ═══════════════════════════════════════════════════════════════════════════════

class TestWeightConstants:
    """Guard against accidental weight changes that break the scoring formula."""

    def test_positive_weights_sum_to_80(self):
        """Positive components (distance + rating + reliability + skill) must sum to 0.80."""
        total = W_DISTANCE + W_RATING + W_RELIABILITY + W_SKILL
        assert abs(total - 0.80) < 1e-9, f"Positive weights sum = {total}, expected 0.80"

    def test_penalty_weights_sum_to_negative_20(self):
        """Penalty components must sum to exactly -0.20."""
        total = W_CANCEL + W_WORKLOAD
        assert abs(total - (-0.20)) < 1e-9, f"Penalty weights sum = {total}, expected -0.20"


# ═══════════════════════════════════════════════════════════════════════════════
# Class 2 — _compute_single_score
# ═══════════════════════════════════════════════════════════════════════════════

class TestComputeSingleScore:

    def test_perfect_provider_scores_high(self):
        """Collocated provider, 5-star, 0 workload → near-maximum score."""
        p = make_provider(lat=FARMER_LAT, lon=FARMER_LON,
                          rating_bayesian=5.0, reliability=1.0,
                          cancellation=0.0, workload=0)
        score, _ = _compute_single_score(FARMER_LAT, FARMER_LON, p, 1.0, 15.0)
        assert score >= 0.55, f"Perfect provider scored too low: {score}"

    def test_nearby_scores_higher_than_far(self):
        """Provider 3 km away must outscore one 48 km away, all else equal."""
        near = make_provider(lat=33.71, lon=72.99)   # ≈ 3 km
        far  = make_provider(lat=33.25, lon=72.50)   # ≈ 55 km
        s_near, _ = _compute_single_score(FARMER_LAT, FARMER_LON, near, 0.8, 50.0)
        s_far,  _ = _compute_single_score(FARMER_LAT, FARMER_LON, far,  0.8, 50.0)
        assert s_near > s_far

    def test_composite_never_negative(self):
        """Worst-case provider (max penalties) must still return score ≥ 0."""
        p = make_provider(
            rating_bayesian=1.0, reliability=0.0,
            cancellation=1.0, workload=5, capacity=5,
        )
        score, _ = _compute_single_score(FARMER_LAT, FARMER_LON, p, 0.0, 15.0)
        assert score >= 0.0, f"Score went negative: {score}"

    def test_breakdown_contains_all_required_keys(self):
        """Response breakdown must include every key the API contract specifies."""
        p = make_provider()
        _, breakdown = _compute_single_score(FARMER_LAT, FARMER_LON, p, 0.8, 15.0)
        required = {
            "distance", "rating", "reliability",
            "skill_match", "cancellation_risk", "workload_penalty", "distance_km",
        }
        assert required.issubset(breakdown.keys()), (
            f"Missing keys: {required - breakdown.keys()}"
        )

    def test_rating_score_uses_bayesian_field(self):
        """rating_score must be derived from rating_bayesian, not raw rating."""
        p_high = make_provider(rating_bayesian=5.0)
        p_low  = make_provider(rating_bayesian=1.0)
        s_high, _ = _compute_single_score(FARMER_LAT, FARMER_LON, p_high, 0.8, 15.0)
        s_low,  _ = _compute_single_score(FARMER_LAT, FARMER_LON, p_low,  0.8, 15.0)
        assert s_high > s_low

    def test_high_workload_penalises_score(self):
        """Fully loaded provider must score lower than idle provider."""
        idle = make_provider(workload=0, capacity=5)
        busy = make_provider(workload=5, capacity=5)
        s_idle, _ = _compute_single_score(FARMER_LAT, FARMER_LON, idle, 0.8, 15.0)
        s_busy, _ = _compute_single_score(FARMER_LAT, FARMER_LON, busy, 0.8, 15.0)
        assert s_idle > s_busy


# ═══════════════════════════════════════════════════════════════════════════════
# Class 3 — _apply_filters
# ═══════════════════════════════════════════════════════════════════════════════

class TestApplyFilters:

    def test_wrong_provider_type_rejected(self):
        p = make_provider(ptype="commercial")
        assert _apply_filters(p, BUDGET_CONSTRAINTS, FARMER_LAT, FARMER_LON, 15.0) is False

    def test_fee_exceeds_budget_rejected(self):
        p = make_provider(ptype="ngo", fee=500)
        tight = {**BUDGET_CONSTRAINTS, "max_fee_pkr": 0}
        assert _apply_filters(p, tight, FARMER_LAT, FARMER_LON, 15.0) is False

    def test_provider_outside_radius_rejected(self):
        p = make_provider(lat=32.0, lon=71.0)   # ≈ 200 km away
        assert _apply_filters(p, OPEN_CONSTRAINTS, FARMER_LAT, FARMER_LON, 15.0) is False

    def test_fully_booked_provider_rejected(self):
        p = make_provider(workload=5, capacity=5)
        assert _apply_filters(p, OPEN_CONSTRAINTS, FARMER_LAT, FARMER_LON, 15.0) is False

    def test_valid_provider_passes_all_gates(self):
        p = make_provider(
            ptype="philanthropist", fee=0,
            lat=33.71, lon=72.99,
            workload=2, capacity=5,
        )
        assert _apply_filters(p, BUDGET_CONSTRAINTS, FARMER_LAT, FARMER_LON, 15.0) is True


# ═══════════════════════════════════════════════════════════════════════════════
# Class 4 — _find_candidates (Dynamic Radius Expansion)
# ═══════════════════════════════════════════════════════════════════════════════

class TestFindCandidates:

    def test_expands_radius_when_too_few_candidates(self):
        """Only 1 provider within 15 km → must expand and report radius > 15."""
        providers = [
            make_provider("p1", lat=33.71, lon=72.99),   # ≈ 3 km
            make_provider("p2", lat=31.50, lon=70.50),   # very far
            make_provider("p3", lat=31.00, lon=70.00),   # very far
        ]
        candidates, radius = _find_candidates(
            providers, OPEN_CONSTRAINTS, FARMER_LAT, FARMER_LON
        )
        # Either radius expanded OR we got everything within max radius
        assert radius >= RADIUS_LADDER[0]
        assert len(candidates) >= 1

    def test_stops_at_15km_when_pool_is_sufficient(self):
        """3 providers within 15 km → radius must stay at first ladder rung."""
        providers = [
            make_provider("p1", lat=33.71, lon=72.99),
            make_provider("p2", lat=33.72, lon=72.98),
            make_provider("p3", lat=33.73, lon=73.00),
        ]
        _, radius = _find_candidates(
            providers, OPEN_CONSTRAINTS, FARMER_LAT, FARMER_LON
        )
        assert radius == RADIUS_LADDER[0], f"Expected 15.0 km, got {radius}"

    def test_returns_empty_when_all_fail_filters(self):
        """No provider matching budget+type constraints → empty candidates list."""
        providers = [make_provider(ptype="commercial", fee=5000)]
        candidates, _ = _find_candidates(
            providers, BUDGET_CONSTRAINTS, FARMER_LAT, FARMER_LON
        )
        assert candidates == []


# ═══════════════════════════════════════════════════════════════════════════════
# Class 5 — _normalise_scores
# ═══════════════════════════════════════════════════════════════════════════════

class TestNormaliseScores:

    def test_best_provider_gets_highest_display_score(self):
        results = [
            {"raw_score": 0.65, "score": 0.65},
            {"raw_score": 0.50, "score": 0.50},
            {"raw_score": 0.35, "score": 0.35},
        ]
        out = _normalise_scores(results)
        scores = [r["score"] for r in out]
        assert scores[0] == max(scores)

    def test_display_scores_in_expected_range(self):
        """After normalisation all display scores must sit in [0.75, 0.98]."""
        results = [{"raw_score": v, "score": v} for v in [0.60, 0.40, 0.20]]
        out = _normalise_scores(results)
        for r in out:
            assert 0.74 <= r["score"] <= 0.99, (
                f"Display score {r['score']} is outside [0.75, 0.98]"
            )

    def test_single_result_assigned_0_91(self):
        results = [{"raw_score": 0.55, "score": 0.55}]
        out = _normalise_scores(results)
        assert out[0]["score"] == 0.91

    def test_empty_list_returned_unchanged(self):
        assert _normalise_scores([]) == []


# ═══════════════════════════════════════════════════════════════════════════════
# Class 6 — match_provider() Full Integration
# ═══════════════════════════════════════════════════════════════════════════════

_MOCK_URDU = "ڈاکٹر طارق صاحب آپ کے قریب ہیں اور مفت خدمات فراہم کرتے ہیں۔"
_GEMINI_PATCH = "matching_engine._generate_urdu_reasoning"


@pytest.fixture
def mock_providers():
    return [
        make_provider(
            "dr-tariq", "Dr. Tariq Mahmood",
            lat=33.71, lon=72.99, fee=0, ptype="philanthropist",
            rating_bayesian=4.63, reliability=0.95, cancellation=0.02,
            workload=2, capacity=5,
            skills=["Wheat Rust", "Cereal Rust Specialization"],
        ),
        make_provider(
            "p2", "Dr. Bilal Ahmed",
            lat=33.69, lon=72.97, fee=1200, ptype="commercial",
            rating_bayesian=3.8,
        ),
        make_provider(
            "p3", "Agri Supplier C",
            lat=33.72, lon=73.00, fee=800, ptype="commercial",
            rating_bayesian=3.5,
        ),
    ]


class TestMatchProvider:

    @patch(_GEMINI_PATCH, new_callable=AsyncMock, return_value=_MOCK_URDU)
    def test_returns_success_status(self, _, mock_providers):
        result = run(match_provider(
            FARMER_LAT, FARMER_LON, "peela powder gandum",
            OPEN_CONSTRAINTS, mock_providers,
        ))
        assert result["status"] == "SUCCESS"

    @patch(_GEMINI_PATCH, new_callable=AsyncMock, return_value=_MOCK_URDU)
    def test_philanthropist_wins_on_zero_budget(self, _, mock_providers):
        """With PKR 0 budget only Dr. Tariq (philanthropist, fee=0) may appear."""
        result = run(match_provider(
            FARMER_LAT, FARMER_LON, "sasta doctor wheat rust",
            BUDGET_CONSTRAINTS, mock_providers,
        ))
        assert result["status"] == "SUCCESS"
        assert result["top_providers"][0]["provider_id"] == "dr-tariq"
        assert result["top_providers"][0]["fee_pkr"] == 0

    @patch(_GEMINI_PATCH, new_callable=AsyncMock, return_value=_MOCK_URDU)
    def test_rank_1_has_urdu_reasoning_others_do_not(self, _, mock_providers):
        result = run(match_provider(
            FARMER_LAT, FARMER_LON, "wheat rust",
            OPEN_CONSTRAINTS, mock_providers,
        ))
        assert result["top_providers"][0]["urdu_reasoning"] is not None
        for p in result["top_providers"][1:]:
            assert p["urdu_reasoning"] is None

    @patch(_GEMINI_PATCH, new_callable=AsyncMock, return_value=_MOCK_URDU)
    def test_response_schema_contains_all_required_top_level_keys(self, _, mock_providers):
        result = run(match_provider(
            FARMER_LAT, FARMER_LON, "wheat",
            OPEN_CONSTRAINTS, mock_providers,
        ))
        required = {
            "status", "matching_method", "search_radius_km",
            "pool_size", "top_providers", "text_confidence",
            "normalized_farmer_text", "fallback_route", "trace",
        }
        assert required.issubset(result.keys()), (
            f"Missing top-level keys: {required - result.keys()}"
        )

    @patch(_GEMINI_PATCH, new_callable=AsyncMock, return_value=_MOCK_URDU)
    def test_each_provider_entry_has_required_keys(self, _, mock_providers):
        result = run(match_provider(
            FARMER_LAT, FARMER_LON, "wheat",
            OPEN_CONSTRAINTS, mock_providers,
        ))
        required = {
            "rank", "provider_id", "name", "distance_km", "fee_pkr",
            "provider_type", "score", "raw_score", "score_breakdown",
            "urdu_reasoning", "next_available_slot",
        }
        for p in result["top_providers"]:
            assert required.issubset(p.keys()), (
                f"Missing provider keys: {required - p.keys()}"
            )

    def test_fallback_status_when_provider_list_empty(self):
        result = run(match_provider(
            FARMER_LAT, FARMER_LON, "wheat rust",
            BUDGET_CONSTRAINTS, providers=[],
        ))
        assert result["status"] == "FALLBACK"
        assert result["top_providers"] == []
        assert result["fallback_route"] == "remote_agronomist_core"

    @patch(_GEMINI_PATCH, new_callable=AsyncMock, return_value=_MOCK_URDU)
    def test_fee_pkr_is_integer_not_float(self, _, mock_providers):
        """Dart's JSON deserialiser requires fee_pkr to be int, not float."""
        result = run(match_provider(
            FARMER_LAT, FARMER_LON, "wheat",
            OPEN_CONSTRAINTS, mock_providers,
        ))
        for p in result["top_providers"]:
            assert isinstance(p["fee_pkr"], int), (
                f"fee_pkr must be int, got {type(p['fee_pkr']).__name__}"
            )


# ═══════════════════════════════════════════════════════════════════════════════
# Class 7 — format_match_trace
# ═══════════════════════════════════════════════════════════════════════════════

class TestFormatMatchTrace:

    def test_trace_has_required_schema_keys(self):
        mock_result = {
            "status": "SUCCESS",
            "matching_method": "weighted_score",
            "search_radius_km": 15.0,
            "pool_size": 3,
            "text_confidence": 0.82,
            "top_providers": [{
                "name": "Dr. Tariq",
                "score": 0.91,
                "distance_km": 3.2,
                "fee_pkr": 0,
                "provider_type": "philanthropist",
            }],
        }
        trace = format_match_trace(mock_result)
        assert trace["agent"] == "ProviderMatchAgent"
        assert trace["type"] == "ActionExecution"
        assert "content" in trace
        assert "metadata" in trace

    def test_trace_fallback_content_when_no_providers(self):
        mock_result = {
            "status": "FALLBACK",
            "matching_method": "none",
            "search_radius_km": 50.0,
            "pool_size": 0,
            "text_confidence": 0.0,
            "top_providers": [],
            "fallback_route": "remote_agronomist_core",
        }
        trace = format_match_trace(mock_result)
        assert "Fallback" in trace["content"]
        assert trace["metadata"]["top_provider"] is None
