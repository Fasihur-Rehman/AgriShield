"""
Tests for Task 13 — POST /api/book route and simulation engine
AgriShield | feature/ahmad-ai branch

Run: pytest src/tests/test_route_book.py -v

Patch targets use routes.book.* exclusively because book.py binds
simulation functions at import time (from simulation_engine import X).
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

# ── Import bootstrap ──────────────────────────────────────────────────────────
_SRC = Path(__file__).parent.parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from main import app  # noqa: E402


# ─────────────────────────────────────────────────────────────────────────────
# Shared mock data
# ─────────────────────────────────────────────────────────────────────────────

VALID_PROVIDER = {
    "provider_id":     "dr-tariq-001",
    "name":            "Dr. Tariq Mahmood",
    "standard_fee":    0,
    "provider_type":   "philanthropist",
    "location":        {"latitude": 33.71, "longitude": 72.99},
    "capacity":        5,
    "active_workload": 2,
    "city":            "islamabad",
}

VALID_BODY = {
    "provider_id":         "dr-tariq-001",
    "farmer_id":           "farmer-001",
    "farmer_lat":          33.6844,
    "farmer_lon":          72.9892,
    "day_index":           1,
    "hour_index":          5,
    "urgency":             "next_day",
    "complexity_tier":     "complex",
    "subsidy_flag":        "FULL_SUBSIDY",
    "disease_name":        "Wheat Yellow Rust",
    "contagion_flag":      True,
    "contagion_radius_km": 2.5,
}

_MOCK_BOOKING_ID = "BK-2026-TEST0001"
_MOCK_SMS   = {"action": "POST /api/sms/doctor",        "status": "SENT",
               "message_id": "mock-wa-t0001",            "timestamp": "2026-05-19T00:00:00Z",
               "recipient": "Dr. Tariq Mahmood"}
_MOCK_ALERT = {"action": "POST /api/alerts/community",  "status": "SENT",
               "alerts_sent": 5, "radius_km": 2.5,      "timestamp": "2026-05-19T00:00:01Z"}
_MOCK_FARM  = {"action": "PUT /api/farm/status",        "status": "SUCCESS",
               "before": "Healthy", "after": "Treatment Assigned",
               "timestamp": "2026-05-19T00:00:02Z"}
_MOCK_PDF   = {"action": "GENERATE /api/receipt/pdf",   "status": "SUCCESS",
               "pdf_base64": "AAABBBCCC==", "file_size_kb": 42.3,
               "timestamp": "2026-05-19T00:00:03Z"}


def _client() -> TestClient:
    """Fresh TestClient with providers pre-injected into app.state."""
    app.state.providers = [VALID_PROVIDER]
    return TestClient(app)


# All patch targets are routes.book.* because book.py uses
# "from simulation_engine import X" — those names live in routes.book namespace.
_PATCHES = {
    "routes.book.lock_slot":                       _MOCK_BOOKING_ID,
    "routes.book._get_farm_status":                "Healthy",
    "routes.book._store_booking_context":          None,
    "routes.book._count_active_requests":          1,
    "routes.book._count_available_providers":      10,
    "routes.book.simulate_sms_to_doctor":          _MOCK_SMS,
    "routes.book.simulate_community_alert":        _MOCK_ALERT,
    "routes.book.simulate_farm_state_transition":  _MOCK_FARM,
    "routes.book.generate_pdf_receipt":            _MOCK_PDF,
}

_PATCHES_NO_CONTAGION = {k: v for k, v in _PATCHES.items()
                         if k != "routes.book.simulate_community_alert"}


def _post(body=None):
    """POST /api/book with all helpers mocked. No real DB, sim calls, or watchdog."""
    with patch("routes.book.lock_slot",                      return_value=_MOCK_BOOKING_ID), \
         patch("routes.book._get_farm_status",               return_value="Healthy"), \
         patch("routes.book._store_booking_context",         return_value=None), \
         patch("routes.book._count_active_requests",         return_value=1), \
         patch("routes.book._count_available_providers",     return_value=10), \
         patch("routes.book.simulate_sms_to_doctor",         return_value=_MOCK_SMS), \
         patch("routes.book.simulate_community_alert",       return_value=_MOCK_ALERT), \
         patch("routes.book.simulate_farm_state_transition", return_value=_MOCK_FARM), \
         patch("routes.book.generate_pdf_receipt",           return_value=_MOCK_PDF), \
         patch("routes.book.no_show_watchdog",               new_callable=AsyncMock):
        return _client().post("/api/book", json=body or VALID_BODY)


def _post_no_contagion():
    """POST /api/book with contagion_flag=False — community_alert NOT called."""
    body = {**VALID_BODY, "contagion_flag": False}
    with patch("routes.book.lock_slot",                      return_value=_MOCK_BOOKING_ID), \
         patch("routes.book._get_farm_status",               return_value="Healthy"), \
         patch("routes.book._store_booking_context",         return_value=None), \
         patch("routes.book._count_active_requests",         return_value=1), \
         patch("routes.book._count_available_providers",     return_value=10), \
         patch("routes.book.simulate_sms_to_doctor",         return_value=_MOCK_SMS), \
         patch("routes.book.simulate_farm_state_transition", return_value=_MOCK_FARM), \
         patch("routes.book.generate_pdf_receipt",           return_value=_MOCK_PDF), \
         patch("routes.book.no_show_watchdog",               new_callable=AsyncMock):
        return _client().post("/api/book", json=body)


# ─────────────────────────────────────────────────────────────────────────────
# 1. HTTP Status Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestHTTPStatus:

    def test_valid_request_returns_200(self):
        assert _post().status_code == 200

    def test_missing_provider_id_returns_422(self):
        body = {k: v for k, v in VALID_BODY.items() if k != "provider_id"}
        assert _client().post("/api/book", json=body).status_code == 422

    def test_unknown_provider_returns_404(self):
        body = {**VALID_BODY, "provider_id": "nonexistent-xyz"}
        assert _client().post("/api/book", json=body).status_code == 404

    def test_double_booking_returns_409(self):
        with patch("routes.book._get_farm_status", return_value="Healthy"), \
             patch("routes.book.lock_slot",
                   side_effect=ValueError("Slot already booked: provider=dr-tariq-001")):
            r = _client().post("/api/book", json=VALID_BODY)
        assert r.status_code == 409

    def test_invalid_day_index_returns_422(self):
        """day_index must be 0-6; 9 exceeds le=6."""
        body = {**VALID_BODY, "day_index": 9}
        assert _client().post("/api/book", json=body).status_code == 422

    def test_invalid_complexity_tier_returns_422(self):
        """'extreme' is not in {basic, intermediate, complex}."""
        body = {**VALID_BODY, "complexity_tier": "extreme"}
        assert _client().post("/api/book", json=body).status_code == 422


# ─────────────────────────────────────────────────────────────────────────────
# 2. Response Schema Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestResponseSchema:

    def test_all_top_level_keys_present(self):
        """All 10 response keys required by Haseeb's BookingResponse.fromJson()."""
        data = _post().json()
        required = {
            "booking_id", "status", "provider_name", "booked_date",
            "booked_time", "price_breakdown", "execution_log",
            "state_transition", "pdf_receipt_b64", "trace",
        }
        assert required.issubset(data.keys())

    def test_execution_log_has_5_entries_when_contagion_true(self):
        """booking_record + sms + community_alert + farm_status + pdf = 5."""
        data = _post().json()
        assert len(data["execution_log"]) == 5

    def test_execution_log_has_4_entries_when_no_contagion(self):
        """booking_record + sms + farm_status + pdf = 4 (no alert dispatched)."""
        data = _post_no_contagion().json()
        assert len(data["execution_log"]) == 4

    def test_state_transition_before_healthy_after_treatment(self):
        st = _post().json()["state_transition"]
        assert st["before"]["farm_status"] == "Healthy"
        assert st["after"]["farm_status"]  == "Treatment Assigned"

    def test_trace_type_is_outcome_evaluation(self):
        """trace.type must be exactly 'OutcomeEvaluation' — Faseeh maps this string."""
        trace = _post().json()["trace"]
        assert trace["type"]  == "OutcomeEvaluation"
        assert trace["agent"] == "SimulationAgent"

    def test_full_subsidy_results_in_zero_price(self):
        """FULL_SUBSIDY + philanthropist base_fee=0 = PKR 0. Live judge demo scenario."""
        data = _post().json()
        assert data["price_breakdown"]["final_price_pkr"] == 0

    def test_booking_id_starts_with_bk_2026(self):
        data = _post().json()
        assert data["booking_id"].startswith("BK-2026-")

    def test_pdf_base64_is_non_empty_string(self):
        """pdf_receipt_b64 must be a non-empty string — Haseeb decodes and displays it."""
        data = _post().json()
        assert isinstance(data["pdf_receipt_b64"], str)
        assert len(data["pdf_receipt_b64"]) > 0
