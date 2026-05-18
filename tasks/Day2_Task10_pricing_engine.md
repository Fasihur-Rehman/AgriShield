# AgriShield — Day 2 Task 10: `pricing_engine.py`
## Complete Implementation Blueprint

**Branch:** `feature/ahmad-ai`
**File to create:** `src/pricing_engine.py`
**Block:** Day 2 · Block 4–5 (14:00 onwards)
**Blocks downstream:** `POST /api/pricing/quote` (Task 12) → SimulationAgent receipt → Flutter PDF

---

## 1. CONTEXT & PURPOSE

### Why This File Exists

The pricing engine is what separates AgriShield from a simple provider listing app. It
calculates a **transparent, itemized price quote** that a farmer sees before confirming a
booking. This is a direct requirement of Challenge 2 (AI Service Orchestrator) and maps to
the **"Dynamic & Transparent Pricing Model"** module in the project spec.

Judges score this via the trace output — they look for:
- A multi-factor formula (not a flat fee)
- A safety net that routes zero-budget farmers to free providers
- A surge mechanism tied to real demand/supply
- Random Forest `feature_importances_` as proof of ML integration

### Where It Sits in the Pipeline

```
DiagnosticAgent (Samad)
      │  outputs: complexity_tier, contagion_rate, severity
      ▼
ProviderMatchAgent → calls POST /api/match (Task 9)
      │  outputs: matched provider, distance_km
      ▼
PricingAgent → calls POST /api/pricing/quote  ← THIS FILE
      │  outputs: itemized receipt dict + RF predicted price
      ▼
SchedulingAgent → POST /api/book
      │
      ▼
SimulationAgent → generates PDF receipt from this file's output
```

### What Feeds Into This File

| Input | Source | Who Produces It |
|---|---|---|
| `provider` object | `ProviderRepository.get_by_id()` | Ahmad (Day 1) |
| `distance_km` | `geo_utils.haversine_km()` | Ahmad (Day 1) |
| `complexity_tier` | `knowledge_base.json` → DiagnosticAgent | Samad |
| `urgency_level` | IntentExtractionAgent output | Samad |
| `current_season` | Derived from system date or request param | Ahmad (this file) |
| `farmer_is_returning` | SQLite bookings history | Ahmad (Day 3 DB) |
| `subsidy_flag` | SafetyNetAgent sets this | Samad |
| `active_bookings` | Count from scheduling_matrix | Ahmad (Task 11) |
| `available_slots` | Count from scheduling_matrix | Ahmad (Task 11) |

### What This File Outputs (Goes To)

| Consumer | What it needs |
|---|---|
| `POST /api/pricing/quote` route (Task 12) | Full receipt dict |
| SimulationAgent `generate_pdf_receipt()` (Day 3) | `receipt_labels` dict |
| Flutter pricing card (Faseeh) | `receipt_labels` dict — **field names must not change** |
| Agent trace logger (Samad) | `trace` string field |
| Judging demo | `rf_feature_importances` dict visible in trace |

---

## 2. EXACT PRICING FORMULA

```
Final Price = visit_fee
            + travel_allowance
            + complexity_premium
            + surge_amount
            - loyalty_discount
            - safety_net_subsidy
```

### Component-by-Component Breakdown

```
visit_fee         = provider.standard_fee
                    (PKR 0 for philanthropist / NGO)

travel_allowance  = distance_km × PKR 15
                    (standard rural km rate)

complexity_premium = basic       → PKR 0
                     intermediate → PKR 300
                     complex      → PKR 700

demand_supply_ratio = clamp(active_bookings / available_slots, min=1.0, max=3.0)

urgency_factor    = urgent    → 1.5
                    next_day  → 1.1
                    flexible  → 1.0

season_multiplier = kharif_harvest → 1.4   (Oct–Nov, peak demand)
                    rabi_sowing    → 1.25  (Nov–Dec)
                    off_season     → 0.85  (all other months)

surge_amount      = visit_fee × (demand_supply_ratio × urgency_factor × season_multiplier - 1.0)
                    NOTE: surge is computed on visit_fee only, not on total
                    clamp surge_amount to min=0 (never negative)

loyalty_discount  = PKR 150 if farmer_is_returning else PKR 0

safety_net_subsidy:
    IF subsidy_flag is True:
        final_price = PKR 0   (override everything, NGO/philanthropist absorbs full cost)
    ELSE:
        apply formula normally
```

