"""
Tests for POST /api/webhooks/cancellation
"""

import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, AsyncMock
import sqlite3

from main import app
from database import get_connection, init_db
from scheduling_matrix import initialize_matrix

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_db():
    """Ensure a clean database with a test booking before each test."""
    init_db()
    with get_connection() as conn:
        conn.execute("DELETE FROM bookings")
        conn.execute(
            """
            INSERT INTO bookings (
                booking_id, provider_id, farmer_id, booking_day, booking_hour,
                farmer_lat, farmer_lon, status, raw_text, subsidy_flag, urgency
            ) VALUES (
                'BK-TEST-123', 'dr-tariq-001', 'farmer-001', 1, 5,
                33.6, 72.9, 'CONFIRMED', 'test issue', 'NONE', 'next_day'
            )
            """
        )
        conn.commit()
    
    # Initialize app.state.providers if not exists
    if not hasattr(app.state, "providers"):
        app.state.providers = [{
            "provider_id": "dr-tariq-001",
            "name": "Dr. Tariq Mahmood",
            "reliability_score": 1.0
        }]
    else:
        for p in app.state.providers:
            if p["provider_id"] == "dr-tariq-001":
                p["reliability_score"] = 1.0
                
    initialize_matrix(app.state.providers)
    
    yield
    
    with get_connection() as conn:
        conn.execute("DELETE FROM bookings")
        conn.commit()


@patch("routes.webhooks.auto_reschedule", new_callable=AsyncMock)
def test_cancellation_webhook_success(mock_reschedule):
    """Test successful cancellation, score penalty, and rescheduling."""
    mock_reschedule.return_value = ("BK-NEW-456", {"status": "SENT", "message_preview": "test sms"})
    
    response = client.post("/api/webhooks/cancellation", json={
        "booking_id": "BK-TEST-123",
        "reason": "Doctor unavailable"
    })
    
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "RESCHEDULED"
    assert data["new_booking_id"] == "BK-NEW-456"
    assert data["penalty_applied"] == -0.05
    assert data["farmer_sms_notification"]["status"] == "SENT"
    
    # Verify DB status changed to CANCELLED
    with get_connection() as conn:
        row = conn.execute("SELECT status FROM bookings WHERE booking_id = 'BK-TEST-123'").fetchone()
    assert row["status"] == "CANCELLED"
    
    # Verify reliability score dropped
    provider = next(p for p in app.state.providers if p["provider_id"] == "dr-tariq-001")
    assert provider["reliability_score"] == 0.95


def test_cancellation_webhook_not_found():
    """Test cancellation of a non-existent booking returns 404."""
    response = client.post("/api/webhooks/cancellation", json={
        "booking_id": "BK-INVALID",
        "reason": "Doctor unavailable"
    })
    assert response.status_code == 404


def test_cancellation_webhook_already_cancelled():
    """Test cancellation of an already cancelled booking returns 400."""
    with get_connection() as conn:
        conn.execute("UPDATE bookings SET status = 'CANCELLED' WHERE booking_id = 'BK-TEST-123'")
        conn.commit()

    response = client.post("/api/webhooks/cancellation", json={
        "booking_id": "BK-TEST-123",
        "reason": "Doctor unavailable"
    })
    assert response.status_code == 400
