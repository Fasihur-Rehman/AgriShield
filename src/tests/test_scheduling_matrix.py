"""
Tests for Task 11 — Availability Matrix & Scheduling Engine
AgriShield | feature/ahmad-ai branch

Run:
    pytest src/tests/test_scheduling_matrix.py -v

Uses in-memory SQLite mocking — no file I/O needed.
No server required.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

# ── Import path bootstrap ──────────────────────────────────────────────────────
_SRC = Path(__file__).parent.parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from scheduling_matrix import (
    NUM_DAYS,
    NUM_HOURS,
    _compute_buffer_slots,
    _provider_index_map,
    day_index_to_date,
    find_next_slot,
    get_available_slots,
    hour_index_to_display,
    initialize_matrix,
    lock_slot,
    restore_slot,
)


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

def make_providers(n: int = 3, all_available: bool = True) -> list[dict]:
    """Creates n mock providers with full or zero availability."""
    availability = [[bool(all_available)] * NUM_HOURS for _ in range(NUM_DAYS)]
    return [
        {
            "provider_id":        f"p{i}",
            "name":               f"Provider {i}",
            "city":               "multan",          # rural → road_factor 1.3
            "location":           {"latitude": 33.70, "longitude": 72.99},
            "availability_matrix": availability,
        }
        for i in range(n)
    ]


# ─────────────────────────────────────────────────────────────────────────────
# 1. Helper function tests
# ─────────────────────────────────────────────────────────────────────────────

class TestHelpers:

    def test_hour_display_6am(self):
        assert hour_index_to_display(0) == "06:00 AM"

    def test_hour_display_11am(self):
        assert hour_index_to_display(5) == "11:00 AM"

    def test_hour_display_noon(self):
        assert hour_index_to_display(6) == "12:00 PM"

    def test_hour_display_1pm(self):
        assert hour_index_to_display(7) == "01:00 PM"

    def test_hour_display_7pm(self):
        assert hour_index_to_display(13) == "07:00 PM"

    def test_hour_display_out_of_range_raises(self):
        with pytest.raises(ValueError):
            hour_index_to_display(14)

    def test_day_index_to_date_returns_string(self):
        result = day_index_to_date(0)
        assert isinstance(result, str)
        assert len(result) == 10   # YYYY-MM-DD

    def test_day_index_out_of_range_raises(self):
        with pytest.raises(ValueError):
            day_index_to_date(7)

    def test_buffer_slots_short_distance_is_minimal(self):
        """Very short trip (~3.8 km rural) → ceil(~8min/60) = 1 slot (minimum from ceil)."""
        slots = _compute_buffer_slots(33.68, 72.98, 33.72, 73.01, road_factor=1.3)
        assert slots == 1  # short trip still costs 1 slot — ceil always rounds up

    def test_buffer_slots_long_distance_positive(self):
        """~50 km rural ≈ 111 min → ≥ 1 buffer slot."""
        slots = _compute_buffer_slots(33.68, 72.98, 33.10, 72.30, road_factor=1.3)
        assert slots >= 1

    def test_buffer_slots_capped_at_max(self):
        """Even 500 km should not exceed MAX_BUFFER_SLOTS (3)."""
        slots = _compute_buffer_slots(33.68, 72.98, 25.00, 67.00, road_factor=1.3)
        assert slots <= 3


# ─────────────────────────────────────────────────────────────────────────────
# 2. Matrix initialisation tests
# ─────────────────────────────────────────────────────────────────────────────

class TestInitializeMatrix:

    def test_correct_shape(self):
        providers = make_providers(5)
        matrix = initialize_matrix(providers)
        assert matrix.shape == (5, NUM_DAYS, NUM_HOURS)

    def test_available_provider_all_true(self):
        providers = make_providers(1, all_available=True)
        matrix = initialize_matrix(providers)
        assert matrix[0].all(), "All slots should be True for fully available provider"

    def test_unavailable_provider_all_false(self):
        providers = make_providers(1, all_available=False)
        matrix = initialize_matrix(providers)
        assert not matrix[0].any(), "All slots should be False for unavailable provider"

    def test_missing_availability_matrix_uses_default(self):
        """Provider without availability_matrix must not crash; default opens some slots."""
        providers = [{
            "provider_id": "p0",
            "name": "Ghost",
            "city": "lahore",
            "location": {"latitude": 33.7, "longitude": 73.0},
        }]
        matrix = initialize_matrix(providers)
        assert matrix.shape == (1, NUM_DAYS, NUM_HOURS)
        assert matrix[0].any(), "Default should open at least some slots"

    def test_provider_index_map_populated(self):
        providers = make_providers(3)
        initialize_matrix(providers)
        from scheduling_matrix import _provider_index_map as pmap
        assert "p0" in pmap
        assert "p1" in pmap
        assert "p2" in pmap


# ─────────────────────────────────────────────────────────────────────────────
# 3. find_next_slot tests
# ─────────────────────────────────────────────────────────────────────────────

class TestFindNextSlot:

    @patch("scheduling_matrix.get_previous_booking", return_value=None)
    def test_finds_slot_when_available(self, _mock):
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)
        result = find_next_slot("p0", "next_day", 33.68, 72.98)
        assert result is not None
        day_idx, hour_idx, date_str, time_str = result
        assert 0 <= day_idx <= 6
        assert 0 <= hour_idx <= 13
        assert isinstance(date_str, str) and len(date_str) == 10
        assert "AM" in time_str or "PM" in time_str

    @patch("scheduling_matrix.get_previous_booking", return_value=None)
    def test_returns_none_when_all_blocked(self, _mock):
        providers = make_providers(1, all_available=False)
        initialize_matrix(providers)
        result = find_next_slot("p0", "next_day", 33.68, 72.98)
        assert result is None

    @patch("scheduling_matrix.get_previous_booking", return_value=None)
    def test_urgent_searches_today_first(self, _mock):
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)
        result = find_next_slot("p0", "urgent", 33.68, 72.98)
        assert result is not None
        assert result[0] == 0   # day_index = 0 = today

    @patch("scheduling_matrix.get_previous_booking", return_value=None)
    def test_flexible_skips_today(self, _mock):
        """Flexible urgency primary range starts at day 1 (tomorrow)."""
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)
        result = find_next_slot("p0", "flexible", 33.68, 72.98)
        assert result is not None
        assert result[0] >= 1   # not today

    @patch("scheduling_matrix.get_previous_booking", return_value=None)
    def test_unknown_provider_returns_none(self, _mock):
        providers = make_providers(1)
        initialize_matrix(providers)
        result = find_next_slot("nonexistent-xyz", "next_day", 33.68, 72.98)
        assert result is None


# ─────────────────────────────────────────────────────────────────────────────
# 4. lock_slot tests
# ─────────────────────────────────────────────────────────────────────────────

def _mock_conn_ctx():
    """Returns a mock context manager that simulates sqlite3.Connection."""
    mock_cursor = MagicMock()
    mock_conn = MagicMock()
    mock_conn.__enter__ = MagicMock(return_value=mock_cursor)
    mock_conn.__exit__ = MagicMock(return_value=False)
    return mock_conn


class TestLockSlot:

    @patch("scheduling_matrix.get_previous_booking", return_value=None)
    @patch("scheduling_matrix.get_connection")
    def test_lock_blocks_slot_in_matrix(self, mock_conn, _mock_prev):
        mock_conn.return_value = _mock_conn_ctx()
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)

        import scheduling_matrix as sm
        assert sm._matrix[0, 1, 5] == True    # free before lock

        lock_slot("p0", 1, 5, "farmer-001", 33.68, 72.98)

        assert sm._matrix[0, 1, 5] == False   # blocked after lock

    @patch("scheduling_matrix.get_previous_booking", return_value=None)
    @patch("scheduling_matrix.get_connection")
    def test_lock_returns_bk_prefixed_id(self, mock_conn, _mock_prev):
        mock_conn.return_value = _mock_conn_ctx()
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)

        bid = lock_slot("p0", 2, 3, "farmer-002", 33.68, 72.98)
        assert bid.startswith("BK-2026-")

    @patch("scheduling_matrix.get_previous_booking", return_value=None)
    @patch("scheduling_matrix.get_connection")
    def test_double_lock_raises_value_error(self, mock_conn, _mock_prev):
        mock_conn.return_value = _mock_conn_ctx()
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)

        lock_slot("p0", 1, 4, "farmer-001", 33.68, 72.98)
        with pytest.raises(ValueError, match="already booked"):
            lock_slot("p0", 1, 4, "farmer-002", 33.68, 72.98)


# ─────────────────────────────────────────────────────────────────────────────
# 5. restore_slot tests
# ─────────────────────────────────────────────────────────────────────────────

class TestRestoreSlot:

    @patch("scheduling_matrix.get_connection")
    def test_restore_frees_slot(self, mock_conn):
        mock_conn.return_value = _mock_conn_ctx()
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)

        import scheduling_matrix as sm
        sm._matrix[0, 2, 7] = False    # manually block
        assert sm._matrix[0, 2, 7] == False

        restore_slot("p0", 2, 7)

        assert sm._matrix[0, 2, 7] == True


# ─────────────────────────────────────────────────────────────────────────────
# 6. get_available_slots tests
# ─────────────────────────────────────────────────────────────────────────────

class TestGetAvailableSlots:

    def test_fully_available_returns_all_slots(self):
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)
        slots = get_available_slots("p0")
        assert len(slots) == NUM_DAYS * NUM_HOURS

    def test_fully_unavailable_returns_empty(self):
        providers = make_providers(1, all_available=False)
        initialize_matrix(providers)
        slots = get_available_slots("p0")
        assert slots == []

    def test_slot_has_required_keys(self):
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)
        slots = get_available_slots("p0")
        required = {"day_index", "date", "hour_index", "time"}
        assert required.issubset(slots[0].keys())

    def test_slots_sorted_ascending(self):
        providers = make_providers(1, all_available=True)
        initialize_matrix(providers)
        slots = get_available_slots("p0")
        pairs = [(s["day_index"], s["hour_index"]) for s in slots]
        assert pairs == sorted(pairs)
