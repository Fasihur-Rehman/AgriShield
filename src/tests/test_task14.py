"""
Tests for Task 14 — En-Route GPS, Geo Fallback, Load Test Sanity
Run: pytest src/tests/test_task14.py -v
"""

import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from main import app

from geo_fallback  import GeoFallback
from routes.enroute import _compute_enroute_position, _format_eta


# ─── En-Route GPS Tests ───────────────────────────────────────────────────────

class TestEnrouteComputation:

    def test_progress_zero_at_start(self):
        """At t=0 (booking just created), provider should be at starting location."""
        from datetime import datetime, timezone
        now_iso = datetime.now(timezone.utc).isoformat()
        pos = _compute_enroute_position(
            provider_lat=33.71, provider_lon=72.99,
            farmer_lat=  33.68, farmer_lon=72.98,
            created_at=  now_iso,
        )
        # Progress should be near 0 (just started)
        assert pos["progress_pct"] < 5.0
        assert pos["status"] == "EN_ROUTE"

    def test_progress_100_when_time_exceeded(self):
        """If elapsed time > travel time, progress should be 100% and status ARRIVED."""
        # Set created_at to 5 hours ago — provider should have arrived
        from datetime import datetime, timezone, timedelta
        old_time = (datetime.now(timezone.utc) - timedelta(hours=5)).isoformat()
        pos = _compute_enroute_position(
            provider_lat=33.71, provider_lon=72.99,
            farmer_lat=  33.68, farmer_lon=72.98,
            created_at=  old_time,
        )
        assert pos["progress_pct"] == 100.0
        assert pos["status"] == "ARRIVED"
        assert pos["eta_seconds"] == 0

    def test_current_position_between_start_and_end(self):
        """Mid-journey position must be between provider and farmer coords."""
        from datetime import datetime, timezone, timedelta
        # 5 minutes ago — should be partway through for a 3km trip
        five_min_ago = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        pos = _compute_enroute_position(
            provider_lat=33.71, provider_lon=72.99,
            farmer_lat=  33.68, farmer_lon=72.98,
            created_at=  five_min_ago,
        )
        # lat must be between 33.68 and 33.71
        assert 33.68 <= pos["current_lat"] <= 33.71
        assert 72.98 <= pos["current_lon"] <= 72.99

    def test_eta_display_formats(self):
        assert _format_eta(0)    == "Arriving now"
        assert _format_eta(45)   == "45s away"
        assert _format_eta(90)   == "1 min away"
        assert _format_eta(3600) == "1h 0m away"
        assert _format_eta(3720) == "1h 2m away"

    def test_distance_km_non_negative(self):
        from datetime import datetime, timezone
        pos = _compute_enroute_position(
            33.71, 72.99, 33.68, 72.98,
            datetime.now(timezone.utc).isoformat()
        )
        assert pos["distance_km"] >= 0.0

    def test_enroute_endpoint_404_for_unknown_booking(self):
        client = TestClient(app)
        app.state.providers = []
        r = client.get("/api/enroute/nonexistent-booking-id")
        assert r.status_code == 404


# ─── Geo Fallback Tests ───────────────────────────────────────────────────────

class TestGeoFallback:

    @pytest.fixture
    def fallback(self, tmp_path):
        """Creates a GeoFallback instance with test data."""
        import json
        coords_file = tmp_path / "fallback_coords.json"
        coords_file.write_text(json.dumps({
            "districts": [
                {"name": "Islamabad", "province": "ICT",    "lat": 33.6844, "lon": 72.9892, "is_urban": True},
                {"name": "Multan",    "province": "Punjab", "lat": 30.1575, "lon": 71.5249, "is_urban": True},
                {"name": "Lahore",    "province": "Punjab", "lat": 31.5497, "lon": 74.3436, "is_urban": True},
            ]
        }))
        import geo_fallback as gfm
        original = gfm.FALLBACK_COORDS_PATH
        gfm.FALLBACK_COORDS_PATH = coords_file
        fb = GeoFallback()
        fb.load()
        yield fb
        gfm.FALLBACK_COORDS_PATH = original

    def test_valid_pakistan_coord_passes(self, fallback):
        lat, lon, is_fallback = fallback.resolve(33.6844, 72.9892)
        assert not is_fallback
        assert lat == 33.6844
        assert lon == 72.9892

    def test_zero_zero_triggers_fallback(self, fallback):
        lat, lon, is_fallback = fallback.resolve(0.0, 0.0)
        assert is_fallback

    def test_none_coordinates_trigger_fallback(self, fallback):
        lat, lon, is_fallback = fallback.resolve(None, None)
        assert is_fallback

    def test_out_of_pakistan_triggers_fallback(self, fallback):
        lat, lon, is_fallback = fallback.resolve(51.5, 0.0)   # London
        assert is_fallback

    def test_hint_resolves_to_named_district(self, fallback):
        lat, lon, is_fallback = fallback.resolve(None, None, hint="main Multan mein hun")
        assert is_fallback
        assert abs(lat - 30.1575) < 0.01
        assert abs(lon - 71.5249) < 0.01

    def test_nearest_district_returns_closest(self, fallback):
        # Near Islamabad coords — should return Islamabad
        nearest = fallback.nearest_district(33.70, 72.95)
        assert nearest["name"] == "Islamabad"

    def test_bounding_box_validation(self, fallback):
        assert fallback.is_valid_pakistan_coordinate(30.15, 71.52) is True
        assert fallback.is_valid_pakistan_coordinate(0.0,   0.0)   is False
        assert fallback.is_valid_pakistan_coordinate(51.5,  0.0)   is False
        assert fallback.is_valid_pakistan_coordinate(23.0,  60.5)  is True
        assert fallback.is_valid_pakistan_coordinate(22.9,  60.5)  is False  # below min lat

    def test_all_districts_returns_copy(self, fallback):
        districts = fallback.all_districts()
        assert len(districts) == 3
        districts.clear()
        # Original should be unaffected
        assert len(fallback.all_districts()) == 3
