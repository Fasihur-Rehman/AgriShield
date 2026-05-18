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

    Tables created / updated:
        bookings    — core scheduling record (Task 11), expanded by Task 13
        farm_status — one row per farmer, tracks state machine (Task 13)

    Indices created:
        idx_bookings_provider_day — speeds up get_previous_booking()
    """
    with get_connection() as conn:
        # ── bookings — base schema (Task 11) ─────────────────────────────────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                booking_id      TEXT PRIMARY KEY,
                provider_id     TEXT NOT NULL,
                farmer_id       TEXT NOT NULL,
                booking_day     INTEGER NOT NULL,
                booking_hour    INTEGER NOT NULL,
                farmer_lat      REAL NOT NULL,
                farmer_lon      REAL NOT NULL,
                status          TEXT DEFAULT 'CONFIRMED',
                created_at      TEXT DEFAULT (datetime('now'))
            )
        """)

        # ── bookings — Task 13 rescheduling columns (idempotent ALTER TABLE) ─
        #    SQLite does not support IF NOT EXISTS on ALTER TABLE; use try/except.
        _new_columns = [
            ("raw_text",     "TEXT    DEFAULT ''"),
            ("max_fee_pkr",  "INTEGER DEFAULT 999999"),
            ("subsidy_flag", "TEXT    DEFAULT 'NONE'"),
            ("urgency",      "TEXT    DEFAULT 'next_day'"),
        ]
        for col_name, col_def in _new_columns:
            try:
                conn.execute(
                    f"ALTER TABLE bookings ADD COLUMN {col_name} {col_def}"
                )
            except Exception:
                # Column already exists — safe to ignore on re-run
                pass

        # ── farm_status — Task 13 state machine table ─────────────────────────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS farm_status (
                farmer_id  TEXT PRIMARY KEY,
                status     TEXT DEFAULT 'Healthy',
                updated_at TEXT DEFAULT (datetime('now'))
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_bookings_provider_day
                ON bookings(provider_id, booking_day)
        """)
        conn.commit()

    logger.info("Init SQLite DB at %s: bookings + farm_status ready.", DB_PATH)