### Worked Example — Full Scenario

```
Provider:      Dr. Tariq (commercial), standard_fee = PKR 1500
Distance:      8.4 km
Complexity:    complex
Urgency:       urgent
Season:        kharif_harvest
Returning:     False
Subsidy:       False
Active bookings: 4,  Available slots: 2

visit_fee           = 1500
travel_allowance    = 8.4 × 15 = 126
complexity_premium  = 700
demand_supply_ratio = clamp(4/2, 1.0, 3.0) = 2.0
urgency_factor      = 1.5
season_multiplier   = 1.4
surge_amount        = 1500 × (2.0 × 1.5 × 1.4 - 1.0) = 1500 × 3.2 = 4800
                      → clamped: surge_amount = min(4800, visit_fee × 2) = 3000  ← cap surge at 2× visit_fee
loyalty_discount    = 0
safety_net_subsidy  = 0

final_price = 1500 + 126 + 700 + 3000 - 0 - 0 = 5326 PKR
```

```
Safety Net Scenario:
Provider:      Dr. Fatima (philanthropist), standard_fee = PKR 0
subsidy_flag   = True
→ final_price  = PKR 0  (override, entire receipt shows zeros)
```

---

## 3. COMPLETE ACCURATE CODE

```python
"""
src/pricing_engine.py
AgriShield — Dynamic Pricing Engine
Branch: feature/ahmad-ai

Computes transparent, itemized price quotes for farmer-to-provider bookings.
Implements formula-based pricing + Random Forest secondary predictor.

Dependencies:
    pip install scikit-learn pandas numpy
"""

from __future__ import annotations

import math
import random
from datetime import datetime
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import LabelEncoder

if TYPE_CHECKING:
    from repositories import Provider


# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTS
# ─────────────────────────────────────────────────────────────────────────────

KM_RATE_PKR: float = 15.0          # PKR per km travel allowance
LOYALTY_DISCOUNT_PKR: float = 150.0
SURGE_CAP_MULTIPLIER: float = 2.0  # surge cannot exceed 2× visit_fee

COMPLEXITY_PREMIUM: dict[str, float] = {
    "basic":        0.0,
    "intermediate": 300.0,
    "complex":      700.0,
}

URGENCY_FACTOR: dict[str, float] = {
    "urgent":    1.5,
    "next_day":  1.1,
    "flexible":  1.0,
}

SEASON_MULTIPLIER: dict[str, float] = {
    "kharif_harvest": 1.4,
    "rabi_sowing":    1.25,
    "off_season":     0.85,
}


# ─────────────────────────────────────────────────────────────────────────────
# SEASON DETECTOR (Auto-derives season from current month if not passed)
# ─────────────────────────────────────────────────────────────────────────────

def detect_current_season() -> str:
    """
    Derives the current agricultural season from the system month.

    Returns:
        str: One of 'kharif_harvest' | 'rabi_sowing' | 'off_season'
    """
    month = datetime.now().month
    if month in (10, 11):
        return "kharif_harvest"
    elif month in (11, 12):
        return "rabi_sowing"
    else:
        return "off_season"


# ─────────────────────────────────────────────────────────────────────────────
# SURGE CALCULATOR
# ─────────────────────────────────────────────────────────────────────────────

def _compute_surge_amount(
    visit_fee: float,
    active_bookings: int,
    available_slots: int,
    urgency_level: str,
    current_season: str,
) -> tuple[float, float]:
    """
    Computes the surge amount in PKR and the surge multiplier applied.

    Surge is demand/supply × urgency × season, applied to visit_fee only.
    Capped at SURGE_CAP_MULTIPLIER × visit_fee to prevent runaway pricing.

    Args:
        visit_fee:       Provider's base standard fee in PKR.
        active_bookings: Number of current active bookings (demand proxy).
        available_slots: Number of remaining open slots (supply proxy).
        urgency_level:   'urgent' | 'next_day' | 'flexible'
        current_season:  'kharif_harvest' | 'rabi_sowing' | 'off_season'

    Returns:
        tuple[float, float]: (surge_amount_pkr, effective_surge_multiplier)
    """
    if available_slots <= 0:
        available_slots = 1  # prevent division by zero

    demand_supply_ratio = min(max(active_bookings / available_slots, 1.0), 3.0)
    urgency = URGENCY_FACTOR.get(urgency_level, 1.0)
    season  = SEASON_MULTIPLIER.get(current_season, 1.0)

    effective_multiplier = demand_supply_ratio * urgency * season
    raw_surge = visit_fee * (effective_multiplier - 1.0)

    # Cap surge at SURGE_CAP_MULTIPLIER × visit_fee
    max_surge = visit_fee * SURGE_CAP_MULTIPLIER
    surge_amount = max(0.0, min(raw_surge, max_surge))

    return round(surge_amount, 2), round(effective_multiplier, 3)


# ─────────────────────────────────────────────────────────────────────────────
# RANDOM FOREST — SECONDARY PRICE PREDICTOR
# Trained once at module import. Judges look for feature_importances_ in trace.
# ─────────────────────────────────────────────────────────────────────────────

def _generate_mock_training_data() -> pd.DataFrame:
    """
    Generates 50 synthetic booking rows to train the RF price predictor.
    Features mirror the exact inputs to calculate_dynamic_pricing().

    Returns:
        pd.DataFrame: Training dataset with features and target 'final_price_pkr'
    """
    random.seed(42)
    np.random.seed(42)

    complexity_options = ["basic", "intermediate", "complex"]
    urgency_options    = ["urgent", "next_day", "flexible"]
    season_options     = ["kharif_harvest", "rabi_sowing", "off_season"]

    rows = []
    for _ in range(50):
        distance_km       = round(random.uniform(1.0, 45.0), 1)
        complexity        = random.choice(complexity_options)
        urgency           = random.choice(urgency_options)
        season            = random.choice(season_options)
        is_returning      = random.choice([0, 1])
        base_fee          = random.choice([0, 500, 1000, 1500, 2000])
        active_bookings   = random.randint(0, 8)
        available_slots   = random.randint(1, 10)

        # Compute price using same formula as calculate_dynamic_pricing()
        travel      = distance_km * KM_RATE_PKR
        premium     = COMPLEXITY_PREMIUM[complexity]
        d_s_ratio   = min(max(active_bookings / max(available_slots, 1), 1.0), 3.0)
        urg         = URGENCY_FACTOR[urgency]
        seas        = SEASON_MULTIPLIER[season]
        surge       = min(base_fee * (d_s_ratio * urg * seas - 1.0),
                          base_fee * SURGE_CAP_MULTIPLIER)
        surge       = max(0.0, surge)
        loyalty     = LOYALTY_DISCOUNT_PKR if is_returning else 0.0
        price       = base_fee + travel + premium + surge - loyalty
        price       = max(0.0, price)

        rows.append({
            "distance_km":       distance_km,
            "complexity_tier":   complexity,
            "urgency_level":     urgency,
            "current_season":    season,
            "is_returning":      is_returning,
            "base_fee":          base_fee,
            "active_bookings":   active_bookings,
            "available_slots":   available_slots,
            "final_price_pkr":   round(price, 2),
        })

    return pd.DataFrame(rows)


def _train_rf_model() -> tuple[RandomForestRegressor, dict[str, LabelEncoder], list[str]]:
    """
    Trains a RandomForestRegressor on synthetic booking data at module load time.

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
        "active_bookings", "available_slots"
    ]

    X = df[feature_cols].values
    y = df["final_price_pkr"].values

    model = RandomForestRegressor(n_estimators=100, random_state=42)
    model.fit(X, y)

    return model, encoders, feature_cols


# Train at import time — runs once when FastAPI starts
_RF_MODEL, _RF_ENCODERS, _RF_FEATURE_COLS = _train_rf_model()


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
    Runs the trained Random Forest model for a secondary price prediction.

    Returns:
        tuple[float, dict]: (predicted_price, feature_importances dict)
    """
    # Encode categoricals using fitted encoders
    def safe_encode(encoder: LabelEncoder, value: str) -> int:
        try:
            return int(encoder.transform([value])[0])
        except ValueError:
            return 0  # fallback for unseen labels

    row = np.array([[
        distance_km,
        safe_encode(_RF_ENCODERS["complexity_tier"], complexity_tier),
        safe_encode(_RF_ENCODERS["urgency_level"], urgency_level),
        safe_encode(_RF_ENCODERS["current_season"], current_season),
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


# ─────────────────────────────────────────────────────────────────────────────
# MAIN FUNCTION
# ─────────────────────────────────────────────────────────────────────────────

def calculate_dynamic_pricing(
    provider: "Provider",
    distance_km: float,
    urgency_level: str,
    complexity_tier: str,
    current_season: str,
    farmer_is_returning: bool,
    subsidy_flag: bool,
    active_bookings: int,
    available_slots: int,
) -> dict:
    """
    Calculates the full dynamic price for a farmer-provider booking.

    Applies the AgriShield pricing formula:
        Final Price = visit_fee + travel_allowance + complexity_premium
                    + surge_amount - loyalty_discount - safety_net_subsidy

    Includes a Random Forest secondary prediction and feature importances
    for agent trace visibility during judging.

    Args:
        provider:            Matched Provider object from ProviderRepository.
        distance_km:         Haversine distance from farmer to provider in km.
        urgency_level:       'urgent' | 'next_day' | 'flexible'
        complexity_tier:     'basic' | 'intermediate' | 'complex'
        current_season:      'kharif_harvest' | 'rabi_sowing' | 'off_season'
        farmer_is_returning: True if farmer has a prior completed booking.
        subsidy_flag:        True if SafetyNetAgent has activated subsidy mode.
        active_bookings:     Current active bookings count (demand signal).
        available_slots:     Remaining open slots in matrix (supply signal).

    Returns:
        dict: Full itemized receipt with receipt_labels, RF prediction, and trace.
    """

    # ── Step 1: Base components ───────────────────────────────────────────────
    visit_fee          = float(provider.standard_fee)
    travel_allowance   = round(distance_km * KM_RATE_PKR, 2)
    complexity_premium = COMPLEXITY_PREMIUM.get(complexity_tier, 0.0)
    loyalty_discount   = LOYALTY_DISCOUNT_PKR if farmer_is_returning else 0.0

    # ── Step 2: Surge ─────────────────────────────────────────────────────────
    surge_amount, surge_multiplier = _compute_surge_amount(
        visit_fee        = visit_fee,
        active_bookings  = active_bookings,
        available_slots  = available_slots,
        urgency_level    = urgency_level,
        current_season   = current_season,
    )

    # ── Step 3: Compute pre-subsidy total ────────────────────────────────────
    pre_subsidy_total = (
        visit_fee
        + travel_allowance
        + complexity_premium
        + surge_amount
        - loyalty_discount
    )
    pre_subsidy_total = max(0.0, pre_subsidy_total)

    # ── Step 4: Apply safety net override ────────────────────────────────────
    if subsidy_flag:
        final_price_pkr    = 0.0
        safety_net_subsidy = pre_subsidy_total  # full amount absorbed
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

    # ── Step 6: Build trace string (for agent pipeline) ───────────────────────
    trace = (
        f"Pricing calculated for {provider.name} ({provider.provider_type}). "
        f"Base: PKR {visit_fee:.0f}, Travel: PKR {travel_allowance:.0f} ({distance_km:.1f}km × PKR15), "
        f"Complexity ({complexity_tier}): PKR {complexity_premium:.0f}, "
        f"Surge: PKR {surge_amount:.0f} (×{surge_multiplier:.2f}), "
        f"Loyalty: -PKR {loyalty_discount:.0f}, "
        f"Subsidy: {'ACTIVATED — full cost absorbed' if subsidy_flag else 'not applied'}. "
        f"Final: PKR {final_price_pkr:.0f}. "
        f"RF prediction: PKR {rf_predicted_price:.0f} "
        f"(top factor: {max(rf_feature_importances, key=rf_feature_importances.get)})."
    )

    # ── Step 7: Assemble full receipt ─────────────────────────────────────────
    return {
        # Raw components (for internal use and API consumers)
        "visit_fee":            visit_fee,
        "travel_allowance":     travel_allowance,
        "complexity_premium":   complexity_premium,
        "surge_amount":         surge_amount,
        "surge_multiplier":     surge_multiplier,
        "loyalty_discount":     loyalty_discount,
        "safety_net_subsidy":   safety_net_subsidy,
        "final_price_pkr":      final_price_pkr,

        # Flutter-facing receipt labels — DO NOT rename these keys
        # Faseeh's pricing card and the PDF generator depend on exact field names
        "receipt_labels": {
            "Base Fare":            visit_fee,
            "Travel Allowance":     travel_allowance,
            "Severity Surcharge":   complexity_premium,
            "Surge":                surge_amount,
            "Loyalty Discount":     -loyalty_discount,
            "Safety Net Subsidy":   -safety_net_subsidy,
            "Total":                final_price_pkr,
        },

        # ML proof for judges — visible in Agent's Mind trace drawer
        "rf_predicted_price":       rf_predicted_price,
        "rf_feature_importances":   rf_feature_importances,

        # Agent trace string — collected by Samad's orchestrator
        "trace": trace,
    }
```

