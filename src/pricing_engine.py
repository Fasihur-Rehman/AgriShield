"""
src/pricing_engine.py
=====================
AgriShield — Dynamic Pricing Engine  |  feature/ahmad-ai

Computes transparent, itemised price quotes for farmer-to-provider bookings.
Implements a 6-component formula (visit_fee + travel + complexity + surge
− loyalty − subsidy) and augments it with a Random Forest secondary
predictor whose ``feature_importances_`` are surfaced in the agent trace
(required by judging rubric).

Called by:
    POST /api/pricing/quote  (src/main.py)
    PricingAgent             (Samad's Antigravity orchestrator)

Output consumers:
    Flutter pricing card     → receipt_labels  (Faseeh — DO NOT rename keys)
    PDF receipt generator    → receipt_labels, final_price_pkr  (Ahmad Day 3)
    Agent trace logger       → trace string    (Samad)
    Judging demo             → rf_feature_importances in trace

Dependencies:
    pip install scikit-learn pandas numpy
"""

from __future__ import annotations

import logging
import math
import random
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import LabelEncoder

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 1 ─ Pricing Constants
# ═══════════════════════════════════════════════════════════════════════════════

#: PKR per km — standard rural travel allowance rate
KM_RATE_PKR: float = 15.0

#: Flat loyalty discount for returning farmers
LOYALTY_DISCOUNT_PKR: float = 150.0

#: Surge is capped at this multiple of the visit_fee to prevent runaway pricing
SURGE_CAP_MULTIPLIER: float = 2.0

COMPLEXITY_PREMIUM: dict[str, float] = {
    "basic":        0.0,
    "intermediate": 300.0,
    "complex":      700.0,
}

URGENCY_FACTOR: dict[str, float] = {
    "urgent":   1.5,
    "next_day": 1.1,
    "flexible": 1.0,
}

#: Seasonal demand multipliers calibrated for Punjab / KPK crop calendar
SEASON_MULTIPLIER: dict[str, float] = {
    "kharif_harvest": 1.4,   # Oct       — peak harvest season
    "rabi_sowing":    1.25,  # Nov–Dec   — sowing rush
    "off_season":     0.85,  # all other months
}

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 2 ─ Season Auto-Detection
# ═══════════════════════════════════════════════════════════════════════════════


def detect_current_season() -> str:
    """
    Derive the current agricultural season from the system month.

    Season mapping (Pakistan crop calendar):
        October           → kharif_harvest  (peak demand, ×1.4)
        November–December → rabi_sowing     (sowing rush, ×1.25)
        All other months  → off_season      (low demand, ×0.85)

    Note: The spec listed November in both kharif_harvest and rabi_sowing
    (unreachable elif). Fixed here: October is kharif_harvest, November
    transitions to rabi_sowing.

    Returns:
        str: One of 'kharif_harvest' | 'rabi_sowing' | 'off_season'
    """
    month = datetime.now().month
    if month == 10:
        return "kharif_harvest"
    elif month in (11, 12):
        return "rabi_sowing"
    else:
        return "off_season"


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 3 ─ Surge Calculator
# ═══════════════════════════════════════════════════════════════════════════════


def _compute_surge_amount(
    visit_fee: float,
    active_bookings: int,
    available_slots: int,
    urgency_level: str,
    current_season: str,
) -> tuple[float, float]:
    """
    Compute the demand-driven surge in PKR and the effective multiplier applied.

    Formula:
        demand_supply_ratio = clamp(active_bookings / available_slots, 1.0, 3.0)
        effective_multiplier = demand_supply_ratio × urgency_factor × season_multiplier
        raw_surge = visit_fee × (effective_multiplier − 1.0)
        surge_amount = clamp(raw_surge, 0, SURGE_CAP_MULTIPLIER × visit_fee)

    Important:
        - Surge is computed on ``visit_fee`` ONLY — not on the full subtotal.
        - A zero visit_fee (philanthropist) produces zero surge automatically.
        - ``available_slots`` floored at 1 to prevent division-by-zero.

    Returns:
        tuple[float, float]: (surge_amount_pkr, effective_multiplier)
    """
    # Guard: prevent division-by-zero when provider is fully booked
    safe_slots = max(available_slots, 1)

    demand_supply_ratio = min(max(active_bookings / safe_slots, 1.0), 3.0)
    urgency = URGENCY_FACTOR.get(urgency_level, 1.0)
    season  = SEASON_MULTIPLIER.get(current_season, 1.0)

    effective_multiplier = demand_supply_ratio * urgency * season
    raw_surge  = visit_fee * (effective_multiplier - 1.0)
    max_surge  = visit_fee * SURGE_CAP_MULTIPLIER
    surge_amount = max(0.0, min(raw_surge, max_surge))

    logger.debug(
        "Surge: d/s=%.2f × urgency=%.2f × season=%.2f = ×%.3f → PKR %.0f",
        demand_supply_ratio, urgency, season, effective_multiplier, surge_amount,
    )
    return round(surge_amount, 2), round(effective_multiplier, 3)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 4 ─ Random Forest: Training Data Generator
