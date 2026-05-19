"""
Tests for Task 10 — Dynamic Pricing Engine
AgriShield | feature/ahmad-ai branch

Run:
    pytest src/tests/test_pricing_engine.py -v

No external API calls, no server required.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# ── Import path bootstrap ─────────────────────────────────────────────────────
_SRC = Path(__file__).parent.parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from pricing_engine import (
    COMPLEXITY_PREMIUM,
    KM_RATE_PKR,
    LOYALTY_DISCOUNT_PKR,
    SEASON_MULTIPLIER,
    SURGE_CAP_MULTIPLIER,
    URGENCY_FACTOR,
    _RF_FEATURE_COLS,
    _RF_MODEL,
    _compute_surge_amount,
    _rf_predict,
    calculate_dynamic_pricing,
    detect_current_season,
)

# ═══════════════════════════════════════════════════════════════════════════════
# Shared Fixtures & Helpers
# ═══════════════════════════════════════════════════════════════════════════════


class MockProvider:
    """Minimal provider object that mirrors what ProviderRepository returns."""
    def __init__(
        self,
        standard_fee: float,
        name: str = "Dr. Test",
        provider_type: str = "commercial",
    ):
        self.standard_fee  = standard_fee
        self.name          = name
        self.provider_type = provider_type


COMMERCIAL = MockProvider(1500, "Dr. Tariq", "commercial")
PHILANTHROPIST = MockProvider(0, "Dr. Fatima", "philanthropist")


# ═══════════════════════════════════════════════════════════════════════════════
# Class 1 — Constants Validation
# ═══════════════════════════════════════════════════════════════════════════════

class TestConstants:

    def test_complexity_premium_values_are_correct(self):
        assert COMPLEXITY_PREMIUM["basic"]        == 0.0
        assert COMPLEXITY_PREMIUM["intermediate"] == 300.0
        assert COMPLEXITY_PREMIUM["complex"]      == 700.0

    def test_urgency_factors_ordered_correctly(self):
        """urgent must be highest, flexible lowest."""
        assert URGENCY_FACTOR["urgent"] > URGENCY_FACTOR["next_day"] > URGENCY_FACTOR["flexible"]

    def test_season_multipliers_ordered_correctly(self):
        """kharif_harvest > rabi_sowing > off_season."""
        assert SEASON_MULTIPLIER["kharif_harvest"] > SEASON_MULTIPLIER["rabi_sowing"] > SEASON_MULTIPLIER["off_season"]


# ═══════════════════════════════════════════════════════════════════════════════
# Class 2 — detect_current_season
# ═══════════════════════════════════════════════════════════════════════════════

class TestDetectSeason:

    def test_returns_valid_season_key(self):
        """Output must always be one of the three recognised keys."""
        season = detect_current_season()
        assert season in SEASON_MULTIPLIER

    def test_season_has_corresponding_multiplier(self):
        """Auto-detected season must resolve to a multiplier."""
        season = detect_current_season()
        assert isinstance(SEASON_MULTIPLIER[season], float)

    def test_off_season_is_default_for_most_months(self):
        """June is always off_season regardless of location."""
        import unittest.mock as mock
        with mock.patch("pricing_engine.datetime") as mock_dt:
            mock_dt.now.return_value.month = 6
            assert detect_current_season() == "off_season"


# ═══════════════════════════════════════════════════════════════════════════════
# Class 3 — _compute_surge_amount
# ═══════════════════════════════════════════════════════════════════════════════

class TestSurgeComputation:

    def test_surge_math_worked_example(self):
        """Replicates the spec's worked example: 4 bookings / 2 slots, urgent, kharif."""
        surge, multiplier = _compute_surge_amount(
            visit_fee=1500, active_bookings=4, available_slots=2,
            urgency_level="urgent", current_season="kharif_harvest",
        )
        # d/s=2.0, urgency=1.5, season=1.4 → ×4.2, raw_surge=1500×3.2=4800 → capped at 3000
        assert surge == 3000.0
        assert abs(multiplier - 4.2) < 0.01

    def test_surge_capped_at_2x_visit_fee(self):
        """Surge must never exceed 2× the visit_fee."""
        surge, _ = _compute_surge_amount(
            visit_fee=1000, active_bookings=8, available_slots=1,
            urgency_level="urgent", current_season="kharif_harvest",
        )
        assert surge <= 1000 * SURGE_CAP_MULTIPLIER

    def test_zero_fee_produces_zero_surge(self):
        """Philanthropist with fee=0 must produce zero surge regardless of demand."""
        surge, _ = _compute_surge_amount(
            visit_fee=0, active_bookings=8, available_slots=1,
            urgency_level="urgent", current_season="kharif_harvest",
        )
        assert surge == 0.0

    def test_zero_available_slots_does_not_crash(self):
        """available_slots=0 must not raise ZeroDivisionError."""
        surge, _ = _compute_surge_amount(
            visit_fee=1000, active_bookings=5, available_slots=0,
            urgency_level="flexible", current_season="off_season",
        )
        assert surge >= 0.0

    def test_flexible_off_season_has_lowest_surge(self):
        """Flexible urgency + off_season must produce lower surge than urgent + kharif."""
        surge_low, _ = _compute_surge_amount(1000, 2, 2, "flexible", "off_season")
        surge_high, _ = _compute_surge_amount(1000, 2, 2, "urgent", "kharif_harvest")
        assert surge_low < surge_high


