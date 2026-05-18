"""
src/database.py
===============
SQLite persistence stub for AgriShield.
Created by Task 11 (scheduling_matrix.py) — expanded by Task 13 (POST /api/book).

Provides:
    get_connection() → sqlite3.Connection  (row_factory = sqlite3.Row)
    init_db()        → creates all tables  (safe to call multiple times)

The database file is created at the project root as ``agrishield.db``.
Call ``init_db()`` from the FastAPI startup event before any booking calls.
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Database path — project root (one level above src/)
# ---------------------------------------------------------------------------
_SRC_DIR = Path(__file__).parent
DB_PATH = _SRC_DIR.parent / "agrishield.db"


# ---------------------------------------------------------------------------
# Connection factory
# ---------------------------------------------------------------------------

def get_connection() -> sqlite3.Connection:
    """
    Returns a SQLite connection to the AgriShield database.

    Row factory is set to ``sqlite3.Row`` so callers can access columns by
    name (e.g., ``row["farmer_lat"]``) rather than by index.

    The connection is NOT thread-safe by default. Use ``check_same_thread=False``
    only if you know what you are doing (FastAPI workers share state safely
    because SQLite WAL mode handles concurrent reads).
    """
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


# ---------------------------------------------------------------------------
# Schema bootstrap
# ---------------------------------------------------------------------------

def init_db() -> None:
    """
    Creates all required tables and indices.
    Safe to call multiple times — uses ``IF NOT EXISTS`` guards.

    Tables created:
        bookings — core scheduling record (Task 11)
                   expanded with more fields by Task 13

    Indices created:
        idx_bookings_provider_day — speeds up get_previous_booking()
                                     which queries (provider_id, booking_day)
    """
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                booking_id      TEXT PRIMARY KEY,           -- "BK-2026-{uuid4[:8]}"
                provider_id     TEXT NOT NULL,
                farmer_id       TEXT NOT NULL,
                booking_day     INTEGER NOT NULL,           -- matrix day index (0-6)
                booking_hour    INTEGER NOT NULL,           -- matrix hour index (0-13)
                farmer_lat      REAL NOT NULL,              -- for travel buffer of NEXT booking
                farmer_lon      REAL NOT NULL,
                status          TEXT DEFAULT 'CONFIRMED',   -- CONFIRMED | CANCELLED | COMPLETED | NO_SHOW
                created_at      TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_bookings_provider_day
                ON bookings(provider_id, booking_day)
        """)
        conn.commit()

    logger.info("Init SQLite DB at %s: tables created.", DB_PATH)
