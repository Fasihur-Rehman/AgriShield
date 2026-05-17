"""
data/test_geo_utils.py
======================
Validates geo_utils.py against the mandatory test case from Day1_tasks.md
and a set of additional edge cases.
Run from project root:  python data/test_geo_utils.py
"""
import sys
import os
from pathlib import Path

ROOT = Path(os.path.abspath(__file__)).parent.parent
sys.path.insert(0, str(ROOT / "src"))

from geo_utils import haversine_km, travel_time_min, travel_buffer_slots

print("=" * 55)
print("  geo_utils.py - Specification Test Suite")
print("=" * 55)

# -------------------------------------------------------------------
# MANDATORY TEST from Day1_tasks.md
# G-11, Islamabad to G-13, Islamabad
# Expected: dist ~2.1 km, time ~4.7 min, slots = 1
# -------------------------------------------------------------------
print("\n[Spec Test] G-11 Islamabad -> G-13 Islamabad")
dist = haversine_km(33.6938, 73.0090, 33.6844, 72.9892)
time = travel_time_min(dist)
slots = travel_buffer_slots(time)
print(f"  Distance : {dist:.4f} km  (expected ~2.1 km)")
print(f"  Travel   : {time:.4f} min (expected ~4.7 min)")
print(f"  Slots    : {slots}          (expected 1)")
assert 1.8 <= dist <= 2.4, f"Distance out of expected range: {dist}"
assert 3.5 <= time <= 6.0, f"Travel time out of expected range: {time}"
assert slots == 1, f"Slots should be 1, got {slots}"
print("  [PASS]")

# -------------------------------------------------------------------
# EDGE CASE: same point - distance must be 0
# -------------------------------------------------------------------
print("\n[Edge Test] Same GPS point (zero distance)")
d0 = haversine_km(33.6844, 72.9892, 33.6844, 72.9892)
assert d0 == 0.0, f"Same-point distance should be 0, got {d0}"
print(f"  Distance : {d0} km  [PASS]")

# -------------------------------------------------------------------
# EDGE CASE: travel_buffer_slots thresholds
# -------------------------------------------------------------------
print("\n[Edge Test] Slot boundary cases")
assert travel_buffer_slots(30) == 1,   "30 min  -> 1 slot"
assert travel_buffer_slots(60) == 1,   "60 min  -> 1 slot"
assert travel_buffer_slots(61) == 2,   "61 min  -> 2 slots"
assert travel_buffer_slots(75) == 2,   "75 min  -> 2 slots"
assert travel_buffer_slots(120) == 2,  "120 min -> 2 slots"
assert travel_buffer_slots(121) == 3,  "121 min -> 3 slots"
assert travel_buffer_slots(0) == 1,    "0 min   -> 1 slot minimum"
print("  30 min  -> 1 slot  [PASS]")
print("  60 min  -> 1 slot  [PASS]")
print("  61 min  -> 2 slots [PASS]")
print("  75 min  -> 2 slots [PASS]")
print("  120 min -> 2 slots [PASS]")
print("  121 min -> 3 slots [PASS]")
print("  0 min   -> 1 slot  [PASS] (minimum enforced)")

# -------------------------------------------------------------------
# INTEGRATION: long rural distance (Lahore to Multan ~340 km)
# -------------------------------------------------------------------
print("\n[Integration Test] Lahore -> Multan (long rural route)")
dist_lm = haversine_km(31.5497, 74.3436, 30.1978, 71.4688)
time_lm = travel_time_min(dist_lm, road_factor=1.3, avg_speed_kmh=35)
slots_lm = travel_buffer_slots(time_lm)
print(f"  Distance : {dist_lm:.1f} km")
print(f"  Travel   : {time_lm:.1f} min ({time_lm/60:.1f} hours)")
print(f"  Slots    : {slots_lm}")
assert dist_lm > 280, "Lahore-Multan should be > 280 km"
assert slots_lm > 5, "Long trip should require > 5 blocked slots"
print("  [PASS]")

# -------------------------------------------------------------------
# URBAN: faster speed (50 kmh, 1.1 road factor)
# -------------------------------------------------------------------
print("\n[Param Test] Same 2.1 km trip with urban params (50 kmh, factor 1.1)")
time_urban = travel_time_min(2.1, road_factor=1.1, avg_speed_kmh=50)
slots_urban = travel_buffer_slots(time_urban)
print(f"  Travel   : {time_urban:.2f} min")
print(f"  Slots    : {slots_urban}")
assert time_urban < time, "Urban trip should be faster than rural"
print("  [PASS]")

print("\n[OK] All geo_utils tests passed!")