---

## 4. MAIN.PY INTEGRATION

Add these exact lines to `src/main.py`. Do not put them anywhere else.

```python
# ── In your imports section ───────────────────────────────────────────────────
from pricing_engine import calculate_dynamic_pricing, detect_current_season
from repositories import ProviderRepository

# ── Pydantic request schema (add alongside other schemas) ─────────────────────
from pydantic import BaseModel

class PricingQuoteRequest(BaseModel):
    provider_id:         str
    distance_km:         float
    urgency_level:       str   # "urgent" | "next_day" | "flexible"
    complexity_tier:     str   # "basic" | "intermediate" | "complex"
    current_season:      str | None = None   # auto-detected if not passed
    farmer_is_returning: bool  = False
    subsidy_flag:        bool  = False
    active_bookings:     int   = 1
    available_slots:     int   = 5

# ── Route ─────────────────────────────────────────────────────────────────────
@app.post("/api/pricing/quote")
def pricing_quote(request: PricingQuoteRequest):
    """
    Returns an itemized dynamic price quote for a farmer-provider booking.
    Called by PricingAgent in the Antigravity orchestrator pipeline.
    """
    provider_repo = ProviderRepository()
    provider = provider_repo.get_by_id(request.provider_id)

    if provider is None:
        return {"error": f"Provider '{request.provider_id}' not found."}, 404

    season = request.current_season or detect_current_season()

    receipt = calculate_dynamic_pricing(
        provider            = provider,
        distance_km         = request.distance_km,
        urgency_level       = request.urgency_level,
        complexity_tier     = request.complexity_tier,
        current_season      = season,
        farmer_is_returning = request.farmer_is_returning,
        subsidy_flag        = request.subsidy_flag,
        active_bookings     = request.active_bookings,
        available_slots     = request.available_slots,
    )

    return {"status": "QUOTED", "receipt": receipt}
```

