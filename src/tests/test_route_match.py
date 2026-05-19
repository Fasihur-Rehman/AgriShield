"""
Tests for Task 12 — POST /api/match route
AgriShield | feature/ahmad-ai branch

Run: pytest src/tests/test_route_match.py -v

Uses FastAPI TestClient — no real HTTP connections made.
Mocks match_provider (async) and find_next_slot (sync) to isolate route logic.
All 18 tests must pass before marking Task 12 complete.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

# ── Import bootstrap ──────────────────────────────────────────────────────────
# Needed because pytest runs from project root; src/ must be on path
_SRC = Path(__file__).parent.parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from main import app  # noqa: E402  (after sys.path fixup)


# ─────────────────────────────────────────────────────────────────────────────
# Mock payloads — mirrors real Task 9 + Task 11 output exactly
# ─────────────────────────────────────────────────────────────────────────────

MOCK_MATCH_SUCCESS: dict = {
    "status":                 "SUCCESS",
    "matching_method":        "weighted_score",
    "search_radius_km":       15.0,
    "pool_size":              12,
    "top_providers": [
        {
            "rank":           1,
            "provider_id":    "dr-tariq-001",
            "name":           "Dr. Tariq Mahmood",
            "distance_km":    3.2,
            "fee_pkr":        0,
            "provider_type":  "philanthropist",
            "score":          0.91,
            "raw_score":      0.656,
            "score_breakdown": {
                "distance":          0.787,
                "rating":            0.926,
                "reliability":       0.950,
                "skill_match":       0.890,
                "cancellation_risk": 0.020,
                "workload_penalty":  0.400,
                "distance_km":       3.2,
            },
            "urdu_reasoning":     "ڈاکٹر طارق صاحب آپ کے قریب ہیں۔",
            "next_available_slot": None,  # route will fill this
            "next_available_date": None,
        }
    ],
    "text_confidence":        0.83,
    "normalized_farmer_text": "leaf yellow rust low_budget",
    "fallback_route":         None,
    "trace": {
        "agent":   "ProviderMatchAgent",
        "module":  "WeightedMatchingEngine",
        "type":    "ActionExecution",
        "content": "Evaluated 12 providers. Top match: Dr. Tariq Mahmood.",
        "metadata": {
            "status":           "SUCCESS",
            "matching_method":  "weighted_score",
            "pool_size":        12,
            "search_radius_km": 15.0,
            "top_provider":     "Dr. Tariq Mahmood",
            "top_score":        0.91,
            "text_confidence":  0.83,
        },
    },
}

MOCK_MATCH_FALLBACK: dict = {
    "status":                 "FALLBACK",
    "matching_method":        "none",
    "search_radius_km":       50.0,
    "pool_size":              0,
    "top_providers":          [],
    "text_confidence":        0.80,
    "normalized_farmer_text": "wheat disease",
    "fallback_route":         "remote_agronomist_core",
    "trace": {
        "agent":   "ProviderMatchAgent",
        "type":    "Decision",
        "content": "No providers found within 50km.",
    },
}

# find_next_slot return: (day_idx, hour_idx, date_str, time_str)
MOCK_SLOT = (1, 5, "2026-05-19", "11:00 AM")

# Minimal valid request body — used repeatedly
_VALID_BODY = {
    "farmer_lat": 33.6844,
    "farmer_lon": 72.9892,
    "raw_text":   "peela powder gandum ke paton pe",
}


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _inject_providers():
    """Inject minimal app.state.providers so every test passes the readiness guard."""
    app.state.providers = [{"provider_id": "dr-tariq-001"}]
    yield
    # Cleanup: ensure any test that deleted providers is safe for the next test
    if not hasattr(app.state, "providers"):
        app.state.providers = [{"provider_id": "dr-tariq-001"}]


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


# ─────────────────────────────────────────────────────────────────────────────
# 1. HTTP Status Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestHTTPStatus:

    @patch("routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_valid_request_returns_200(self, _slot, _match, client):
        response = client.post("/api/match", json=_VALID_BODY)
        assert response.status_code == 200

    def test_missing_required_fields_returns_422(self, client):
        """Missing farmer_lon and raw_text — both required."""
        response = client.post("/api/match", json={"farmer_lat": 33.68})
        assert response.status_code == 422

    def test_empty_raw_text_returns_422(self, client):
        """Whitespace-only raw_text must fail the custom validator."""
        response = client.post("/api/match", json={
            "farmer_lat": 33.68, "farmer_lon": 72.98, "raw_text": "   "
        })
        assert response.status_code == 422

    def test_invalid_urgency_returns_422(self, client):
        """Unknown urgency value 'ASAP' must fail the urgency_valid validator."""
        response = client.post("/api/match", json={
            **_VALID_BODY, "urgency": "ASAP"
        })
        assert response.status_code == 422

    def test_negative_fee_returns_422(self, client):
        """max_fee_pkr must be >= 0; negative values fail ge=0 constraint."""
        response = client.post("/api/match", json={
            **_VALID_BODY, "max_fee_pkr": -100
        })
        assert response.status_code == 422

    def test_invalid_lat_returns_422(self, client):
        """farmer_lat outside [-90, 90] must fail the ge/le constraint."""
        response = client.post("/api/match", json={
            "farmer_lat": 999.0, "farmer_lon": 72.98, "raw_text": "wheat issue"
        })
        assert response.status_code == 422

    @patch("routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_FALLBACK)
    @patch("routes.match.find_next_slot", return_value=None)
    def test_fallback_returns_200_not_404(self, _slot, _match, client):
        """No providers found → HTTP 200, status=FALLBACK. Never 404 or 500."""
        response = client.post("/api/match", json=_VALID_BODY)
        assert response.status_code == 200
        assert response.json()["status"] == "FALLBACK"

    def test_server_not_ready_returns_500(self, client):
        """If app.state.providers is absent, route must return 500."""
        del app.state.providers
        response = client.post("/api/match", json=_VALID_BODY)
        assert response.status_code == 500
        # Restore for subsequent tests (autouse fixture handles it, but be explicit)
        app.state.providers = [{"provider_id": "dr-tariq-001"}]


# ─────────────────────────────────────────────────────────────────────────────
# 2. Response Schema Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestResponseSchema:

    @patch("routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_top_level_keys_present(self, _slot, _match, client):
        """All 9 top-level fields required by Haseeb's Dart model must be present."""
        data = client.post("/api/match", json=_VALID_BODY).json()
        required = {
            "status", "matching_method", "search_radius_km",
            "pool_size", "top_providers", "text_confidence",
            "normalized_farmer_text", "fallback_route", "trace",
        }
        assert required.issubset(data.keys())

    @patch("routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_provider_has_all_required_fields(self, _slot, _match, client):
        """Each provider object must have all 12 fields — frozen schema contract."""
        provider = client.post("/api/match", json=_VALID_BODY).json()["top_providers"][0]
        required = {
            "rank", "provider_id", "name", "distance_km", "fee_pkr",
            "provider_type", "score", "raw_score", "score_breakdown",
            "urdu_reasoning", "next_available_slot", "next_available_date",
        }
        assert required.issubset(provider.keys())

    @patch("routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_fee_pkr_is_integer(self, _slot, _match, client):
        """fee_pkr must be int — Dart parser crashes on float (0.0 != 0 type check)."""
        fee = client.post("/api/match", json=_VALID_BODY).json()["top_providers"][0]["fee_pkr"]
        assert isinstance(fee, int), f"fee_pkr must be int, got {type(fee).__name__}"

    @patch("routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_next_available_slot_populated(self, _slot, _match, client):
        """When find_next_slot returns a tuple, slot and date must appear in response."""
        provider = client.post("/api/match", json=_VALID_BODY).json()["top_providers"][0]
        assert provider["next_available_slot"] == "11:00 AM"
        assert provider["next_available_date"] == "2026-05-19"

    @patch("routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("routes.match.find_next_slot", return_value=None)
    def test_next_available_slot_null_when_none(self, _slot, _match, client):
        """When find_next_slot returns None, fields must be null — not crash."""
        provider = client.post("/api/match", json=_VALID_BODY).json()["top_providers"][0]
        assert provider["next_available_slot"] is None
        assert provider["next_available_date"] is None

    @patch("routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_trace_has_correct_type(self, _slot, _match, client):
        """trace.type must be 'ActionExecution' — Faseeh's drawer maps this string."""
        trace = client.post("/api/match", json=_VALID_BODY).json()["trace"]
        assert trace["type"] == "ActionExecution"
        assert trace["agent"] == "ProviderMatchAgent"

    @patch("routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_zero_fee_sets_full_subsidy(self, _slot, mock_match, client):
        """max_fee_pkr=0 must produce subsidy_flag=FULL_SUBSIDY in search_constraints."""
        client.post("/api/match", json={**_VALID_BODY, "max_fee_pkr": 0})
        call_kwargs = mock_match.call_args.kwargs
        assert call_kwargs["search_constraints"]["subsidy_flag"] == "FULL_SUBSIDY"

    @patch("routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_score_breakdown_has_all_keys(self, _slot, _match, client):
        """All 7 score_breakdown fields required by Faseeh's ScoreBreakdown widget."""
        breakdown = client.post("/api/match", json=_VALID_BODY).json()[
            "top_providers"][0]["score_breakdown"]
        required = {
            "distance", "rating", "reliability", "skill_match",
            "cancellation_risk", "workload_penalty", "distance_km",
        }
        assert required.issubset(breakdown.keys())


# ─────────────────────────────────────────────────────────────────────────────
# 3. Defaults Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestDefaults:

    @patch("routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_default_urgency_is_next_day(self, mock_slot, _match, client):
        """When urgency not specified, find_next_slot must be called with 'next_day'."""
        client.post("/api/match", json=_VALID_BODY)
        call_args = mock_slot.call_args
        # Support both positional and keyword call styles
        urgency_passed = (
            call_args.kwargs.get("urgency")
            or (call_args.args[1] if len(call_args.args) > 1 else None)
        )
        assert urgency_passed == "next_day"

    @patch("routes.match.match_provider", new_callable=AsyncMock,
           return_value=MOCK_MATCH_SUCCESS)
    @patch("routes.match.find_next_slot", return_value=MOCK_SLOT)
    def test_default_top_n_is_3(self, _slot, mock_match, client):
        """When top_n not specified, match_provider must be called with top_n=3."""
        client.post("/api/match", json=_VALID_BODY)
        call_kwargs = mock_match.call_args.kwargs
        assert call_kwargs["top_n"] == 3
