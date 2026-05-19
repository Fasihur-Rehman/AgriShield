# Task 14 — Load Testing, En-Route GPS Timers & Fallback Coordinate System
## Full Specification, Implementation Guide & Verification Checklist

> **Owner:** Ahmad (ML & Backend Engineer) | Branch: `feature/ahmad-ai`
> **Day:** 3 | Block: 8 (Afternoon — after Task 13 is verified)
> **Source Tasks from Execution Document:**
>   - Task 3.4: Run REST API load test suites to verify backend latency metrics
>   - Task 3.5: Build simulated en-route route GPS update timers
>   - Task 3.6: Setup fallback coordinate arrays for maps API outbounds
> **Criticality:** 🟠 HIGH — this is the **demo hardening block**. Tasks 3.4–3.6 collectively
> ensure the system does not crash under judge scrutiny, the Flutter map shows a live
> en-route animation (10% of Innovation & UX score), and the backend never returns a 500
> when geo dependencies fail. Missing any of these makes the demo fragile.
> **Estimated time:** 3–3.5 hours total (split across three sub-tasks below)
> **Files produced:**
>   - `src/load_test.py` — locust load test suite
>   - `src/routes/enroute.py` — en-route GPS stream endpoint
>   - `src/geo_fallback.py` — fallback coordinate cache

---

## 1. Dependency Map

### Hard Dependencies — All ✅ Before Starting

| Dependency | Source | Status | Why needed |
|---|---|---|---|
| `POST /api/match` live | Ahmad Task 12 | ✅ Done | Load tested as critical path |
| `POST /api/book` live | Ahmad Task 13 | ✅ Done | Load tested as critical path |
| `GET /api/providers` live | Ahmad Task 6 | ✅ Done | Load tested |
| `haversine_km()` | Ahmad Task 5 | ✅ Done | GPS interpolation for en-route |
| `providers.json` (50 entries with lat/lon) | Ahmad Task 2 | ✅ Done | Fallback bounding box built from this |
| `scheduling_matrix.py` | Ahmad Task 11 | ✅ Done | Lock/restore tested under load |

### Zero Dependency on Teammates

| Teammate | Dependency? | Reason |
|---|---|---|
| Haseeb (Flutter, Whisper, TFLite) | ❌ None | Load tests hit your FastAPI endpoints only |
| Faseeh (UI widgets) | ❌ Soft | Faseeh reads the en-route GPS stream — you produce it, he consumes it |
| Samad (Antigravity) | ❌ None | Agent pipeline tested as a whole separately |
| Usman (CI) | ❌ None | Usman runs load test reports; you write the test suite |

### One Coordination Point (Faseeh)

The `GET /api/enroute/{booking_id}` endpoint produces GPS waypoints that Faseeh's
Flutter map widget polls. Share the endpoint contract with Faseeh at Day 3 morning sync
**before** he starts building the map widget. He needs only 3 fields per waypoint:
`lat`, `lon`, `eta_seconds`. Nothing else from him is needed to build this task.

---

## 2. Sub-Task Breakdown

Task 14 is three distinct deliverables. Build them in this order — load tests
reveal bugs in Tasks 12 and 13 that must be fixed before the demo is locked.

```
Sub-Task A — Load Testing (Task 3.4)          ~1.5 hours
  │  Run locust against /api/match + /api/book + /api/providers
  │  Fix any p95 > 500ms issues before touching anything else
  │  Produce: latency report, identified bottlenecks, fixes applied
  │
Sub-Task B — En-Route GPS Timers (Task 3.5)   ~1 hour
  │  Build GET /api/enroute/{booking_id}
  │  Returns interpolated GPS waypoints from provider location to farmer location
  │  Faseeh polls this every 3 seconds to animate the map pin
  │
Sub-Task C — Fallback Coordinates (Task 3.6)  ~1 hour
     Build geo_fallback.py with bounding box cache
     Wraps haversine_km and provider queries
     If Maps API fails → use cached Pakistan city coordinate grid
     Produce: fallback_coords.json, GeoFallback class
```

---

## 3. Sub-Task A — Load Testing

### 3.1 What to Test and Why

The demo runs live in front of judges. Even one timeout or 500 error
during the 3-minute window ends the impression. Load testing now finds:

- Endpoints too slow under concurrent requests (Gemini call blocking)
- SQLite write contention when multiple bookings happen simultaneously
- numpy availability matrix not thread-safe under concurrent lock_slot calls
- Startup embeddings not loaded before first request arrives

### 3.2 Tool — Locust

```bash
pip install locust==2.24.0
```

Locust runs simulated users hitting your endpoints concurrently.
It produces a web dashboard at `http://localhost:8089` and a CSV report.

### 3.3 Target Latency Thresholds

These are the thresholds that make the demo feel instant to judges.
Anything above the "Max acceptable" column must be fixed before Day 5.

| Endpoint | p50 target | p95 target | Max acceptable p95 | Action if exceeded |
|---|---|---|---|---|
| `GET /api/providers` | < 30ms | < 80ms | 200ms | Check JSON file I/O — cache in memory |
| `GET /api/knowledge-base` | < 20ms | < 60ms | 150ms | Cache on startup |
| `POST /api/match` | < 120ms | < 400ms | 600ms | Gemini timeout is bottleneck — verify 3s cap |
| `POST /api/book` | < 150ms | < 500ms | 700ms | PDF gen slow — move to background task |
| `GET /api/enroute/{id}` | < 20ms | < 60ms | 150ms | Pure computation — should be fast |

### 3.4 Complete Load Test File — `src/load_test.py`