# ═══════════════════════════════════════════════════════════════════════════════


def _generate_mock_training_data() -> pd.DataFrame:
    """
    Generate 50 synthetic booking rows to train the RF price predictor.

    Features mirror the exact inputs to ``calculate_dynamic_pricing()``.
    Prices are computed using the same formula so the RF learns the true
    pricing function and its feature_importances_ reflect real factor weights.

    Returns:
        pd.DataFrame: Training dataset with 8 features and 'final_price_pkr' target.
    """
    random.seed(42)
    np.random.seed(42)

    complexity_options = ["basic", "intermediate", "complex"]
    urgency_options    = ["urgent", "next_day", "flexible"]
    season_options     = ["kharif_harvest", "rabi_sowing", "off_season"]

    rows: list[dict[str, Any]] = []
    for _ in range(50):
        distance_km     = round(random.uniform(1.0, 45.0), 1)
        complexity      = random.choice(complexity_options)
        urgency         = random.choice(urgency_options)
        season          = random.choice(season_options)
        is_returning    = random.choice([0, 1])
        base_fee        = float(random.choice([0, 500, 1000, 1500, 2000]))
        active_bookings = random.randint(0, 8)
        available_slots = random.randint(1, 10)

        # Compute price using the canonical formula
        travel   = distance_km * KM_RATE_PKR
        premium  = COMPLEXITY_PREMIUM[complexity]
        d_s      = min(max(active_bookings / max(available_slots, 1), 1.0), 3.0)
        urg      = URGENCY_FACTOR[urgency]
        seas     = SEASON_MULTIPLIER[season]
        raw_surge = base_fee * (d_s * urg * seas - 1.0)
        surge    = max(0.0, min(raw_surge, base_fee * SURGE_CAP_MULTIPLIER))
        loyalty  = LOYALTY_DISCOUNT_PKR if is_returning else 0.0
        price    = max(0.0, base_fee + travel + premium + surge - loyalty)

        rows.append({
            "distance_km":     distance_km,
            "complexity_tier": complexity,
            "urgency_level":   urgency,
            "current_season":  season,
            "is_returning":    is_returning,
            "base_fee":        base_fee,
            "active_bookings": active_bookings,
            "available_slots": available_slots,
            "final_price_pkr": round(price, 2),
        })

    return pd.DataFrame(rows)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 5 ─ Random Forest: Model Training
# ═══════════════════════════════════════════════════════════════════════════════


def _train_rf_model() -> tuple[RandomForestRegressor, dict[str, LabelEncoder], list[str]]:
    """
    Train a RandomForestRegressor on synthetic booking data.

    Called once at module import — runs in < 200ms and is free at request time.
    This is the design required by the spec to avoid 3–5s first-request latency.

    Returns:
        tuple: (trained_model, label_encoders dict, feature_names list)
    """
    df = _generate_mock_training_data()

    cat_cols = ["complexity_tier", "urgency_level", "current_season"]
    encoders: dict[str, LabelEncoder] = {}
    for col in cat_cols:
        le = LabelEncoder()
        df[col] = le.fit_transform(df[col])
        encoders[col] = le

    feature_cols = [
        "distance_km", "complexity_tier", "urgency_level",
        "current_season", "is_returning", "base_fee",
        "active_bookings", "available_slots",
    ]
    X = df[feature_cols].values
    y = df["final_price_pkr"].values

    model = RandomForestRegressor(n_estimators=100, random_state=42)
    model.fit(X, y)
    logger.info("RF pricing model trained on %d samples.", len(df))
    return model, encoders, feature_cols