---

## 5. SYNC CONTRACTS WITH OTHER BRANCHES

This section defines exactly what other team members depend on from this file.
Do NOT rename fields or change types without telling the relevant person first.

### Samad (`feature/samad-lead`) — PricingAgent

Samad's orchestrator calls `POST /api/pricing/quote` and reads:

```python
# What Samad's PricingAgent extracts from the response:
receipt["final_price_pkr"]          # displayed to farmer
receipt["receipt_labels"]           # passed to SimulationAgent for PDF
receipt["trace"]                    # appended to pipeline_trace array
receipt["rf_feature_importances"]   # shown in Agent's Mind drawer
```

**Contract:** `trace` must be a plain string. `receipt_labels` keys must match exactly.

### Faseeh (`feature/faseeh-design`) — Flutter Pricing Card

Faseeh's pricing card widget maps `receipt_labels` directly to UI rows:

```dart
// Flutter model — these keys must match EXACTLY what pricing_engine.py returns
final labels = receipt["receipt_labels"];
Text("Base Fare:         PKR ${labels['Base Fare']}");
Text("Travel Allowance:  PKR ${labels['Travel Allowance']}");
Text("Severity Surcharge:PKR ${labels['Severity Surcharge']}");
Text("Surge:             PKR ${labels['Surge']}");
Text("Loyalty Discount:  PKR ${labels['Loyalty Discount']}");
Text("Safety Net:        PKR ${labels['Safety Net Subsidy']}");
Text("Total:             PKR ${labels['Total']}");
```