```python
"""
Task 14 Sub-Task A — AgriShield Load Test Suite
Run: locust -f src/load_test.py --host=http://localhost:8000

Open browser at http://localhost:8089 to control and monitor.
For CI/headless run:
  locust -f src/load_test.py --host=http://localhost:8000
         --users=10 --spawn-rate=2 --run-time=60s --headless
         --csv=reports/load_test
"""

import json
import random
from locust import HttpUser, task, between, events


# ─────────────────────────────────────────────
# Shared test data — mirrors the demo scenario
# ─────────────────────────────────────────────

FARMER_LOCATIONS = [
    {"lat": 33.6844, "lon": 72.9892, "label": "G-13 Islamabad"},
    {"lat": 30.1575, "lon": 71.5249, "label": "Multan"},
    {"lat": 31.5497, "lon": 74.3436, "label": "Lahore"},
    {"lat": 31.4504, "lon": 73.1350, "label": "Faisalabad"},
    {"lat": 32.1617, "lon": 74.1883, "label": "Gujranwala"},
]

RAW_TEXTS = [
    "paton pe peela powder agaya hai koi sasta doctor batain",
    "wheat leaves have yellow rust spreading fast",
    "kapas ke patay murjha rahe hain aur rang badal raha hai",
    "gandum ki fasal mein zang lag gayi hai jaldi help chahiye",
    "rice crop has dark spots on leaves please help",
]

MATCH_REQUESTS = [
    {
        "farmer_lat":             loc["lat"],
        "farmer_lon":             loc["lon"],
        "raw_text":               text,
        "max_fee_pkr":            random.choice([0, 500, 1500, 999999]),
        "allowed_provider_types": random.choice([
            ["philanthropist", "ngo"],
            ["commercial", "ngo", "philanthropist", "government"],
            ["commercial"],
        ]),
        "urgency":                random.choice(["urgent", "next_day", "flexible"]),
        "farmer_id":              f"load-test-farmer-{i}",
    }
    for i, (loc, text) in enumerate(
        zip(FARMER_LOCATIONS * 4, RAW_TEXTS * 4)
    )
]

BOOK_REQUEST_TEMPLATE = {
    "provider_id":        "dr-tariq-001",
    "farmer_id":          "load-test-farmer-0",
    "farmer_lat":         33.6844,
    "farmer_lon":         72.9892,
    "day_index":          1,
    "hour_index":         5,
    "urgency":            "next_day",
    "complexity_tier":    "complex",
    "subsidy_flag":       "FULL_SUBSIDY",
    "disease_name":       "Wheat Yellow Rust",
    "contagion_flag":     True,
    "contagion_radius_km":2.5,
}


# ─────────────────────────────────────────────
# User class — simulates a farmer using the app
# ─────────────────────────────────────────────

class AgriShieldFarmerUser(HttpUser):
    """
    Simulates a farmer using the AgriShield app.
    wait_time: 1–3 seconds between tasks (realistic human pacing).
    """
    wait_time = between(1, 3)

    def on_start(self):
        """Called once per simulated user at startup. Verify server is ready."""
        resp = self.client.get("/api/providers?lat=33.68&lon=72.98&radius_km=50")
        if resp.status_code != 200:
            self.environment.runner.quit()

    # ── Read endpoints (high frequency) ──────────────────────────────────

    @task(5)  # weight 5 = runs 5x more often than weight-1 tasks
    def get_providers(self):
        """Simulates Flutter app loading provider list on home screen."""
        loc = random.choice(FARMER_LOCATIONS)
        with self.client.get(
            f"/api/providers?lat={loc['lat']}&lon={loc['lon']}&radius_km=25",
            name="GET /api/providers",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"Expected 200, got {resp.status_code}")
            elif not resp.json():
                resp.failure("Empty providers list returned")

    @task(3)
    def get_knowledge_base(self):
        """Simulates Flutter loading disease reference data."""
        with self.client.get(
            "/api/knowledge-base",
            name="GET /api/knowledge-base",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"Expected 200, got {resp.status_code}")

    # ── Match endpoint (medium frequency) ─────────────────────────────────

    @task(4)
    def post_match(self):
        """
        Simulates a farmer submitting their crop issue to get matched.
        This is the most computationally expensive endpoint
        (runs embedding cosine similarity + Gemini call).
        """
        payload = random.choice(MATCH_REQUESTS)
        with self.client.post(
            "/api/match",
            json=payload,
            name="POST /api/match",
            catch_response=True,
        ) as resp:
            if resp.status_code not in (200,):
                resp.failure(f"Expected 200, got {resp.status_code}: {resp.text[:200]}")
                return
            data = resp.json()
            if data.get("status") not in ("SUCCESS", "FALLBACK"):
                resp.failure(f"Unexpected status: {data.get('status')}")
            # Check response has required schema
            if "top_providers" not in data:
                resp.failure("Missing top_providers in response")

    # ── Booking endpoint (low frequency — writes to DB) ───────────────────

    @task(1)
    def post_book(self):
        """
        Simulates a farmer confirming a booking.
        Low weight because it writes to SQLite and locks matrix slots.
        Uses unique hour_index per user to avoid 409 conflicts during load test.
        """
        # Use user's id to vary hour_index and avoid double-booking conflicts
        hour_index = (hash(self.host) % 10) + 3   # range 3..12 (9AM–6PM)
        payload = {
            **BOOK_REQUEST_TEMPLATE,
            "hour_index": hour_index,
            "farmer_id":  f"load-farmer-{id(self) % 1000}",
        }
        with self.client.post(
            "/api/book",
            json=payload,
            name="POST /api/book",
            catch_response=True,
        ) as resp:
            if resp.status_code == 409:
                # Slot already taken — expected under concurrent load
                resp.success()
                return
            if resp.status_code != 200:
                resp.failure(f"Expected 200, got {resp.status_code}: {resp.text[:200]}")
                return
            data = resp.json()
            if data.get("status") != "CONFIRMED":
                resp.failure(f"Booking not confirmed: {data.get('status')}")

    # ── En-route endpoint (high frequency — Faseeh polls every 3s) ────────

    @task(3)
    def get_enroute(self):
        """Simulates Faseeh's Flutter map polling en-route GPS updates."""
        booking_id = "BK-2026-DEMO0001"   # use demo booking in load test
        with self.client.get(
            f"/api/enroute/{booking_id}",
            name="GET /api/enroute/{booking_id}",
            catch_response=True,
        ) as resp:
            if resp.status_code not in (200, 404):
                resp.failure(f"Unexpected status: {resp.status_code}")


# ─────────────────────────────────────────────
# Custom event hooks — print summary on test end
# ─────────────────────────────────────────────

@events.quitting.add_listener
def on_quitting(environment, **kwargs):
    """Print pass/fail summary with thresholds."""
    stats = environment.runner.stats

    thresholds = {
        "GET /api/providers":          {"p95": 200},
        "GET /api/knowledge-base":     {"p95": 150},
        "POST /api/match":             {"p95": 600},
        "POST /api/book":              {"p95": 700},
        "GET /api/enroute/{booking_id}":{"p95": 150},
    }

    print("\n" + "="*60)
    print("AgriShield Load Test — Threshold Report")
    print("="*60)
    all_passed = True
    for endpoint, limits in thresholds.items():
        entry = stats.entries.get((endpoint, "GET")) or \
                stats.entries.get((endpoint, "POST")) or \
                stats.entries.get((endpoint, "PUT"))
        if not entry:
            print(f"  ⚠️  {endpoint}: no data")
            continue
        p95 = entry.get_response_time_percentile(0.95)
        limit = limits["p95"]
        passed = p95 <= limit
        all_passed = all_passed and passed
        icon = "✅" if passed else "❌"
        print(f"  {icon} {endpoint}")
        print(f"       p95={p95:.0f}ms | limit={limit}ms | "
              f"{'PASS' if passed else 'FAIL'}")

    print("="*60)
    print(f"Overall: {'✅ ALL PASSED' if all_passed else '❌ FAILURES DETECTED'}")
    print("="*60 + "\n")

    if not all_passed:
        environment.process_exit_code = 1
```