# ── Trained once at import — shared across all requests ───────────────────────
_RF_MODEL, _RF_ENCODERS, _RF_FEATURE_COLS = _train_rf_model()


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 6 ─ Random Forest: Inference
# ═══════════════════════════════════════════════════════════════════════════════


def _rf_predict(
    distance_km: float,
    complexity_tier: str,
    urgency_level: str,
    current_season: str,
    is_returning: bool,
    base_fee: float,
    active_bookings: int,
    available_slots: int,
) -> tuple[float, dict[str, float]]:
    """
    Run the trained RF model to produce a secondary price prediction.

    Unseen categorical labels are handled by ``safe_encode()`` → fallback 0
    (no crash, no exception propagation into the pricing pipeline).

    Returns:
        tuple[float, dict]: (predicted_price_pkr, feature_importances_dict)
    """
    def safe_encode(encoder: LabelEncoder, value: str) -> int:
        try:
            return int(encoder.transform([value])[0])
        except ValueError:
            logger.debug("RF encoder: unseen label '%s' → fallback 0", value)
            return 0

    row = np.array([[
        distance_km,
        safe_encode(_RF_ENCODERS["complexity_tier"], complexity_tier),
        safe_encode(_RF_ENCODERS["urgency_level"],   urgency_level),
        safe_encode(_RF_ENCODERS["current_season"],  current_season),
        int(is_returning),
        base_fee,
        active_bookings,
        available_slots,
    ]])

    predicted = float(_RF_MODEL.predict(row)[0])
    importances = {
        col: round(float(imp), 4)
        for col, imp in zip(_RF_FEATURE_COLS, _RF_MODEL.feature_importances_)
    }
    return round(predicted, 2), importances


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 7 ─ Main Public Function
# ═══════════════════════════════════════════════════════════════════════════════