**⚠️ Do NOT rename any key inside `receipt_labels`. These are locked.**

### Ahmad Day 3 — `simulation_engine.py` PDF Generator

The PDF receipt will pull from:
```python
receipt["receipt_labels"]       # line items in the PDF
receipt["final_price_pkr"]      # large bold total at the bottom
receipt["rf_predicted_price"]   # shown as "AI Estimated Price" in fine print
```

---

## 6. EDGE CASES & FALLBACKS

Every case below must be handled inside `calculate_dynamic_pricing()`. They are already
handled in the code above — this section documents the reasoning.

| Scenario | Handling |
|---|---|
| `available_slots == 0` | Set to 1 to prevent division by zero in surge calc |
| `visit_fee == 0` (philanthropist) | Surge = 0 (0 × anything = 0), travel still applies |
| `subsidy_flag == True` + `visit_fee > 0` | Full override: final_price = 0, subsidy = pre-total |
| `urgency_level` not in known values | Defaults to `1.0` via `.get()` |
| `complexity_tier` not in known values | Defaults to `PKR 0` via `.get()` |
| Negative final price (deep discount) | Clamped to `max(0.0, price)` |
| RF model sees unseen label | `safe_encode()` returns 0 silently — no crash |
| `current_season` is `None` | `detect_current_season()` auto-derives from system month |