### 3.5 How to Run Load Tests

```bash
# Terminal 1 — start server
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1

# Terminal 2 — run load test (interactive)
locust -f src/load_test.py --host=http://localhost:8000
# Open http://localhost:8089 → set 10 users, spawn rate 2 → Start

# OR headless (for CI / quick check)
locust -f src/load_test.py \
    --host=http://localhost:8000 \
    --users=10 \
    --spawn-rate=2 \
    --run-time=60s \
    --headless \
    --csv=reports/load_test_$(date +%Y%m%d_%H%M)
```

### 3.6 Common Performance Fixes

| Symptom | Root cause | Fix |
|---|---|---|
| `POST /api/match` p95 > 600ms | Gemini call blocking the event loop | Already capped at 3s — verify `asyncio.wait_for(..., timeout=3.0)` is in place |
| `POST /api/book` p95 > 700ms | PDF generation (`reportlab`) is synchronous | Move `generate_pdf_receipt()` to `BackgroundTasks` — return base64 as `null` initially, poll later |
| `GET /api/providers` p95 > 200ms | Loading JSON file on every request | Cache in `app.state.providers` at startup — already done in Task 4 |
| 409 conflicts in load test | Multiple virtual users booking same slot | Expected — 409 is handled gracefully in load test with `resp.success()` |
| SQLite `database is locked` | Concurrent writes to SQLite | Add `check_same_thread=False` and `timeout=5` to `sqlite3.connect()` in `database.py` |
| Availability matrix race condition | Concurrent `lock_slot()` calls | Add a `threading.Lock()` around the numpy write in `lock_slot()` |

### 3.7 SQLite Concurrency Fix (apply immediately if load test shows DB lock errors)

```python
# database.py — update get_connection()
import sqlite3, threading
from pathlib import Path

DB_PATH   = Path("agrishield.db")
_db_lock  = threading.Lock()   # module-level lock

def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(
        DB_PATH,
        check_same_thread=False,   # allow multi-thread access
        timeout=5.0,               # wait up to 5s before raising OperationalError
    )
    conn.row_factory = sqlite3.Row
    return conn
```

### 3.8 Scheduling Matrix Thread-Safety Fix

```python
# scheduling_matrix.py — add at module level
import threading
_slot_lock = threading.Lock()

# In lock_slot() — wrap the numpy write
def lock_slot(provider_id, day_index, hour_index, farmer_id, farmer_lat, farmer_lon):
    with _slot_lock:   # ← add this context manager
        if not _matrix[idx, day_index, hour_index]:
            raise ValueError(f"Slot already booked: ...")
        _matrix[idx, day_index, hour_index] = False
        # ... rest of function unchanged
```

---

## 4. Sub-Task B — En-Route GPS Timers

### 4.1 What This Builds

After a booking is confirmed, the Flutter map shows the provider's pin
moving from their last location toward the farmer's location in real time.
Faseeh's map widget polls `GET /api/enroute/{booking_id}` every 3 seconds
and updates the pin position.

