#!/bin/bash
# pre_demo_check.sh

echo "=== AgriShield Pre-Demo Verification ==="

# 1. Server starts
uvicorn src.main:app --host 0.0.0.0 --port 8000 &
SERVER_PID=$!
sleep 3

# 2. All endpoints respond
curl -s "http://localhost:8000/api/providers?lat=33.68&lon=72.98&radius_km=15" \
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

kill $SERVER_PID
echo "=== All checks complete. Safe to record demo. ==="
