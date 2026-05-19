"""
Task 14 Sub-Task A — AgriShield Load Test Suite
Run: locust -f src/load_test.py --host=http://localhost:8000

Open browser at http://localhost:8089 to control and monitor.
For CI/headless run:
  locust -f src/load_test.py --host=http://localhost:8000 \
         --users=10 --spawn-rate=2 --run-time=60s --headless \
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