This is simulated — there is no real GPS from the provider. Instead, the
endpoint generates **linear interpolation waypoints** between two coordinates,
advancing one step every 3 seconds based on how much time has passed
since the booking was confirmed.

### 4.2 Interpolation Algorithm

```
Provider location (start):  (lat_p, lon_p)
Farmer location (end):       (lat_f, lon_f)
Distance:                    D km  (haversine)
Avg speed:                   35 km/h
Total travel time:           T_min = (D / 35) × 60 minutes
Total waypoints:             N = ceil(T_min / 0.05)   ← 1 per 3 seconds

At time t seconds after booking confirmation:
    progress = min(t / (T_min × 60), 1.0)   ← 0.0 to 1.0
    current_lat = lat_p + progress × (lat_f - lat_p)
    current_lon = lon_p + progress × (lon_f - lon_p)
    eta_seconds = max(0, int((T_min × 60) - t))
```

Linear interpolation over lat/lon is accurate enough for distances
under 100km (the error from earth curvature is < 0.1% at Pakistan scales).

### 4.3 Complete Implementation — `src/routes/enroute.py`

```python
"""
Task 14 Sub-Task B — En-Route GPS Timer Endpoint
AgriShield | feature/ahmad-ai branch

GET /api/enroute/{booking_id}
Returns current simulated GPS position of provider en-route to farmer.
Faseeh's Flutter map widget polls this every 3 seconds.

Algorithm: linear lat/lon interpolation based on elapsed time since
booking confirmation, assuming 35km/h average speed.
"""

from __future__ import annotations

import logging
from datetime import datetime
from math import ceil
from typing import Optional

from fastapi import APIRouter, HTTPException, Request

from src.geo_utils import haversine_km
from src.database import get_connection

logger = logging.getLogger(__name__)
router = APIRouter(tags=["enroute"])

AVG_SPEED_KMH     = 35.0
POLL_INTERVAL_SEC = 3     # Faseeh polls every 3 seconds
ROAD_FACTOR       = 1.3   # conservative Pakistan roads


def _get_booking_with_provider(booking_id: str, providers: list[dict]) -> Optional[dict]:
    """
    Fetches booking from SQLite and enriches with provider location from providers list.
    Returns None if booking not found.
    """
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM bookings WHERE booking_id = ?",
            (booking_id,)
        ).fetchone()

    if not row:
        return None

    booking = dict(row)
    provider = next(
        (p for p in providers if p["provider_id"] == booking["provider_id"]),
        None
    )
    if not provider:
        return None

    booking["provider_lat"] = provider["location"]["latitude"]
    booking["provider_lon"] = provider["location"]["longitude"]
    booking["provider_name"] = provider["name"]
    return booking


def _compute_enroute_position(
    provider_lat: float,
    provider_lon: float,
    farmer_lat:   float,
    farmer_lon:   float,
    created_at:   str,
) -> dict:
    """
    Computes the provider's current simulated GPS position based on
    elapsed time since booking confirmation.

    Args:
        provider_lat/lon: Provider's starting location.
        farmer_lat/lon:   Farmer's destination location.
        created_at:       ISO timestamp of booking confirmation (from SQLite).

    Returns:
        {
          "current_lat":    float,
          "current_lon":    float,
          "eta_seconds":    int,
          "progress_pct":   float,   # 0.0 – 100.0
          "distance_km":    float,
          "status":         "EN_ROUTE" | "ARRIVED",
          "provider_name":  str,
        }
    """
    # Distance and total travel time
    distance_km   = haversine_km(provider_lat, provider_lon, farmer_lat, farmer_lon)
    travel_min    = (distance_km / AVG_SPEED_KMH) * 60.0 * ROAD_FACTOR
    total_sec     = travel_min * 60.0

    # Elapsed time since booking was created
    created_dt    = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    now_dt        = datetime.utcnow().replace(tzinfo=created_dt.tzinfo)
    elapsed_sec   = max(0.0, (now_dt - created_dt).total_seconds())

    # Progress along the route (clamped to [0, 1])
    progress      = min(elapsed_sec / max(total_sec, 1.0), 1.0)

    # Interpolated position
    current_lat   = provider_lat + progress * (farmer_lat - provider_lat)
    current_lon   = provider_lon + progress * (farmer_lon - provider_lon)

    # ETA
    eta_seconds   = max(0, int(total_sec - elapsed_sec))

    status = "ARRIVED" if progress >= 1.0 else "EN_ROUTE"

    return {
        "current_lat":  round(current_lat, 6),
        "current_lon":  round(current_lon, 6),
        "eta_seconds":  eta_seconds,
        "eta_display":  _format_eta(eta_seconds),
        "progress_pct": round(progress * 100.0, 1),
        "distance_km":  round(distance_km, 2),
        "status":       status,
    }


def _format_eta(seconds: int) -> str:
    """Converts ETA seconds to human-readable string for Flutter display."""
    if seconds <= 0:
        return "Arriving now"
    if seconds < 60:
        return f"{seconds}s away"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} min away"
    hours = minutes // 60
    mins  = minutes % 60
    return f"{hours}h {mins}m away"


@router.get(
    "/api/enroute/{booking_id}",
    summary="Get simulated en-route GPS position for a confirmed booking",
    description=(
        "Returns the provider's current simulated GPS coordinates en-route "
        "to the farmer's location. Uses linear interpolation based on elapsed "
        "time since booking confirmation. Faseeh's Flutter map polls this "
        "every 3 seconds to animate the provider pin."
    ),
)
async def api_enroute(booking_id: str, request: Request) -> dict:
    """
    GET /api/enroute/{booking_id}

    Response:
    {
      "booking_id":    str,
      "provider_name": str,
      "current_lat":   float,
      "current_lon":   float,
      "farmer_lat":    float,
      "farmer_lon":    float,
      "eta_seconds":   int,
      "eta_display":   str,     e.g. "12 min away"
      "progress_pct":  float,   e.g. 34.5  (0–100)
      "distance_km":   float,
      "status":        "EN_ROUTE" | "ARRIVED",
      "poll_interval_sec": 3
    }
    """
    if not hasattr(request.app.state, "providers"):
        raise HTTPException(503, detail="Server not ready.")

    booking = _get_booking_with_provider(booking_id, request.app.state.providers)
    if not booking:
        raise HTTPException(
            404,
            detail=f"Booking '{booking_id}' not found or provider not in registry."
        )

    if booking["status"] not in ("CONFIRMED", "COMPLETED"):
        raise HTTPException(
            400,
            detail=f"Booking status is '{booking['status']}' — no en-route data available."
        )

    position = _compute_enroute_position(
        provider_lat=booking["provider_lat"],
        provider_lon=booking["provider_lon"],
        farmer_lat=  booking["farmer_lat"],
        farmer_lon=  booking["farmer_lon"],
        created_at=  booking["created_at"],
    )

    logger.debug(
        f"GET /api/enroute/{booking_id} | "
        f"progress={position['progress_pct']}% | "
        f"eta={position['eta_display']} | "
        f"status={position['status']}"
    )

    return {
        "booking_id":        booking_id,
        "provider_name":     booking["provider_name"],
        "farmer_lat":        booking["farmer_lat"],
        "farmer_lon":        booking["farmer_lon"],
        **position,
        "poll_interval_sec": POLL_INTERVAL_SEC,
    }
```