# ═══════════════════════════════════════════════════════════════════════════════
# Class 4 — calculate_dynamic_pricing (Main Function)
# ═══════════════════════════════════════════════════════════════════════════════

class TestCalculateDynamicPricing:

    # ── Spec Test 1: Standard commercial booking ──────────────────────────────
    def test_spec_scenario_commercial_booking(self):
        receipt = calculate_dynamic_pricing(
            provider=MockProvider(1500),
            distance_km=8.4,
            urgency_level="urgent",
            complexity_tier="complex",
            current_season="kharif_harvest",
            farmer_is_returning=False,
            subsidy_flag=False,
            active_bookings=4,
            available_slots=2,
        )
        assert receipt["visit_fee"]          == 1500.0
        assert receipt["travel_allowance"]   == pytest.approx(126.0, abs=0.01)  # 8.4 × 15
        assert receipt["complexity_premium"] == 700.0
        assert receipt["final_price_pkr"]    > 0
        assert receipt["receipt_labels"]["Total"] == receipt["final_price_pkr"]
        assert "rf_predicted_price" in receipt
        assert isinstance(receipt["trace"], str) and len(receipt["trace"]) > 0

    # ── Spec Test 2: Safety net full subsidy override ─────────────────────────
    def test_spec_scenario_safety_net_subsidy(self):
        receipt = calculate_dynamic_pricing(
            provider=MockProvider(1500),
            distance_km=5.0,
            urgency_level="next_day",
            complexity_tier="intermediate",
            current_season="off_season",
            farmer_is_returning=False,
            subsidy_flag=True,
            active_bookings=1,
            available_slots=5,
        )
        assert receipt["final_price_pkr"]        == 0.0
        assert receipt["safety_net_subsidy"]     > 0.0
        assert receipt["receipt_labels"]["Total"] == 0.0

    # ── Spec Test 3: Philanthropist — zero fee, no surge ─────────────────────
    def test_spec_scenario_philanthropist_zero_surge(self):
        receipt = calculate_dynamic_pricing(
            provider=PHILANTHROPIST,
            distance_km=3.2,
            urgency_level="urgent",
            complexity_tier="complex",
            current_season="kharif_harvest",
            farmer_is_returning=False,
            subsidy_flag=False,
            active_bookings=5,
            available_slots=1,
        )
        assert receipt["visit_fee"]       == 0.0
        assert receipt["surge_amount"]    == 0.0
        assert receipt["travel_allowance"] == pytest.approx(3.2 * KM_RATE_PKR, abs=0.01)

    # ── Spec Test 4: Loyalty discount exactly PKR 150 ────────────────────────
    def test_spec_scenario_loyalty_discount(self):
        base_kwargs = dict(
            provider=MockProvider(1000),
            distance_km=5.0,
            urgency_level="flexible",
            complexity_tier="basic",
            current_season="off_season",
            subsidy_flag=False,
            active_bookings=1,
            available_slots=5,
        )
        no_loyalty = calculate_dynamic_pricing(farmer_is_returning=False, **base_kwargs)
        with_loyalty = calculate_dynamic_pricing(farmer_is_returning=True, **base_kwargs)
        diff = no_loyalty["final_price_pkr"] - with_loyalty["final_price_pkr"]
        assert abs(diff - LOYALTY_DISCOUNT_PKR) < 0.01

    def test_response_has_all_required_keys(self):
        receipt = calculate_dynamic_pricing(
            provider=COMMERCIAL, distance_km=10.0,
            urgency_level="flexible", complexity_tier="basic",
            current_season="off_season", farmer_is_returning=False,
            subsidy_flag=False, active_bookings=1, available_slots=5,
        )
        required = {
            "visit_fee", "travel_allowance", "complexity_premium",
            "surge_amount", "surge_multiplier", "loyalty_discount",
            "safety_net_subsidy", "final_price_pkr", "receipt_labels",
            "rf_predicted_price", "rf_feature_importances", "trace",
        }
        assert required.issubset(receipt.keys())

    def test_receipt_labels_has_all_locked_keys(self):
        """Flutter depends on these exact strings — must never change."""
        receipt = calculate_dynamic_pricing(
            provider=COMMERCIAL, distance_km=10.0,
            urgency_level="flexible", complexity_tier="basic",
            current_season="off_season", farmer_is_returning=False,
            subsidy_flag=False, active_bookings=1, available_slots=5,
        )
        locked_keys = {
            "Base Fare", "Travel Allowance", "Severity Surcharge",
            "Surge", "Loyalty Discount", "Safety Net Subsidy", "Total",
        }
        assert locked_keys == set(receipt["receipt_labels"].keys())

    def test_final_price_never_negative(self):
        """Deep discount scenario (returning farmer, zero fee) must floor at 0."""
        receipt = calculate_dynamic_pricing(
            provider=PHILANTHROPIST, distance_km=0.5,
            urgency_level="flexible", complexity_tier="basic",
            current_season="off_season", farmer_is_returning=True,
            subsidy_flag=False, active_bookings=0, available_slots=5,
        )
        assert receipt["final_price_pkr"] >= 0.0

    def test_trace_is_plain_string(self):
        """Samad's orchestrator appends trace as a string — must not be a dict."""
        receipt = calculate_dynamic_pricing(
            provider=COMMERCIAL, distance_km=10.0,
            urgency_level="urgent", complexity_tier="complex",
            current_season="kharif_harvest", farmer_is_returning=False,
            subsidy_flag=False, active_bookings=3, available_slots=2,
        )
        assert isinstance(receipt["trace"], str)


# ═══════════════════════════════════════════════════════════════════════════════
# Class 5 — Random Forest Predictor
# ═══════════════════════════════════════════════════════════════════════════════

class TestRFPredictor:

    def test_feature_importances_sum_to_approximately_one(self):
        _, importances = _rf_predict(
            distance_km=10.0, complexity_tier="intermediate",
            urgency_level="next_day", current_season="rabi_sowing",
            is_returning=False, base_fee=1000.0,
            active_bookings=2, available_slots=5,
        )
        total = sum(importances.values())
        assert abs(total - 1.0) < 0.01, f"Importances sum = {total}, expected ≈ 1.0"

    def test_unseen_label_does_not_raise(self):
        """safe_encode() must silently return 0 for unknown labels."""
        price, importances = _rf_predict(
            distance_km=5.0, complexity_tier="UNKNOWN_TIER",
            urgency_level="UNKNOWN_URGENCY", current_season="UNKNOWN_SEASON",
            is_returning=False, base_fee=500.0,
            active_bookings=1, available_slots=5,
        )
        assert price >= 0.0
        assert len(importances) == len(_RF_FEATURE_COLS)