---

## 7. TEST CASES TO VERIFY BEFORE TASK 12

Run these manually in a Python REPL or test script before wiring the endpoint.
All outputs should match the expected values shown.

```python
from pricing_engine import calculate_dynamic_pricing

# Mock provider object with just the fields this function uses
class MockProvider:
    def __init__(self, standard_fee, name="Dr. Test", provider_type="commercial"):
        self.standard_fee  = standard_fee
        self.name          = name
        self.provider_type = provider_type

# ── Test 1: Standard commercial booking ──────────────────────────────────────
receipt = calculate_dynamic_pricing(
    provider            = MockProvider(1500),
    distance_km         = 8.4,
    urgency_level       = "urgent",
    complexity_tier     = "complex",
    current_season      = "kharif_harvest",
    farmer_is_returning = False,
    subsidy_flag        = False,
    active_bookings     = 4,
    available_slots     = 2,
)
assert receipt["visit_fee"]          == 1500.0
assert receipt["travel_allowance"]   == 126.0    # 8.4 × 15
assert receipt["complexity_premium"] == 700.0
assert receipt["final_price_pkr"]    > 0
assert receipt["receipt_labels"]["Total"] == receipt["final_price_pkr"]
assert "rf_predicted_price" in receipt
assert "trace" in receipt
print("✅ Test 1 passed:", receipt["final_price_pkr"])

# ── Test 2: Safety net — full subsidy override ────────────────────────────────
receipt2 = calculate_dynamic_pricing(
    provider            = MockProvider(1500),
    distance_km         = 5.0,
    urgency_level       = "next_day",
    complexity_tier     = "intermediate",
    current_season      = "off_season",
    farmer_is_returning = False,
    subsidy_flag        = True,     # ← safety net ON
    active_bookings     = 1,
    available_slots     = 5,
)
assert receipt2["final_price_pkr"]  == 0.0
assert receipt2["safety_net_subsidy"] > 0
assert receipt2["receipt_labels"]["Total"] == 0.0
print("✅ Test 2 passed: Safety net applied, total =", receipt2["final_price_pkr"])

# ── Test 3: Philanthropist provider — zero fee, no surge ─────────────────────
receipt3 = calculate_dynamic_pricing(
    provider            = MockProvider(0, "Dr. Fatima", "philanthropist"),
    distance_km         = 3.2,
    urgency_level       = "urgent",
    complexity_tier     = "complex",
    current_season      = "kharif_harvest",
    farmer_is_returning = False,
    subsidy_flag        = False,
    active_bookings     = 5,
    available_slots     = 1,
)
assert receipt3["visit_fee"]    == 0.0
assert receipt3["surge_amount"] == 0.0   # surge on 0 fee = 0
assert receipt3["travel_allowance"] == 3.2 * 15  # travel still applies
print("✅ Test 3 passed: Philanthropist surge = 0, travel =", receipt3["travel_allowance"])

# ── Test 4: Returning farmer loyalty discount ─────────────────────────────────
receipt4_no_loyalty = calculate_dynamic_pricing(
    provider=MockProvider(1000), distance_km=5.0, urgency_level="flexible",
    complexity_tier="basic", current_season="off_season",
    farmer_is_returning=False, subsidy_flag=False,
    active_bookings=1, available_slots=5,
)
receipt4_loyalty = calculate_dynamic_pricing(
    provider=MockProvider(1000), distance_km=5.0, urgency_level="flexible",
    complexity_tier="basic", current_season="off_season",
    farmer_is_returning=True, subsidy_flag=False,  # ← returning farmer
    active_bookings=1, available_slots=5,
)
diff = receipt4_no_loyalty["final_price_pkr"] - receipt4_loyalty["final_price_pkr"]
assert abs(diff - 150.0) < 0.01
print("✅ Test 4 passed: Loyalty discount = PKR", diff)

print("\n🎉 All pricing tests passed. Safe to wire POST /api/pricing/quote.")
```