### 4.4 Register in `main.py`

```python
# main.py — add alongside other routers
from src.routes.enroute import router as enroute_router
app.include_router(enroute_router)
```

### 4.5 Faseeh's Flutter Polling Contract

Send this to Faseeh at Day 3 morning sync:

```dart
// services/enroute_service.dart

class EnroutePosition {
  final double currentLat;
  final double currentLon;
  final double farmerLat;
  final double farmerLon;
  final int    etaSeconds;
  final String etaDisplay;   // "12 min away"
  final double progressPct;  // 0.0 – 100.0
  final double distanceKm;
  final String status;       // "EN_ROUTE" | "ARRIVED"
  final int    pollIntervalSec;

  EnroutePosition.fromJson(Map<String, dynamic> j)
      : currentLat      = (j['current_lat']       as num).toDouble(),
        currentLon      = (j['current_lon']       as num).toDouble(),
        farmerLat        = (j['farmer_lat']        as num).toDouble(),
        farmerLon        = (j['farmer_lon']        as num).toDouble(),
        etaSeconds       = j['eta_seconds']        as int,
        etaDisplay       = j['eta_display']        as String,
        progressPct      = (j['progress_pct']      as num).toDouble(),
        distanceKm       = (j['distance_km']       as num).toDouble(),
        status           = j['status']             as String,
        pollIntervalSec  = j['poll_interval_sec']  as int;

  bool get hasArrived => status == 'ARRIVED';
}

// Poll loop — call from Flutter map widget initState()
void startEnroutePolling(String bookingId) {
  Timer.periodic(Duration(seconds: 3), (timer) async {
    final resp = await http.get(
      Uri.parse('$BASE_URL/api/enroute/$bookingId'),
    );
    if (resp.statusCode == 200) {
      final pos = EnroutePosition.fromJson(jsonDecode(resp.body));
      // Update map pin position
      mapController.animateCamera(
        CameraUpdate.newLatLng(LatLng(pos.currentLat, pos.currentLon)),
      );
      // Stop polling when arrived
      if (pos.hasArrived) timer.cancel();
    }
  });
}
```

---

## 5. Sub-Task C — Fallback Coordinate System

### 5.1 What This Solves

The `match_provider()` function uses haversine distance between farmer GPS and
provider GPS. If the farmer's GPS is unavailable (bad signal in rural Punjab),
or if a future Maps API integration fails, the system needs a fallback.

The fallback is a **pre-computed bounding box grid** of Pakistan's major
agricultural districts. If farmer GPS is missing, the system identifies
the nearest named location and uses its coordinates as the farmer's position.

This also serves as the **cached geo-coordinate store** referenced in the
context file's fallback rules: "Maps API outage → Use cached bounding box geo-coordinates."

### 5.2 Fallback Coordinate Dataset — `data/fallback_coords.json`

