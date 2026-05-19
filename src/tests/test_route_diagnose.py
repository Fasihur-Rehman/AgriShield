"""
Tests for Task 17 — POST /api/agent/diagnose
"""

import sys
from pathlib import Path
from unittest.mock import patch, AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

_SRC = Path(__file__).parent.parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from main import app
from database import init_db
from scheduling_matrix import initialize_matrix

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup():
    init_db()
    if not hasattr(app.state, "providers"):
        app.state.providers = [{"provider_id": "dr-tariq-001", "name": "Dr. Tariq Mahmood",
            "reliability_score": 1.0, "standard_fee": 0, "provider_type": "philanthropist"}]
    if not hasattr(app.state, "kb_repo"):
        from repositories import KnowledgeBaseRepository
        app.state.kb_repo = KnowledgeBaseRepository(Path(__file__).parent.parent.parent / "data" / "knowledge_base.json")
    if not hasattr(app.state, "roman_urdu_dict"):
        import json
        p = Path(__file__).parent.parent.parent / "data" / "roman_urdu_dict.json"
        app.state.roman_urdu_dict = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    initialize_matrix(app.state.providers)
    yield


def _post(body):
    """Post to /api/agent/diagnose with matching+scheduling+simulation mocked."""
    mock_match = AsyncMock()
    mock_match.return_value = {
        "status": "SUCCESS", "pool_size": 5,
        "top_providers": [{"rank": 1, "provider_id": "dr-tariq-001", "name": "Dr. Tariq",
            "distance_km": 3.2, "fee_pkr": 0, "provider_type": "philanthropist",
            "score": 0.91, "raw_score": 0.65, "score_breakdown": {"distance_km": 3.2},
            "urdu_reasoning": "ٹیسٹ"}],
    }
    with patch("matching_engine.match_provider", mock_match), \
         patch("scheduling_matrix.find_next_slot", return_value=(1, 5, "2026-05-20", "11:00 AM")), \
         patch("scheduling_matrix.lock_slot", return_value="BK-2026-TEST0001"), \
         patch("simulation_engine.simulate_sms_to_doctor", return_value={"action": "sms", "status": "SENT"}), \
         patch("simulation_engine.simulate_community_alert", return_value={"action": "alert", "status": "SENT"}), \
         patch("simulation_engine.simulate_farm_state_transition", return_value={"action": "farm", "status": "SUCCESS", "before": "Healthy", "after": "Treatment Assigned"}), \
         patch("simulation_engine.generate_pdf_receipt", return_value={"action": "pdf", "status": "SUCCESS"}):
        return client.post("/api/agent/diagnose", json=body)


def test_full_pipeline_success():
    resp = _post({
        "voice_transcript": "paton pe peela powder agaya hai koi sasta doctor batain",
        "farmer_location": {"latitude": 33.6844, "longitude": 72.9892},
        "farmer_budget_pkr": 0,
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] in ("SUCCESS", "FALLBACK")
    assert "trace_id" in data


def test_response_has_all_keys():
    resp = _post({
        "voice_transcript": "kapas ke patay murjha rahe hain",
        "farmer_location": {"latitude": 33.72, "longitude": 72.96},
        "farmer_budget_pkr": 1500,
    })
    data = resp.json()
    required = ["trace_id", "workplan", "pipeline_trace", "diagnosis",
                 "matched_provider", "booking", "price_breakdown", "state_transition"]
    for key in required:
        assert key in data, f"Missing key: {key}"


def test_fallback_on_empty_input():
    resp = _post({
        "voice_transcript": "",
        "farmer_location": {"latitude": 33.6844, "longitude": 72.9892},
        "farmer_budget_pkr": 0,
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] in ("SUCCESS", "FALLBACK")


def test_pipeline_trace_has_entries():
    resp = _post({
        "voice_transcript": "gandum pe zang lag gaya hai",
        "farmer_location": {"latitude": 33.6844, "longitude": 72.9892},
        "farmer_budget_pkr": 500,
    })
    data = resp.json()
    assert len(data["pipeline_trace"]) >= 3


def test_workplan_generated():
    resp = _post({
        "voice_transcript": "test",
        "farmer_location": {"latitude": 33.6844, "longitude": 72.9892},
        "farmer_budget_pkr": 0,
    })
    data = resp.json()
    assert data["workplan"] is not None
    assert "tasks" in data["workplan"]
    assert len(data["workplan"]["tasks"]) >= 7