def calculate_dynamic_pricing(
    provider: Any,
    distance_km: float,
    urgency_level: str,
    complexity_tier: str,
    current_season: str,
    farmer_is_returning: bool,
    subsidy_flag: bool,
    active_bookings: int,
    available_slots: int,
) -> dict[str, Any]:
    """
    Calculate the full dynamic price for a farmer-to-provider booking.

    Pricing formula:
        Final Price = visit_fee
                    + travel_allowance       (distance_km × PKR 15)
                    + complexity_premium     (basic:0 / intermediate:300 / complex:700)
                    + surge_amount           (demand/supply × urgency × season, capped 2×)
                    − loyalty_discount       (PKR 150 if returning farmer)
                    − safety_net_subsidy     (full override if subsidy_flag=True → total=0)

    Parameters
    ----------
    provider : Provider-like object
        Must expose ``.standard_fee``, ``.name``, ``.provider_type``.
        Accepts both the Pydantic ``Provider`` model and plain ``MockProvider`` objects.
    distance_km : float
        Haversine distance from farmer to provider (from geo_utils).
    urgency_level : str
        'urgent' | 'next_day' | 'flexible'
    complexity_tier : str
        'basic' | 'intermediate' | 'complex'  — from DiagnosticAgent.
    current_season : str
        'kharif_harvest' | 'rabi_sowing' | 'off_season'
        Auto-derived from system month if not explicitly passed.
    farmer_is_returning : bool
        True if farmer has a prior completed booking in the SQLite DB.
    subsidy_flag : bool
        True if SafetyNetAgent has activated full subsidy mode.
        Overrides entire formula → final_price = PKR 0.
    active_bookings : int
        Current active bookings count (demand signal for surge).
    available_slots : int
        Remaining open slots in availability matrix (supply signal).

    Returns
    -------
    dict with keys:
        visit_fee, travel_allowance, complexity_premium, surge_amount,
        surge_multiplier, loyalty_discount, safety_net_subsidy,
        final_price_pkr, receipt_labels, rf_predicted_price,
        rf_feature_importances, trace
    """
    # ── Step 1: Base components ───────────────────────────────────────────────
    visit_fee          = float(provider.standard_fee)
    travel_allowance   = round(distance_km * KM_RATE_PKR, 2)
    complexity_premium = COMPLEXITY_PREMIUM.get(complexity_tier, 0.0)
    loyalty_discount   = LOYALTY_DISCOUNT_PKR if farmer_is_returning else 0.0

    # ── Step 2: Surge (on visit_fee ONLY — never on the running total) ────────
    surge_amount, surge_multiplier = _compute_surge_amount(
        visit_fee       = visit_fee,
        active_bookings = active_bookings,
        available_slots = available_slots,
        urgency_level   = urgency_level,
        current_season  = current_season,
    )

    # ── Step 3: Pre-subsidy total (floor at 0 — no negative prices) ───────────
    pre_subsidy_total = max(
        0.0,
        visit_fee + travel_allowance + complexity_premium + surge_amount - loyalty_discount,
    )

    # ── Step 4: Safety net override ───────────────────────────────────────────
    if subsidy_flag:
        final_price_pkr    = 0.0
        safety_net_subsidy = round(pre_subsidy_total, 2)  # full cost absorbed
    else:
        final_price_pkr    = round(pre_subsidy_total, 2)
        safety_net_subsidy = 0.0

    # ── Step 5: RF secondary prediction ──────────────────────────────────────
    rf_predicted_price, rf_feature_importances = _rf_predict(
        distance_km     = distance_km,
        complexity_tier = complexity_tier,
        urgency_level   = urgency_level,
        current_season  = current_season,
        is_returning    = farmer_is_returning,
        base_fee        = visit_fee,
        active_bookings = active_bookings,
        available_slots = available_slots,
    )

    # ── Step 6: Agent trace string ────────────────────────────────────────────
    top_factor = max(rf_feature_importances, key=rf_feature_importances.get)
    trace = (
        f"Pricing calculated for {provider.name} ({provider.provider_type}). "
        f"Base: PKR {visit_fee:.0f}, "
        f"Travel: PKR {travel_allowance:.0f} ({distance_km:.1f}km x PKR15), "
        f"Complexity ({complexity_tier}): PKR {complexity_premium:.0f}, "
        f"Surge: PKR {surge_amount:.0f} (x{surge_multiplier:.2f}), "
        f"Loyalty: -PKR {loyalty_discount:.0f}, "
        f"Subsidy: {'ACTIVATED - full cost absorbed' if subsidy_flag else 'not applied'}. "
        f"Final: PKR {final_price_pkr:.0f}. "
        f"RF prediction: PKR {rf_predicted_price:.0f} "
        f"(top factor: {top_factor})."
    )
    logger.info(trace)

    # ── Step 7: Assemble receipt ──────────────────────────────────────────────
    # receipt_labels keys are LOCKED — Flutter and PDF generator map these exactly
    return {
        # Raw components (for internal consumers and API debugging)
        "visit_fee":           visit_fee,
        "travel_allowance":    travel_allowance,
        "complexity_premium":  complexity_premium,
        "surge_amount":        surge_amount,
        "surge_multiplier":    surge_multiplier,
        "loyalty_discount":    loyalty_discount,
        "safety_net_subsidy":  safety_net_subsidy,
        "final_price_pkr":     final_price_pkr,

        # Flutter pricing card — DO NOT rename these keys
        "receipt_labels": {
            "Base Fare":           visit_fee,
            "Travel Allowance":    travel_allowance,
            "Severity Surcharge":  complexity_premium,
            "Surge":               surge_amount,
            "Loyalty Discount":    -loyalty_discount,        # negative = deduction
            "Safety Net Subsidy":  -safety_net_subsidy,      # negative = deduction
            "Total":               final_price_pkr,
        },

        # ML proof for judging — visible in Agent's Mind trace drawer
        "rf_predicted_price":     rf_predicted_price,
        "rf_feature_importances": rf_feature_importances,

        # Agent trace — appended to Samad's pipeline_trace[]
        "trace": trace,
    }