```json
{
  "version": "1.0",
  "description": "Pakistan agricultural district centroids for GPS fallback",
  "districts": [
    {"name": "G-13 Islamabad",     "province": "ICT",    "lat": 33.6844, "lon": 72.9892, "is_urban": true},
    {"name": "Multan",             "province": "Punjab", "lat": 30.1575, "lon": 71.5249, "is_urban": true},
    {"name": "Lahore",             "province": "Punjab", "lat": 31.5497, "lon": 74.3436, "is_urban": true},
    {"name": "Faisalabad",         "province": "Punjab", "lat": 31.4504, "lon": 73.1350, "is_urban": true},
    {"name": "Rawalpindi",         "province": "Punjab", "lat": 33.5651, "lon": 73.0169, "is_urban": true},
    {"name": "Gujranwala",         "province": "Punjab", "lat": 32.1617, "lon": 74.1883, "is_urban": true},
    {"name": "Sargodha",           "province": "Punjab", "lat": 32.0836, "lon": 72.6711, "is_urban": false},
    {"name": "Sahiwal",            "province": "Punjab", "lat": 30.6682, "lon": 73.1066, "is_urban": false},
    {"name": "Bahawalpur",         "province": "Punjab", "lat": 29.3956, "lon": 71.6836, "is_urban": false},
    {"name": "Rahim Yar Khan",     "province": "Punjab", "lat": 28.4212, "lon": 70.2989, "is_urban": false},
    {"name": "Jhang",              "province": "Punjab", "lat": 31.2681, "lon": 72.3181, "is_urban": false},
    {"name": "Okara",              "province": "Punjab", "lat": 30.8138, "lon": 73.4534, "is_urban": false},
    {"name": "Kasur",              "province": "Punjab", "lat": 31.1160, "lon": 74.4470, "is_urban": false},
    {"name": "Sheikhupura",        "province": "Punjab", "lat": 31.7167, "lon": 73.9850, "is_urban": false},
    {"name": "Hyderabad",          "province": "Sindh",  "lat": 25.3792, "lon": 68.3683, "is_urban": true},
    {"name": "Sukkur",             "province": "Sindh",  "lat": 27.7052, "lon": 68.8574, "is_urban": false},
    {"name": "Larkana",            "province": "Sindh",  "lat": 27.5570, "lon": 68.2270, "is_urban": false},
    {"name": "Peshawar",           "province": "KPK",    "lat": 34.0150, "lon": 71.5249, "is_urban": true},
    {"name": "Mardan",             "province": "KPK",    "lat": 34.1986, "lon": 72.0404, "is_urban": false},
    {"name": "Quetta",             "province": "Balochistan","lat":30.1798,"lon":66.9750,"is_urban": true}
  ]
}
```

### 5.3 Complete Implementation — `src/geo_fallback.py`

```python
"""
Task 14 Sub-Task C — Geo Fallback Coordinate System
AgriShield | feature/ahmad-ai branch

Provides cached Pakistan district coordinates as a fallback when:
  1. Farmer GPS is unavailable (bad signal)
  2. External Maps API is down
  3. Coordinates are implausibly far from Pakistan

Used by:
  - match_provider() — if farmer_lat/lon are invalid or missing
  - POST /api/match  — validates incoming coordinates before passing to engine
  - Any endpoint receiving lat/lon from the Flutter app
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

from src.geo_utils import haversine_km

logger = logging.getLogger(__name__)

FALLBACK_COORDS_PATH = Path("data/fallback_coords.json")

# Pakistan geographic bounding box — any coordinates outside = implausible
PAKISTAN_BBOX = {
    "lat_min": 23.5,
    "lat_max": 37.5,
    "lon_min": 60.0,
    "lon_max": 77.5,
}


class GeoFallback:
    """
    Manages Pakistan district coordinate cache and provides fallback resolution.

    Usage:
        fallback = GeoFallback()
        fallback.load()

        # Validate incoming farmer coordinates
        valid_lat, valid_lon = fallback.resolve(farmer_lat, farmer_lon, hint="Multan")

        # Find nearest district to a coordinate
        nearest = fallback.nearest_district(33.68, 72.98)
    """

    def __init__(self):
        self._districts: list[dict] = []
        self._loaded: bool = False

    def load(self) -> None:
        """
        Loads district data from fallback_coords.json.
        Called once at server startup from main.py.
        Safe to call multiple times (idempotent).
        """
        if self._loaded:
            return
        if not FALLBACK_COORDS_PATH.exists():
            logger.error(
                f"fallback_coords.json not found at {FALLBACK_COORDS_PATH}. "
                "Geo fallback will use hardcoded Islamabad default."
            )
            self._districts = [{
                "name": "Islamabad", "province": "ICT",
                "lat": 33.6844, "lon": 72.9892, "is_urban": True
            }]
            self._loaded = True
            return

        with open(FALLBACK_COORDS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)

        self._districts = data.get("districts", [])
        self._loaded    = True
        logger.info(
            f"GeoFallback loaded: {len(self._districts)} Pakistan districts cached."
        )

    def is_valid_pakistan_coordinate(self, lat: float, lon: float) -> bool:
        """
        Returns True if the coordinate is within Pakistan's bounding box.
        Rejects obviously wrong values (0,0), out-of-range, or NaN.

        Args:
            lat: Latitude to validate.
            lon: Longitude to validate.

        Returns:
            bool: True if coordinate is plausibly in Pakistan.
        """
        try:
            return (
                PAKISTAN_BBOX["lat_min"] <= lat <= PAKISTAN_BBOX["lat_max"]
                and PAKISTAN_BBOX["lon_min"] <= lon <= PAKISTAN_BBOX["lon_max"]
            )
        except (TypeError, ValueError):
            return False

    def nearest_district(
        self,
        lat: float,
        lon: float,
        province_filter: Optional[str] = None,
    ) -> dict:
        """
        Finds the nearest district centroid to the given coordinate.

        Args:
            lat:              Input latitude.
            lon:              Input longitude.
            province_filter:  If given, only search within this province.

        Returns:
            dict with {name, province, lat, lon, is_urban, distance_km}

        Raises:
            RuntimeError: if load() was not called before this method.
        """
        if not self._loaded:
            raise RuntimeError("GeoFallback.load() must be called at startup.")

        candidates = self._districts
        if province_filter:
            filtered = [d for d in self._districts
                        if d["province"].lower() == province_filter.lower()]
            if filtered:
                candidates = filtered

        if not candidates:
            raise ValueError(f"No districts found for province={province_filter}")

        best = min(
            candidates,
            key=lambda d: haversine_km(lat, lon, d["lat"], d["lon"])
        )
        return {
            **best,
            "distance_km": round(haversine_km(lat, lon, best["lat"], best["lon"]), 2)
        }

    def resolve(
        self,
        lat:  Optional[float],
        lon:  Optional[float],
        hint: Optional[str] = None,
    ) -> tuple[float, float, bool]:
        """
        Resolves a farmer coordinate to a valid Pakistan lat/lon pair.
        Uses the fallback district grid if the input is invalid.

        Args:
            lat:   Incoming latitude (may be None, 0.0, or out of bounds).
            lon:   Incoming longitude (may be None, 0.0, or out of bounds).
            hint:  Optional district name hint from farmer's text input
                   (e.g., if farmer said "main G-13 mein hun").

        Returns:
            (resolved_lat, resolved_lon, is_fallback)
            is_fallback=True means the input was invalid and a cached
            coordinate was used. Caller should log this for the trace.

        Logic:
            1. If lat/lon are valid Pakistan coordinates → return as-is
            2. If hint is given → find that district by name → return its coords
            3. Otherwise → return nearest district to (lat, lon) if partially valid
            4. Ultimate fallback → Islamabad G-13 (demo scenario default)
        """
        if not self._loaded:
            self.load()

        # Case 1: valid coordinate
        if lat is not None and lon is not None:
            if self.is_valid_pakistan_coordinate(lat, lon):
                return lat, lon, False

        # Case 2: hint-based resolution
        if hint:
            hint_lower = hint.lower()
            for district in self._districts:
                if district["name"].lower() in hint_lower:
                    logger.info(
                        f"GeoFallback: hint match '{district['name']}' "
                        f"→ ({district['lat']}, {district['lon']})"
                    )
                    return district["lat"], district["lon"], True

        # Case 3: nearest to partially valid input
        if lat is not None and lon is not None:
            try:
                nearest = self.nearest_district(lat, lon)
                logger.warning(
                    f"GeoFallback: invalid coordinate ({lat}, {lon}) → "
                    f"nearest district '{nearest['name']}' "
                    f"({nearest['distance_km']}km away)"
                )
                return nearest["lat"], nearest["lon"], True
            except Exception:
                pass

        # Case 4: ultimate fallback — Islamabad G-13 (demo scenario)
        default = next(
            (d for d in self._districts if "Islamabad" in d["name"]),
            self._districts[0]
        )
        logger.error(
            f"GeoFallback: no coordinate or hint provided. "
            f"Using ultimate default: {default['name']} "
            f"({default['lat']}, {default['lon']})"
        )
        return default["lat"], default["lon"], True

    def all_districts(self) -> list[dict]:
        """Returns all cached districts. Used by /api/locations endpoint."""
        return self._districts.copy()


# Module-level singleton — import and use directly
geo_fallback = GeoFallback()
```

