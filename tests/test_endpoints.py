import urllib.request, json

# Test 1: GET / (health)
r = urllib.request.urlopen("http://localhost:8001/")
d = json.load(r)
assert d["status"] == "AgriShield backend is live"
assert d["providers_loaded"] == 50
assert d["diseases_loaded"] == 10
print(f"[PASS] GET /  -> {d}")

# Test 2: GET /api/providers (all 50)
r = urllib.request.urlopen("http://localhost:8001/api/providers")
d = json.load(r)
assert d["count"] == 50
print(f"[PASS] GET /api/providers -> count={d['count']}, first={d['providers'][0]['name']}")

# Test 3: GET /api/providers?lat=33.6844&lon=72.9892&radius_km=10 (within 10km)
url = "http://localhost:8001/api/providers?lat=33.6844&lon=72.9892&radius_km=10"
r = urllib.request.urlopen(url)
d = json.load(r)
print(f"[PASS] GET /api/providers?lat=33.6844&lon=72.9892&radius_km=10 -> count={d['count']}")
assert d["count"] >= 1

# Test 4: GET /api/providers?type=philanthropist
url = "http://localhost:8001/api/providers?type=philanthropist"
r = urllib.request.urlopen(url)
d = json.load(r)
assert all(p["provider_type"] == "philanthropist" for p in d["providers"])
print(f"[PASS] GET /api/providers?type=philanthropist -> count={d['count']}")

# Test 5: GET /api/knowledge-base (all 10 diseases)
r = urllib.request.urlopen("http://localhost:8001/api/knowledge-base")
d = json.load(r)
assert d["count"] == 10
print(f"[PASS] GET /api/knowledge-base -> count={d['count']}, first={d['diseases'][0].get('disease_name')}")

print("\n[OK] All endpoint tests passed!")