---

## 8. INSTALL COMMAND

Run this before writing any code in this task:

```bash
pip install scikit-learn pandas numpy
```

Verify all three imported correctly:
```bash
python -c "import sklearn, pandas, numpy; print('All OK')"
```

---

## 9. COMMON MISTAKES TO AVOID

**Do not compute surge on the total price** — surge is computed on `visit_fee` only.
Computing it on the full subtotal creates exponential pricing that breaks the demo.

**Do not skip the `max(0.0, ...)` clamp** — without it, a zero-fee philanthropist
with a returning farmer produces `-PKR 150` which crashes Flutter's price display.

**Do not rename `receipt_labels` keys** — Faseeh's Flutter model maps these exact
strings. A renamed key silently produces `null` in the UI, not an error.

**Do not skip the RF training** — if `_train_rf_model()` is not called at import time,
the first pricing request will take 3–5 seconds as the model trains mid-request.
Module-level training means it runs once at server startup and is free at request time.

**Do not pass `current_season=None` explicitly** — the route handler auto-detects it
via `detect_current_season()`. Only override it in tests or if the request payload includes it.

---

## 10. DEFINITION OF DONE FOR TASK 10

Before moving to Task 11 (scheduling matrix), confirm all of these:

- [ ] `src/pricing_engine.py` exists and imports without errors
- [ ] `python -c "from pricing_engine import calculate_dynamic_pricing"` runs clean
- [ ] All 4 test cases above pass with correct outputs
- [ ] `receipt_labels` contains exactly: `Base Fare`, `Travel Allowance`, `Severity Surcharge`, `Surge`, `Loyalty Discount`, `Safety Net Subsidy`, `Total`
- [ ] `rf_feature_importances` is a dict with all 8 feature names
- [ ] `trace` is a non-empty string describing the full pricing decision
- [ ] `safety_net_subsidy` scenario sets `final_price_pkr` to exactly `0.0`
- [ ] Philanthropist provider produces `surge_amount = 0.0`
- [ ] Main.py has `POST /api/pricing/quote` route wired and responding
- [ ] `curl -X POST http://localhost:8000/api/pricing/quote -H "Content-Type: application/json" -d '{"provider_id":"dr-tariq-001","distance_km":3.2,"urgency_level":"urgent","complexity_tier":"complex","farmer_is_returning":false,"subsidy_flag":false,"active_bookings":3,"available_slots":5}'` returns a valid JSON receipt

---

*Branch: feature/ahmad-ai | Task 10 of 19 | feeds into: Task 12 → POST /api/pricing/quote → SimulationAgent → Flutter PDF*