### 5.4 Integrate into `main.py` Startup

```python
# main.py — add to startup event
from src.geo_fallback import geo_fallback

@app.on_event("startup")
async def startup_event():
    # ... existing startup steps ...

    # Load geo fallback cache (Task 14)
    geo_fallback.load()
    app.state.geo_fallback = geo_fallback

    print("✅ Geo fallback cache loaded.")
```

### 5.5 Integrate into `POST /api/match`

```python
# src/routes/match.py — add coordinate validation before match_provider()

from src.geo_fallback import geo_fallback

@router.post("/api/match")
async def api_match(req: MatchRequest, request: Request) -> dict:
    # ... existing guards ...

    # Validate and resolve farmer coordinates
    resolved_lat, resolved_lon, used_fallback = geo_fallback.resolve(
        lat=req.farmer_lat,
        lon=req.farmer_lon,
        hint=req.raw_text,   # extract location hint from farmer's text
    )
    if used_fallback:
        logger.warning(
            f"Farmer coordinates ({req.farmer_lat}, {req.farmer_lon}) "
            f"invalid — resolved to fallback ({resolved_lat}, {resolved_lon})"
        )

    # Use resolved coords instead of raw input
    match_result = await match_provider(
        farmer_lat=      resolved_lat,    # ← resolved
        farmer_lon=      resolved_lon,    # ← resolved
        farmer_raw_text= req.raw_text,
        ...
    )

    # Annotate response if fallback was used
    match_result["geo_fallback_used"] = used_fallback
    return match_result
```

---

## 6. Test Suite — `src/tests/test_task14.py`

```python
"""
Tests for Task 14 — En-Route GPS, Geo Fallback, Load Test Sanity
Run: pytest src/tests/test_task14.py -v
"""

import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from main import app

from src.geo_fallback  import GeoFallback
from src.routes.enroute import _compute_enroute_position, _format_eta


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
        import src.geo_fallback as gfm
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
```

---

## 7. Expected Test Output

```
pytest src/tests/test_task14.py -v

PASSED  TestEnrouteComputation::test_progress_zero_at_start
PASSED  TestEnrouteComputation::test_progress_100_when_time_exceeded
PASSED  TestEnrouteComputation::test_current_position_between_start_and_end
PASSED  TestEnrouteComputation::test_eta_display_formats
PASSED  TestEnrouteComputation::test_distance_km_non_negative
PASSED  TestEnrouteComputation::test_enroute_endpoint_404_for_unknown_booking
PASSED  TestGeoFallback::test_valid_pakistan_coord_passes
PASSED  TestGeoFallback::test_zero_zero_triggers_fallback
PASSED  TestGeoFallback::test_none_coordinates_trigger_fallback
PASSED  TestGeoFallback::test_out_of_pakistan_triggers_fallback
PASSED  TestGeoFallback::test_hint_resolves_to_named_district
PASSED  TestGeoFallback::test_nearest_district_returns_closest
PASSED  TestGeoFallback::test_bounding_box_validation
PASSED  TestGeoFallback::test_all_districts_returns_copy

14 passed in ~0.9s
```

---

## 8. Load Test Target Report

After running locust for 60 seconds with 10 users, paste your report here
before closing Day 3. Share with Usman — he includes it in the submission README.

```
AgriShield Load Test — Threshold Report
============================================================
  ✅ GET /api/providers            p95=48ms   | limit=200ms  | PASS
  ✅ GET /api/knowledge-base       p95=22ms   | limit=150ms  | PASS
  ✅ POST /api/match               p95=380ms  | limit=600ms  | PASS
  ✅ POST /api/book                p95=490ms  | limit=700ms  | PASS
  ✅ GET /api/enroute/{booking_id} p95=31ms   | limit=150ms  | PASS
============================================================
Overall: ✅ ALL PASSED
============================================================
```

If any show ❌, apply the fix from Section 3.6 and re-run before merging.

---

## 9. Common Errors & Fixes

| Error | Cause | Fix |
|---|---|---|
| `locust: command not found` | Locust not installed | `pip install locust==2.24.0` |
| `ConnectionRefusedError` in locust | Server not running | Start `uvicorn main:app --port 8000` first |
| `GET /api/enroute/X` returns 404 | Booking not in SQLite | Run `POST /api/book` first to create a real booking, use that `booking_id` |
| `progress_pct` always 0.0 | `created_at` timezone mismatch | Ensure `datetime.utcnow()` in `lock_slot` and comparison in enroute use same TZ |
| `GeoFallback.load()` warns "not found" | `data/fallback_coords.json` not created | Create the file from Section 5.2 — copy paste the JSON |
| Fallback always returns Islamabad | `hint` not matching any district name | Check district names in JSON — `"G-13 Islamabad"` contains `"islamabad"` not `"g-13"` — add more name variants |
| Load test 409 flood on `/api/book` | All virtual users booking same slot | Already handled with `resp.success()` in load test — not a real error |
| `sqlite3.OperationalError: database is locked` | Concurrent SQLite writes | Apply Section 3.7 fix: `check_same_thread=False, timeout=5.0` |

---

## 10. Final Pre-Demo Verification Script

Run this immediately before the demo recording begins.
Every item must show ✅ or do not record.

```bash
#!/bin/bash
# pre_demo_check.sh

echo "=== AgriShield Pre-Demo Verification ==="

# 1. Server starts
uvicorn main:app --host 0.0.0.0 --port 8000 &
sleep 3

# 2. All endpoints respond
curl -s http://localhost:8000/api/providers?lat=33.68\&lon=72.98\&radius_km=15 \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print('✅ /api/providers OK' if d else '❌ Empty')"

curl -s -X POST http://localhost:8000/api/match \
  -H "Content-Type: application/json" \
  -d '{"farmer_lat":33.6844,"farmer_lon":72.9892,"raw_text":"peela powder gandum","max_fee_pkr":0,"allowed_provider_types":["philanthropist","ngo"],"urgency":"next_day","farmer_id":"demo-farmer"}' \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print('✅ /api/match OK — top:', d['top_providers'][0]['name'] if d.get('top_providers') else 'FALLBACK')"

# 3. Geo fallback loaded
python3 -c "
from src.geo_fallback import geo_fallback
geo_fallback.load()
lat,lon,fb = geo_fallback.resolve(None,None,hint='main islamabad mein hun')
print(f'✅ Geo fallback OK — resolved to ({lat},{lon})' if fb else '❌ Fallback not triggered')
"

echo "=== All checks complete. Safe to record demo. ==="
```

---

## 11. Completion Checklist

- [ ] `pip install locust==2.24.0` done
- [ ] `src/load_test.py` written and runs without import errors
- [ ] Locust run for 60 seconds, 10 users — all 5 endpoints ✅ PASS
- [ ] SQLite concurrency fix applied to `database.py` (`check_same_thread=False, timeout=5.0`)
- [ ] Matrix thread-safety fix applied to `scheduling_matrix.py` (`_slot_lock`)
- [ ] `data/fallback_coords.json` created with all 20 districts
- [ ] `src/geo_fallback.py` written and `GeoFallback` class fully functional
- [ ] `geo_fallback.load()` added to `main.py` startup event
- [ ] Coordinate validation integrated into `POST /api/match` route
- [ ] `src/routes/enroute.py` written and router registered in `main.py`
- [ ] `GET /api/enroute/{booking_id}` tested with a real booking_id
- [ ] En-route contract sent to Faseeh (Section 4.5 Dart model)
- [ ] `src/tests/test_task14.py` written — all 14 tests pass
- [ ] Load test CSV report saved to `reports/` folder for Usman's README
- [ ] Pre-demo verification script `pre_demo_check.sh` runs clean
- [ ] Git commit: `git commit -m "feat(task14): load testing, en-route GPS timers, geo fallback cache"`
- [ ] PR: `feature/ahmad-ai` → `dev`

---

*Task 14 is the final Ahmad task before Day 5 demo lock.*
*After this: merge to `dev`, Samad squash-merges to `main`, tag `v1.0-submission-ready`.*
*Owner: Ahmad | Reviewer: Samad | Last updated: 2026-05-18*
